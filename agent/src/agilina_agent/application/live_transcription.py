"""Live transcription of a started daily (AGI-120).

Each roster participant's microphone is followed on its own: the capture cuts it into
segments with the local VAD, and each segment goes to the transcription service in its own
task, so a slow segment never holds back the VAD or another speaker.

* **Partial and final.** The partial text of a segment lives only in ``partials``, in
  memory: it never leaves the worker, is never logged and is never shown. The final text
  replaces it and is kept in the ``CeremonyRecord``.
* **Attribution by track.** The final text is attributed to the identity captured with the
  audio, never to whoever has the floor when the text lands (AD-15).
* **One timeline.** Times are milliseconds since the daily started, for every speaker.
* **Latency (AGI-172).** Each final logs its segment and the seconds from the end of the
  speech to the final text, never the text; above 5 s at WARNING.
* **Degraded mode.** One segment without an answer is not yet the service down: the
  adapter raises the same error for a transient 503, one bad event or one long segment
  that times out on CPU. So the service is asked whether it is ready; if it is, that
  segment is lost (logged, never its text) and the daily goes on. If it is not, capture
  stops (no more audio goes to the service) and ``on_unavailable`` runs once. AGI-120 does
  not recover from there; whether it should is pending a decision.
* **Degradation boundary.** The ``except Exception`` blocks here are on purpose: a failure
  of the transcription or of the voice never blocks the meeting (root CLAUDE.md). Each one
  is logged and only stops what failed: one microphone, one segment or the announcement.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from agilina_agent.application.errors import TranscriptionUnavailableError
from agilina_agent.application.ports import SpeechCapture, Transcriber
from agilina_agent.domain.ceremony_record import CeremonyRecord
from agilina_agent.domain.transcription import Utterance
from agilina_shared.enums import Language

logger = logging.getLogger(__name__)

# What the result says about the degradation: fixed and non-personal, never the service's
# answer (which could echo anything).
DEGRADATION_DETAIL = "The transcription service did not answer; the daily went on without it."
# Criterion 1 of AGI-120: the final text at most 5 s after the end of the speech.
LATENCY_LIMIT_SECONDS = 5.0


class LiveTranscription:
    def __init__(
        self,
        transcriber: Transcriber,
        capture: SpeechCapture,
        record: CeremonyRecord,
        language: Language,
        daily_started: float,
        monotonic: Callable[[], float],
        on_unavailable: Callable[[str], Awaitable[None]],
    ) -> None:
        self._transcriber = transcriber
        self._capture = capture
        self._record = record
        self._language = language
        self._daily_started = daily_started
        self._monotonic = monotonic
        self._on_unavailable = on_unavailable
        # Segment id → its text so far, while it is decoded. Never leaves the worker.
        self.partials: dict[str, str] = {}
        self._captures: dict[str, asyncio.Task[None]] = {}
        self._transcriptions: set[asyncio.Task[None]] = set()
        self._segments_of: dict[str, int] = {}
        self._unavailable = False
        self._stopped = False

    @property
    def unavailable(self) -> bool:
        return self._unavailable

    @property
    def followed(self) -> set[str]:
        """The identities whose microphone is being captured right now."""
        return set(self._captures)

    def follow(self, room_identity: str) -> None:
        """Starts capturing that participant's microphone, once per identity at a time.

        Nothing happens once the service failed or the transcription stopped.
        """
        if self._unavailable or self._stopped or room_identity in self._captures:
            return
        task = asyncio.create_task(self._capture_of(room_identity))
        self._captures[room_identity] = task
        task.add_done_callback(lambda _: self._forget_capture(room_identity, task))

    def unfollow(self, room_identity: str) -> None:
        """The participant left: their capture ends, and a later ``follow`` starts a new one.

        Segments of theirs already sent still get their final text."""
        task = self._captures.pop(room_identity, None)
        if task is not None:
            task.cancel()

    async def stop(self, grace_seconds: float) -> None:
        """Stops capturing and waits up to ``grace_seconds`` for the final text of the
        segments already sent; whatever is still decoding after that is cancelled."""
        self._stopped = True
        await self._cancel_captures()
        pending = set(self._transcriptions)
        if not pending:
            return
        _, late = await asyncio.wait(pending, timeout=grace_seconds)
        for task in late:
            task.cancel()
        await asyncio.gather(*late, return_exceptions=True)
        if late:
            logger.warning("%d segments had no final text when the daily ended", len(late))

    async def _capture_of(self, room_identity: str) -> None:
        try:
            async for utterance in self._capture.utterances(room_identity):
                if self._unavailable or self._stopped:
                    return
                segment_id = self._next_segment_id(room_identity)
                task = asyncio.create_task(self._transcribe(segment_id, utterance))
                self._transcriptions.add(task)
                task.add_done_callback(self._transcriptions.discard)
        except asyncio.CancelledError:
            raise
        except Exception:
            # Degradation boundary: one microphone failing must not take the daily down.
            logger.exception("The capture of a microphone stopped with an error")

    async def _transcribe(self, segment_id: str, utterance: Utterance) -> None:
        unanswered = False
        try:
            async for update in self._transcriber.transcribe(
                segment_id, utterance.audio, self._language
            ):
                if not update.is_final:
                    self.partials[segment_id] = update.text
                    continue
                self.partials.pop(segment_id, None)
                self._keep_final(segment_id, utterance, update.text)
        except TranscriptionUnavailableError:
            self.partials.pop(segment_id, None)
            unanswered = True
        except asyncio.CancelledError:
            self.partials.pop(segment_id, None)
            raise
        except Exception:
            # Degradation boundary: an unexpected error loses this segment, not the daily.
            self.partials.pop(segment_id, None)
            logger.exception("Segment %s could not be transcribed", segment_id)
        if unanswered:
            await self._check_the_service(segment_id)

    def _keep_final(self, segment_id: str, utterance: Utterance, text: str) -> None:
        start_ms = self._ms_since_start(utterance.speech_started)
        end_ms = max(start_ms, self._ms_since_start(utterance.speech_ended))
        self._record.heard(utterance.room_identity, text, start_ms, end_ms)
        delay = self._monotonic() - utterance.speech_ended
        level = logging.WARNING if delay > LATENCY_LIMIT_SECONDS else logging.INFO
        logger.log(
            level, "Segment %s: final text %.2f s after the end of speech", segment_id, delay
        )

    async def _check_the_service(self, segment_id: str) -> None:
        """A segment got no answer: degraded only if the service is not ready either."""
        if self._unavailable:
            return
        if await self._transcriber.is_available():
            logger.warning("Segment %s was lost: the service failed it but is ready", segment_id)
            return
        await self._become_unavailable(segment_id)

    async def _become_unavailable(self, segment_id: str) -> None:
        if self._unavailable:
            return
        self._unavailable = True
        logger.error("The transcription service did not answer segment %s: degraded", segment_id)
        await self._cancel_captures()
        try:
            await self._on_unavailable(DEGRADATION_DETAIL)
        except Exception:
            # Degradation boundary: the voice or the room failing to announce it must not
            # undo the degraded mode, which is already in place.
            logger.exception("Announcing the degraded mode failed")

    async def _cancel_captures(self) -> None:
        captures = list(self._captures.values())
        for task in captures:
            task.cancel()
        await asyncio.gather(*captures, return_exceptions=True)

    def _forget_capture(self, room_identity: str, task: asyncio.Task[None]) -> None:
        if self._captures.get(room_identity) is task:
            del self._captures[room_identity]

    def _next_segment_id(self, room_identity: str) -> str:
        number = self._segments_of.get(room_identity, 0) + 1
        self._segments_of[room_identity] = number
        return f"{room_identity}-{number}"

    def _ms_since_start(self, instant: float) -> int:
        return max(0, round((instant - self._daily_started) * 1000))
