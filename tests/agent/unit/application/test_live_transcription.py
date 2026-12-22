"""Live transcription of a started daily (AGI-120): partial and final per segment, the final
attributed to the track it came from whenever it lands, one timeline since the daily
started, the delay logged without the text, one failed segment lost without degrading
while the service is still ready, and degraded mode once it is not. People who speak at
once keep their own words and times, and a name said aloud does not move a segment to
someone else (AGI-67)."""

import asyncio
import logging

import pytest

from agilina_agent.application.errors import TranscriptionUnavailableError
from agilina_agent.application.live_transcription import DEGRADATION_DETAIL, LiveTranscription
from agilina_agent.domain.ceremony_record import CeremonyRecord
from agilina_shared.contract import CeremonyContext, TranscriptSegment
from agilina_shared.enums import Language
from tests.agent.builders import UtteranceBuilder
from tests.agent.doubles import FakeMonotonicClock, FakeSpeechCapture, FakeTranscriber, until
from tests.shared.builders import CLOSED_AT, STARTED_AT, CeremonyContextBuilder

DAILY_STARTED = 1000.0


class Room:
    """The daily of Diego and Angélica (or of ``context``), started at monotonic second 1000."""

    def __init__(
        self,
        transcriber: FakeTranscriber | None = None,
        *,
        context: CeremonyContext | None = None,
        announcement_failure: Exception | None = None,
    ) -> None:
        self.context = context or CeremonyContextBuilder().in_language(Language.EN).build()
        self.diego, self.angelica = (p.room_identity for p in self.context.participants[:2])
        self.record = CeremonyRecord(self.context, STARTED_AT)
        self.transcriber = transcriber or FakeTranscriber()
        self.capture = FakeSpeechCapture()
        self.clock = FakeMonotonicClock(DAILY_STARTED)
        self.unavailable: list[str] = []
        self._announcement_failure = announcement_failure
        self.live = LiveTranscription(
            self.transcriber,
            self.capture,
            self.record,
            self.context.language,
            daily_started=DAILY_STARTED,
            monotonic=self.clock,
            on_unavailable=self._on_unavailable,
        )

    async def _on_unavailable(self, detail: str) -> None:
        self.unavailable.append(detail)
        if self._announcement_failure is not None:
            raise self._announcement_failure

    @property
    def oscar(self) -> str:
        """The third person of the roster: only a daily of three people has one."""
        assert len(self.context.participants) >= 3, "This daily has no third person"
        return self.context.participants[2].room_identity

    def segments(self) -> list[TranscriptSegment]:
        return self.record.result(CLOSED_AT).segments

    async def all_in_flight_done(self) -> None:
        """Stops the transcription and waits for every segment already sent: after this,
        what did not happen will not happen."""
        await self.live.stop(grace_seconds=5.0)


async def test_a_partial_is_held_while_decoding_and_only_the_final_is_kept() -> None:
    room = Room()
    decoded = asyncio.Event()
    room.transcriber.answers(
        f"{room.diego}-1", "Yesterday I closed the ticket", "Yesterday I", until=decoded
    )
    room.capture.hears(UtteranceBuilder().said_by(room.diego).build())

    room.live.follow(room.diego)
    await until(lambda: bool(room.live.partials))

    assert room.live.partials == {f"{room.diego}-1": "Yesterday I"}
    assert room.segments() == []

    decoded.set()
    await until(lambda: bool(room.segments()))

    assert room.live.partials == {}
    [segment] = room.segments()
    assert segment.text == "Yesterday I closed the ticket"


async def test_a_late_final_is_attributed_to_who_said_it_not_to_who_speaks_now() -> None:
    room = Room()
    diego_decoded = asyncio.Event()
    room.transcriber.answers(f"{room.diego}-1", "Blocked by the API", until=diego_decoded)
    room.transcriber.answers(f"{room.angelica}-1", "Today I test the room")
    room.capture.hears(
        UtteranceBuilder().said_by(room.diego).spanning(1001.0, 1003.0).build(),
        UtteranceBuilder().said_by(room.angelica).spanning(1004.0, 1006.0).build(),
    )

    room.live.follow(room.diego)
    room.live.follow(room.angelica)
    await until(lambda: len(room.transcriber.sent) == 2 and bool(room.segments()))
    assert [s.text for s in room.segments()] == ["Today I test the room"]

    # Angélica has the floor when Diego's text lands.
    diego_decoded.set()
    await until(lambda: len(room.segments()) == 2)

    diego, angelica = room.context.participants
    assert [(s.user_id, s.text) for s in room.segments()] == [
        (diego.user_id, "Blocked by the API"),
        (angelica.user_id, "Today I test the room"),
    ]


async def test_three_people_speaking_over_each_other_each_keep_their_own_words_and_times() -> None:
    room = Room(
        context=CeremonyContextBuilder().with_three_people().in_language(Language.EN).build()
    )
    decoded = {identity: asyncio.Event() for identity in (room.diego, room.angelica, room.oscar)}
    room.transcriber.answers(
        f"{room.diego}-1", "The API is done", "The API", until=decoded[room.diego]
    )
    room.transcriber.answers(
        f"{room.angelica}-1", "I am blocked", "I am", until=decoded[room.angelica]
    )
    room.transcriber.answers(
        f"{room.oscar}-1", "I will review it", "I will", until=decoded[room.oscar]
    )
    room.capture.hears(
        UtteranceBuilder().said_by(room.diego).spanning(1001.0, 1005.0).build(),
        UtteranceBuilder().said_by(room.angelica).spanning(1002.0, 1004.0).build(),
        UtteranceBuilder().said_by(room.oscar).spanning(1003.0, 1006.0).build(),
    )

    for identity in decoded:
        room.live.follow(identity)
    await until(lambda: len(room.live.partials) == 3)

    # Three microphones, three segments decoding at the same time, none waiting for another.
    assert room.live.partials == {
        f"{room.diego}-1": "The API",
        f"{room.angelica}-1": "I am",
        f"{room.oscar}-1": "I will",
    }
    assert room.live.followed == {room.diego, room.angelica, room.oscar}

    for identity in (room.oscar, room.angelica, room.diego):
        decoded[identity].set()
        await until(lambda identity=identity: f"{identity}-1" not in room.live.partials)
    await until(lambda: len(room.segments()) == 3)

    diego, angelica, oscar = room.context.participants
    assert [
        (s.user_id, s.room_identity, s.text, s.start_ms, s.end_ms) for s in room.segments()
    ] == [
        (diego.user_id, room.diego, "The API is done", 1000, 5000),
        (angelica.user_id, room.angelica, "I am blocked", 2000, 4000),
        (oscar.user_id, room.oscar, "I will review it", 3000, 6000),
    ]


async def test_a_name_said_aloud_keeps_the_segment_with_the_track_it_came_from() -> None:
    room = Room(
        context=CeremonyContextBuilder().with_three_people().in_language(Language.EN).build()
    )
    room.transcriber.answers(f"{room.diego}-1", "Angélica is blocked, Oscar will help her")
    room.capture.hears(UtteranceBuilder().said_by(room.diego).build())

    room.live.follow(room.diego)
    room.live.follow(room.angelica)
    room.live.follow(room.oscar)
    await until(lambda: bool(room.segments()))

    diego = room.context.participants[0]
    assert [(s.user_id, s.room_identity, s.text) for s in room.segments()] == [
        (diego.user_id, room.diego, "Angélica is blocked, Oscar will help her")
    ]


async def test_a_final_that_lands_after_its_speaker_left_is_still_theirs() -> None:
    room = Room()
    decoded = asyncio.Event()
    room.transcriber.answers(f"{room.diego}-1", "Leaving now", until=decoded)
    room.capture.hears(UtteranceBuilder().said_by(room.diego).build())
    room.live.follow(room.diego)
    await until(lambda: bool(room.transcriber.sent))

    room.live.unfollow(room.diego)
    await until(lambda: not room.capture.is_open(room.diego))
    decoded.set()
    await until(lambda: bool(room.segments()))

    diego = room.context.participants[0]
    assert [(s.user_id, s.room_identity, s.text) for s in room.segments()] == [
        (diego.user_id, room.diego, "Leaving now")
    ]
    assert room.live.followed == set()


async def test_times_are_milliseconds_since_the_daily_started_and_never_before_it() -> None:
    room = Room()
    room.transcriber.answers(f"{room.diego}-1", "Started before the daily")
    room.transcriber.answers(f"{room.diego}-2", "Said during the daily")
    room.capture.hears(
        UtteranceBuilder().said_by(room.diego).spanning(998.0, 1000.4).build(),
        UtteranceBuilder().said_by(room.diego).spanning(1001.25, 1003.5).build(),
    )

    room.live.follow(room.diego)
    await until(lambda: len(room.segments()) == 2)

    assert [(s.start_ms, s.end_ms) for s in room.segments()] == [(0, 400), (1250, 3500)]


async def test_a_segment_without_words_is_not_kept() -> None:
    room = Room()
    room.capture.hears(UtteranceBuilder().said_by(room.diego).build())

    room.live.follow(room.diego)
    await until(lambda: room.transcriber.transcribed == 1)
    await room.all_in_flight_done()

    assert room.segments() == []


async def test_the_audio_and_the_team_language_go_to_the_service() -> None:
    room = Room()
    room.capture.hears(UtteranceBuilder().said_by(room.diego).with_audio(b"RIFF-wav").build())

    room.live.follow(room.diego)
    await until(lambda: bool(room.transcriber.sent))

    assert room.transcriber.sent == [(f"{room.diego}-1", b"RIFF-wav", Language.EN)]


async def test_one_unanswered_segment_is_lost_but_a_ready_service_keeps_the_daily_going(
    caplog: pytest.LogCaptureFixture,
) -> None:
    # A transient 503, one bad event or one long segment timing out on CPU.
    room = Room()
    room.transcriber.fails(
        f"{room.diego}-1", TranscriptionUnavailableError("speaches answered 503"), "Yester"
    )
    room.transcriber.answers(f"{room.diego}-2", "Still heard")
    room.capture.hears(
        UtteranceBuilder().said_by(room.diego).spanning(1001.0, 1002.0).build(),
        UtteranceBuilder().said_by(room.diego).spanning(1003.0, 1004.0).build(),
    )

    room.live.follow(room.diego)
    await until(lambda: room.transcriber.availability_checks == 1 and bool(room.segments()))
    await room.all_in_flight_done()

    assert room.transcriber.availability_checks == 1
    assert not room.live.unavailable
    assert room.unavailable == []
    assert room.live.partials == {}
    assert [s.text for s in room.segments()] == ["Still heard"]
    assert f"Segment {room.diego}-1 was lost" in caplog.text
    assert "Yester" not in caplog.text


async def test_an_unexpected_error_in_one_segment_loses_only_that_segment(
    caplog: pytest.LogCaptureFixture,
) -> None:
    room = Room()
    room.transcriber.fails(f"{room.diego}-1", RuntimeError("bug"), "Yester")
    room.transcriber.answers(f"{room.diego}-2", "Still heard")
    room.transcriber.answers(f"{room.angelica}-1", "Me too")
    room.capture.hears(
        UtteranceBuilder().said_by(room.diego).spanning(1001.0, 1002.0).build(),
        UtteranceBuilder().said_by(room.diego).spanning(1003.0, 1004.0).build(),
        UtteranceBuilder().said_by(room.angelica).spanning(1005.0, 1006.0).build(),
    )

    room.live.follow(room.diego)
    room.live.follow(room.angelica)
    await until(lambda: len(room.segments()) == 2)
    assert room.live.followed == {room.diego, room.angelica}
    await room.all_in_flight_done()

    assert not room.live.unavailable
    assert room.unavailable == []
    assert room.transcriber.availability_checks == 0
    assert room.live.partials == {}
    assert [s.text for s in room.segments()] == ["Still heard", "Me too"]
    assert f"Segment {room.diego}-1 could not be transcribed" in caplog.text


async def test_when_the_service_is_down_capture_stops_and_degraded_mode_starts_once() -> None:
    room = Room(FakeTranscriber(failing=True))
    room.capture.hears(
        UtteranceBuilder().said_by(room.diego).build(),
        UtteranceBuilder().said_by(room.angelica).build(),
    )

    room.live.follow(room.diego)
    room.live.follow(room.angelica)
    await until(lambda: bool(room.unavailable))
    await room.all_in_flight_done()

    assert room.unavailable == [DEGRADATION_DETAIL]
    assert room.live.unavailable
    assert room.transcriber.availability_checks >= 1
    assert room.live.followed == set()
    assert not room.capture.is_open(room.diego)
    assert not room.capture.is_open(room.angelica)


async def test_once_degraded_nobody_is_captured_again() -> None:
    room = Room(FakeTranscriber(failing=True))
    room.capture.hears(UtteranceBuilder().said_by(room.diego).build())
    room.live.follow(room.diego)
    await until(lambda: room.live.unavailable and room.live.followed == set())

    room.live.follow(room.angelica)

    # ``follow`` registers a capture at once; refused, there is none to wait for.
    assert room.live.followed == set()
    assert room.capture.followed == [room.diego]


async def test_the_service_going_down_mid_daily_keeps_what_was_already_heard() -> None:
    room = Room()
    room.transcriber.answers(f"{room.diego}-1", "Before the outage")
    room.capture.hears(UtteranceBuilder().said_by(room.diego).spanning(1001.0, 1002.0).build())
    room.live.follow(room.diego)
    await until(lambda: bool(room.segments()))

    room.transcriber.go_down()
    room.capture.hears(UtteranceBuilder().said_by(room.diego).spanning(1004.0, 1005.0).build())
    await until(lambda: bool(room.unavailable))
    await room.all_in_flight_done()

    assert room.unavailable == [DEGRADATION_DETAIL]
    assert [s.text for s in room.segments()] == ["Before the outage"]


@pytest.mark.parametrize(
    ("delay", "level"), [(1.2, logging.INFO), (5.5, logging.WARNING)], ids=["on_time", "late"]
)
async def test_the_delay_to_the_final_text_is_logged_without_the_text(
    delay: float, level: int, caplog: pytest.LogCaptureFixture
) -> None:
    room = Room()
    decoded = asyncio.Event()
    room.transcriber.answers(f"{room.diego}-1", "Something private", "Something", until=decoded)
    room.capture.hears(UtteranceBuilder().said_by(room.diego).spanning(1001.0, 1003.0).build())
    caplog.set_level(logging.INFO, logger="agilina_agent")

    room.live.follow(room.diego)
    await until(lambda: bool(room.live.partials))
    room.clock.current = 1003.0 + delay
    decoded.set()
    await until(lambda: bool(room.segments()))

    [record] = [r for r in caplog.records if "after the end of speech" in r.getMessage()]
    assert record.levelno == level
    assert f"{room.diego}-1" in record.getMessage()
    assert f"{delay:.2f} s" in record.getMessage()
    assert "Something" not in caplog.text


async def test_stop_waits_for_a_final_in_flight_within_the_grace() -> None:
    room = Room()
    decoded = asyncio.Event()
    room.transcriber.answers(f"{room.diego}-1", "The last words", until=decoded)
    room.capture.hears(UtteranceBuilder().said_by(room.diego).build())
    room.live.follow(room.diego)
    await until(lambda: bool(room.transcriber.sent))

    stopping = asyncio.create_task(room.live.stop(grace_seconds=5.0))
    await until(lambda: not room.capture.is_open(room.diego))
    # Its final cannot land before ``decoded``: stop is still waiting for it.
    assert not stopping.done()

    decoded.set()
    await stopping

    assert [s.text for s in room.segments()] == ["The last words"]


async def test_stop_cancels_a_final_that_does_not_arrive_within_the_grace() -> None:
    room = Room()
    room.transcriber.answers(f"{room.diego}-1", "Never decoded", "Never", until=asyncio.Event())
    room.capture.hears(UtteranceBuilder().said_by(room.diego).build())
    room.live.follow(room.diego)
    await until(lambda: bool(room.live.partials))

    await room.live.stop(grace_seconds=0.01)

    assert room.segments() == []
    assert room.live.partials == {}


async def test_after_stop_nobody_is_captured_again() -> None:
    room = Room()
    room.live.follow(room.diego)
    await until(lambda: room.capture.is_open(room.diego))
    await room.live.stop(grace_seconds=0.01)

    room.live.follow(room.angelica)

    # ``follow`` registers a capture at once; refused, there is none to wait for.
    assert room.live.followed == set()
    assert room.capture.followed == [room.diego]
    assert not room.capture.is_open(room.angelica)


async def test_someone_who_leaves_and_comes_back_is_captured_again() -> None:
    room = Room()
    room.transcriber.answers(f"{room.diego}-1", "Before leaving")
    room.transcriber.answers(f"{room.diego}-2", "After coming back")
    room.capture.hears(UtteranceBuilder().said_by(room.diego).spanning(1001.0, 1002.0).build())
    room.live.follow(room.diego)
    room.live.follow(room.diego)
    await until(lambda: bool(room.segments()))

    room.live.unfollow(room.diego)
    await until(lambda: not room.capture.is_open(room.diego))

    room.capture.hears(UtteranceBuilder().said_by(room.diego).spanning(1010.0, 1011.0).build())
    room.live.follow(room.diego)
    await until(lambda: len(room.segments()) == 2)

    assert room.capture.followed == [room.diego, room.diego]
    assert [s.text for s in room.segments()] == ["Before leaving", "After coming back"]


async def test_a_capture_that_ends_on_its_own_can_be_followed_again() -> None:
    room = Room()
    room.live.follow(room.diego)
    await until(lambda: room.capture.is_open(room.diego))

    room.capture.leaves(room.diego)
    await until(lambda: room.live.followed == set())

    room.live.follow(room.diego)
    await until(lambda: room.capture.followed == [room.diego, room.diego])
    assert room.live.followed == {room.diego}


async def test_a_broken_microphone_stream_does_not_stop_the_others() -> None:
    room = Room()
    room.transcriber.answers(f"{room.angelica}-1", "Still heard")
    room.live.follow(room.diego)
    room.live.follow(room.angelica)
    await until(lambda: room.capture.is_open(room.diego) and room.capture.is_open(room.angelica))

    room.capture.breaks(room.diego, RuntimeError("track gone"))
    room.capture.hears(UtteranceBuilder().said_by(room.angelica).build())
    await until(lambda: bool(room.segments()) and room.live.followed == {room.angelica})

    assert [s.text for s in room.segments()] == ["Still heard"]


async def test_an_announcement_that_fails_does_not_break_the_degraded_mode(
    caplog: pytest.LogCaptureFixture,
) -> None:
    room = Room(FakeTranscriber(failing=True), announcement_failure=RuntimeError("no voice"))
    room.capture.hears(UtteranceBuilder().said_by(room.diego).build())

    room.live.follow(room.diego)
    await until(lambda: "Announcing the degraded mode failed" in caplog.text)

    assert room.unavailable == [DEGRADATION_DETAIL]
    assert room.live.unavailable
