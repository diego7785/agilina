"""Agilina publishes its state, waits for the first person and greets once per room on
standby without transcribing (CA2-CA6). Without the context there is no facilitation:
Agilina says so in the room (CA5). What the voice cannot say is shown as text in the
room, and the ceremony goes on (AGI-69, CA4). The room controls arrive as an RPC whose
sender is the identity LiveKit signed, and the room gets the ceremony state (AGI-65).

Once the daily starts, the microphone of every roster participant is transcribed; if the
service fails, Agilina says so, the room shows «Sin facilitación» and the daily goes on;
and when the job ends the whole transcript is delivered once (AGI-120), each segment with the
identity of the track it was heard from, also when several people speak at once (AGI-67)."""

import asyncio
import json
import logging

import pytest
from livekit.agents import AutoSubscribe

from agilina_agent.application.live_transcription import DEGRADATION_DETAIL
from agilina_agent.domain.facilitation import FacilitationState
from agilina_agent.infrastructure.speech_synthesizers import RecordingSynthesizer
from agilina_agent.presentation import room_job
from agilina_agent.presentation.room_job import STATE_ATTRIBUTE, TEXT_ATTRIBUTE, RoomJob
from agilina_shared import room_name_for
from agilina_shared.contract import CeremonyContext, TranscriptSegment
from agilina_shared.enums import CeremonyEventType, CeremonyStatus, Language
from agilina_shared.i18n import render_text
from agilina_shared.room_protocol import (
    CONTROL_METHOD,
    CeremonyPhase,
    CeremonyState,
    ControlOutcome,
    ControlType,
    RejectionReason,
)
from tests.agent.builders import UtteranceBuilder
from tests.agent.doubles import (
    FakeAgilinaApi,
    FakeClock,
    FakeJobContext,
    FakeMonotonicClock,
    FakeSpeechCapture,
    FakeTranscriber,
    RecordedSleep,
    RecordingBroadcaster,
    RecordingControlHandler,
    ScriptedSynthesizer,
    until,
)
from tests.shared.builders import (
    CLOSED_AT,
    NOW,
    STARTED_AT,
    TENANT,
    CeremonyContextBuilder,
    ParticipantContextBuilder,
)


class Daily:
    """The room of a daily of Diego (the Admin) and Angélica, with every collaborator of the
    job in memory. ``run`` joins the room and leaves Agilina on standby."""

    def __init__(
        self,
        context: CeremonyContext | None = None,
        *,
        api: FakeAgilinaApi | None = None,
        transcriber: FakeTranscriber | None = None,
        synthesizer: ScriptedSynthesizer | None = None,
        dev_start_after: float | None = None,
    ) -> None:
        self.context = context or CeremonyContextBuilder().build()
        self.diego, self.angelica = (p.room_identity for p in self.context.participants[:2])
        self.api = api or FakeAgilinaApi(context=self.context)
        self.transcriber = transcriber or FakeTranscriber()
        self.synthesizer = synthesizer or ScriptedSynthesizer()
        self.capture = FakeSpeechCapture()
        self.broadcaster = RecordingBroadcaster()
        self.clock = FakeClock(STARTED_AT)
        self.monotonic = FakeMonotonicClock(1000.0)
        self.sleep = RecordedSleep()
        self.ctx = FakeJobContext(self.context.room)
        self.job = RoomJob(
            self.api,
            self.synthesizer,
            self.transcriber,
            default_language=Language.ES,
            capture=self.capture,
            now=self.clock,
            monotonic=self.monotonic,
            sleep=self.sleep,
            dev_start_after=dev_start_after,
            broadcaster_for=self.broadcaster.for_room,
        )

    @property
    def attributes(self) -> dict[str, str]:
        return self.ctx.room.local_participant.attributes

    async def run(self) -> None:
        await self.job.run(self.ctx)  # type: ignore[arg-type]

    async def start_by(self, room_identity: str) -> None:
        await self.job.start_daily(self.ctx, room_identity)  # type: ignore[arg-type]

    def heard(self) -> list[TranscriptSegment]:
        """The final texts kept so far, in the order they were said."""
        if self.job.record is None:
            return []
        return self.job.record.result(CLOSED_AT).segments


@pytest.mark.parametrize("language", [Language.ES, Language.EN])
async def test_without_the_context_agilina_announces_it_and_does_not_facilitate(
    language: Language,
) -> None:
    ceremony_id = CeremonyContextBuilder().build().ceremony_id
    api = FakeAgilinaApi(context=None)
    synthesizer = RecordingSynthesizer()
    job = RoomJob(
        api,
        synthesizer,
        FakeTranscriber(),
        default_language=language,
        capture=FakeSpeechCapture(),
        broadcaster_for=RecordingBroadcaster().for_room,
    )
    ctx = FakeJobContext(room_name_for(TENANT, ceremony_id))

    await job.run(ctx)

    assert api.asked == [(TENANT, ceremony_id)]
    assert synthesizer.spoken == [(language, render_text("context_unavailable", language))]
    assert job.machine is None
    assert ctx.room.local_participant.attributes == {STATE_ATTRIBUTE: "no_facilitation"}


@pytest.mark.parametrize("room_name", ["lobby", "acme-not-a-ceremony", ""])
async def test_a_room_not_named_after_a_ceremony_is_announced_without_asking_the_api(
    room_name: str,
) -> None:
    api = FakeAgilinaApi(context=CeremonyContextBuilder().build())
    synthesizer = RecordingSynthesizer()
    job = RoomJob(
        api,
        synthesizer,
        FakeTranscriber(),
        default_language=Language.ES,
        capture=FakeSpeechCapture(),
        broadcaster_for=RecordingBroadcaster().for_room,
    )
    ctx = FakeJobContext(room_name)

    await job.run(ctx)

    assert api.asked == []
    assert synthesizer.spoken == [(Language.ES, render_text("context_unavailable", Language.ES))]
    assert job.machine is None
    assert ctx.room.local_participant.attributes == {STATE_ATTRIBUTE: "no_facilitation"}


async def test_with_the_context_the_facilitation_is_created_for_that_ceremony() -> None:
    context = CeremonyContextBuilder().for_tenant("ecomoda").build()
    api = FakeAgilinaApi(context=context)
    synthesizer = RecordingSynthesizer()
    job = RoomJob(
        api,
        synthesizer,
        FakeTranscriber(),
        default_language=Language.ES,
        capture=FakeSpeechCapture(),
        broadcaster_for=RecordingBroadcaster().for_room,
    )
    ctx = FakeJobContext(context.room)

    await job.run(ctx)

    assert api.asked == [("ecomoda", context.ceremony_id)]
    assert job.machine is not None
    assert job.machine.context == context
    assert ctx.subscribed == AutoSubscribe.AUDIO_ONLY
    assert render_text("context_unavailable", Language.ES) not in [
        text for _, text in synthesizer.spoken
    ]


@pytest.mark.parametrize(
    ("team_language", "default_language"),
    [(Language.ES, Language.EN), (Language.EN, Language.ES)],
)
async def test_with_the_context_agilina_greets_once_in_the_team_language(
    team_language: Language, default_language: Language
) -> None:
    context = CeremonyContextBuilder().in_language(team_language).build()
    synthesizer = RecordingSynthesizer()
    job = RoomJob(
        FakeAgilinaApi(context=context),
        synthesizer,
        FakeTranscriber(),
        default_language=default_language,
        capture=FakeSpeechCapture(),
        broadcaster_for=RecordingBroadcaster().for_room,
    )

    await job.run(FakeJobContext(context.room))

    greeting = render_text(
        "standby_greeting",
        team_language,
        day=context.sprint_day,
        total=context.sprint_total_days,
    )
    assert synthesizer.spoken == [(team_language, greeting)]


async def test_with_the_context_agilina_publishes_it_is_on_standby() -> None:
    context = CeremonyContextBuilder().build()
    job = RoomJob(
        FakeAgilinaApi(context=context),
        RecordingSynthesizer(),
        FakeTranscriber(),
        default_language=Language.ES,
        capture=FakeSpeechCapture(),
        broadcaster_for=RecordingBroadcaster().for_room,
    )
    ctx = FakeJobContext(context.room)

    await job.run(ctx)

    assert ctx.room.local_participant.attributes == {STATE_ATTRIBUTE: "standby"}


async def test_agilina_waits_for_the_first_person_before_speaking() -> None:
    context = CeremonyContextBuilder().build()
    synthesizer = RecordingSynthesizer()
    job = RoomJob(
        FakeAgilinaApi(context=context),
        synthesizer,
        FakeTranscriber(),
        default_language=Language.ES,
        capture=FakeSpeechCapture(),
        broadcaster_for=RecordingBroadcaster().for_room,
    )
    ctx = FakeJobContext(context.room, nobody_yet=True)

    running = asyncio.create_task(job.run(ctx))
    await asyncio.sleep(0)
    await asyncio.sleep(0)

    assert not running.done()
    assert ctx.waited_for_participant == 1
    assert ctx.room.local_participant.attributes == {STATE_ATTRIBUTE: "standby"}
    assert synthesizer.spoken == []

    ctx.person_joins()
    await running

    assert ctx.waited_for_participant == 1
    assert len(synthesizer.spoken) == 1


@pytest.mark.parametrize("has_context", [True, False], ids=["with_context", "without_context"])
async def test_on_standby_agilina_never_captures_nor_calls_the_transcriber(
    has_context: bool,
) -> None:
    context = CeremonyContextBuilder().build()
    transcriber = FakeTranscriber()
    capture = FakeSpeechCapture()
    job = RoomJob(
        FakeAgilinaApi(context=context if has_context else None),
        RecordingSynthesizer(),
        transcriber,
        default_language=Language.ES,
        capture=capture,
        broadcaster_for=RecordingBroadcaster().for_room,
    )
    ctx = FakeJobContext(context.room)
    ctx.room.already_in(*(p.room_identity for p in context.participants))

    await job.run(ctx)
    ctx.room.person_connects(str(ParticipantContextBuilder().build().user_id))

    # Without a started daily there is no transcription to schedule a capture.
    assert job.live is None
    assert capture.followed == []
    assert transcriber.transcribed == 0
    assert transcriber.availability_checks == 0
    assert job.record is None


@pytest.mark.parametrize("has_context", [True, False], ids=["with_context", "without_context"])
async def test_a_greeting_the_voice_cannot_say_is_shown_as_text(has_context: bool) -> None:
    context = CeremonyContextBuilder().in_language(Language.EN).build()
    synthesizer = ScriptedSynthesizer(failing={0})
    job = RoomJob(
        FakeAgilinaApi(context=context if has_context else None),
        synthesizer,
        FakeTranscriber(),
        default_language=Language.ES,
        capture=FakeSpeechCapture(),
        broadcaster_for=RecordingBroadcaster().for_room,
    )
    ctx = FakeJobContext(context.room)

    await job.run(ctx)

    [(language, greeting)] = synthesizer.attempted
    assert language is (Language.EN if has_context else Language.ES)
    assert ctx.room.local_participant.attributes == {
        STATE_ATTRIBUTE: "standby" if has_context else "no_facilitation",
        TEXT_ATTRIBUTE: greeting,
    }


async def test_a_greeting_the_voice_says_shows_no_text() -> None:
    context = CeremonyContextBuilder().build()
    job = RoomJob(
        FakeAgilinaApi(context=context),
        ScriptedSynthesizer(),
        FakeTranscriber(),
        default_language=Language.ES,
        capture=FakeSpeechCapture(),
        broadcaster_for=RecordingBroadcaster().for_room,
    )
    ctx = FakeJobContext(context.room)

    await job.run(ctx)

    assert TEXT_ATTRIBUTE not in ctx.room.local_participant.attributes


async def test_the_text_goes_away_once_the_voice_is_heard_again() -> None:
    context = CeremonyContextBuilder().build()
    job = RoomJob(
        FakeAgilinaApi(context=context),
        ScriptedSynthesizer(failing={0, 1}),
        FakeTranscriber(),
        default_language=Language.ES,
        capture=FakeSpeechCapture(),
        broadcaster_for=RecordingBroadcaster().for_room,
    )
    ctx = FakeJobContext(context.room)
    attributes = ctx.room.local_participant.attributes

    await job.say(ctx, "Primera", Language.ES)  # type: ignore[arg-type]
    assert attributes[TEXT_ATTRIBUTE] == "Primera"

    await job.say(ctx, "Segunda", Language.ES)  # type: ignore[arg-type]
    assert attributes[TEXT_ATTRIBUTE] == "Segunda"

    await job.say(ctx, "Tercera", Language.ES)  # type: ignore[arg-type]
    assert attributes[TEXT_ATTRIBUTE] == ""


# ----------------------------------------------------------- start of the daily (AGI-120) --


async def test_the_admin_starting_the_daily_captures_the_roster_in_the_room_and_who_joins() -> None:
    daily = Daily()
    stranger = str(ParticipantContextBuilder().build().user_id)
    daily.ctx.room.already_in(daily.diego, stranger)
    await daily.run()

    await daily.start_by(daily.diego)
    await until(lambda: daily.capture.followed == [daily.diego])

    daily.ctx.room.person_connects(daily.angelica)
    daily.ctx.room.person_connects("agent-AJ_another")
    await until(lambda: daily.capture.followed == [daily.diego, daily.angelica])

    assert daily.job.live is not None
    assert daily.job.live.followed == {daily.diego, daily.angelica}
    assert daily.job.machine is not None
    assert daily.job.machine.state is FacilitationState.GREETING


async def test_someone_who_joined_on_standby_is_captured_once_the_daily_starts() -> None:
    daily = Daily()
    await daily.run()

    daily.ctx.room.person_connects(daily.angelica)
    assert daily.job.live is None

    await daily.start_by(daily.diego)

    await until(lambda: daily.capture.followed == [daily.angelica])


async def test_someone_who_leaves_and_comes_back_is_captured_again() -> None:
    daily = Daily()
    daily.ctx.room.already_in(daily.angelica)
    await daily.run()
    await daily.start_by(daily.diego)
    await until(lambda: daily.capture.is_open(daily.angelica))

    daily.ctx.room.person_leaves(daily.angelica)
    await until(lambda: not daily.capture.is_open(daily.angelica))

    daily.ctx.room.person_connects(daily.angelica)
    await until(lambda: daily.capture.is_open(daily.angelica))

    assert daily.capture.followed == [daily.angelica, daily.angelica]


async def test_a_member_cannot_start_the_daily_and_a_second_start_changes_nothing() -> None:
    daily = Daily()
    daily.ctx.room.already_in(daily.angelica)
    await daily.run()

    await daily.start_by(daily.angelica)
    assert daily.job.record is None
    assert daily.job.live is None

    await daily.start_by(daily.diego)
    record, live = daily.job.record, daily.job.live
    await daily.start_by(daily.diego)

    assert (daily.job.record, daily.job.live) == (record, live)
    await until(lambda: daily.capture.followed == [daily.angelica])
    greetings = [text for _, text in daily.synthesizer.attempted if "Empecemos" in text]
    assert len(greetings) == 1


async def test_without_the_context_the_daily_cannot_start() -> None:
    daily = Daily(api=FakeAgilinaApi(context=None))
    daily.ctx.room.already_in(daily.diego)
    await daily.run()

    await daily.start_by(daily.diego)

    assert daily.job.record is None
    assert daily.job.live is None


@pytest.mark.parametrize("language", [Language.ES, Language.EN])
async def test_agilina_greets_the_start_of_the_daily_in_the_team_language(
    language: Language,
) -> None:
    daily = Daily(CeremonyContextBuilder().in_language(language).build())
    await daily.run()

    await daily.start_by(daily.diego)

    greeting = render_text(
        "greeting", language, day=daily.context.sprint_day, total=daily.context.sprint_total_days
    )
    assert daily.synthesizer.attempted[-1] == (language, greeting)


async def test_the_development_trigger_starts_the_daily_for_the_admin_after_its_wait() -> None:
    daily = Daily(dev_start_after=12.0)
    daily.ctx.room.already_in(daily.angelica)

    await daily.run()

    assert daily.sleep.waits == [12.0]
    assert daily.job.record is not None
    await until(lambda: daily.capture.followed == [daily.angelica])


async def test_without_the_development_trigger_the_daily_does_not_start_on_its_own() -> None:
    daily = Daily()
    daily.ctx.room.already_in(daily.angelica)

    await daily.run()

    assert daily.sleep.waits == []
    assert daily.job.record is None


async def test_the_development_trigger_needs_an_admin_in_the_roster() -> None:
    members_only = CeremonyContextBuilder().with_participants(
        ParticipantContextBuilder().named("Angélica").in_turn(1).build(),
        ParticipantContextBuilder().named("Oscar").in_turn(2).build(),
    )
    daily = Daily(members_only.build(), dev_start_after=12.0)

    await daily.run()

    assert daily.sleep.waits == []
    assert daily.job.record is None


async def test_the_room_sees_the_daily_in_progress_and_then_degraded_when_the_service_fails() -> (
    None
):
    daily = Daily(transcriber=FakeTranscriber(failing=True))
    daily.ctx.room.already_in(daily.diego)
    daily.capture.hears(UtteranceBuilder().said_by(daily.diego).build())
    await daily.run()

    await daily.start_by(daily.diego)
    await until(lambda: daily.attributes[STATE_ATTRIBUTE] == "no_facilitation")

    # To everyone (None): waiting when Agilina joins, in progress at the start, then degraded.
    assert [(state.phase, to) for state, to in daily.broadcaster.states] == [
        (CeremonyPhase.WAITING, None),
        (CeremonyPhase.IN_PROGRESS, None),
        (CeremonyPhase.DEGRADED, None),
    ]


# --------------------------------------------------------------- degraded mode (AGI-120) --


@pytest.mark.parametrize("language", [Language.ES, Language.EN])
async def test_when_the_service_fails_agilina_says_so_and_the_daily_goes_on_without_her(
    language: Language,
) -> None:
    daily = Daily(
        CeremonyContextBuilder().in_language(language).build(),
        transcriber=FakeTranscriber(failing=True),
    )
    daily.ctx.room.already_in(daily.diego)
    daily.capture.hears(UtteranceBuilder().said_by(daily.diego).build())
    await daily.run()

    await daily.start_by(daily.diego)
    degraded = (language, render_text("degraded", language))
    await until(lambda: daily.synthesizer.attempted[-1] == degraded)

    assert daily.attributes[STATE_ATTRIBUTE] == "no_facilitation"
    assert daily.job.machine is not None
    assert daily.job.machine.state is FacilitationState.DEGRADED
    assert daily.transcriber.transcribed == 1
    assert not daily.capture.is_open(daily.diego)

    daily.capture.hears(UtteranceBuilder().said_by(daily.diego).build())
    daily.ctx.room.person_connects(daily.angelica)

    # Refused at once: no capture is scheduled, so no more audio can reach the service.
    assert daily.job.live is not None
    assert daily.job.live.followed == set()
    assert daily.capture.followed == [daily.diego]
    assert daily.transcriber.transcribed == 1
    assert (
        len([t for _, t in daily.synthesizer.attempted if t == render_text("degraded", language)])
        == 1
    )


async def test_a_degraded_announcement_the_voice_cannot_say_is_shown_as_text() -> None:
    # Sentences: 0 the standby greeting, 1 the start of the daily, 2 the degraded mode.
    daily = Daily(
        transcriber=FakeTranscriber(failing=True), synthesizer=ScriptedSynthesizer(failing={2})
    )
    daily.ctx.room.already_in(daily.diego)
    daily.capture.hears(UtteranceBuilder().said_by(daily.diego).build())
    await daily.run()

    await daily.start_by(daily.diego)

    expected = {
        STATE_ATTRIBUTE: "no_facilitation",
        TEXT_ATTRIBUTE: render_text("degraded", Language.ES),
    }
    await until(lambda: daily.attributes == expected)


async def test_a_degraded_daily_is_delivered_as_degraded_when_the_job_ends() -> None:
    daily = Daily(transcriber=FakeTranscriber(failing=True))
    daily.ctx.room.already_in(daily.diego)
    await daily.run()
    await daily.start_by(daily.diego)
    daily.clock.current = NOW
    daily.capture.hears(UtteranceBuilder().said_by(daily.diego).build())
    await until(lambda: daily.job.record is not None and daily.job.record.is_degraded)
    daily.clock.current = CLOSED_AT

    await daily.job.finish()

    [(_, result)] = daily.api.delivered
    assert result.status is CeremonyStatus.DEGRADED
    assert result.degraded
    assert result.degradation_detail == DEGRADATION_DETAIL
    assert [(event.type, event.at) for event in result.events] == [
        (CeremonyEventType.CEREMONY_STARTED, STARTED_AT),
        (CeremonyEventType.DEGRADED, NOW),
        (CeremonyEventType.CEREMONY_CLOSED, CLOSED_AT),
    ]


async def test_what_was_heard_before_the_service_went_down_is_delivered_as_degraded() -> None:
    daily = Daily()
    diego = daily.context.participants[0]
    daily.ctx.room.already_in(daily.diego)
    daily.transcriber.answers(f"{daily.diego}-1", "Ayer cerré la historia")
    daily.capture.hears(UtteranceBuilder().said_by(daily.diego).spanning(1005.0, 1007.5).build())
    await daily.run()
    await daily.start_by(daily.diego)
    await until(lambda: len(daily.heard()) == 1)

    daily.transcriber.go_down()
    daily.clock.current = NOW
    daily.capture.hears(UtteranceBuilder().said_by(daily.diego).spanning(1009.0, 1010.0).build())
    await until(lambda: daily.job.record is not None and daily.job.record.is_degraded)
    daily.clock.current = CLOSED_AT

    await daily.job.finish()

    [(_, result)] = daily.api.delivered
    assert result.status is CeremonyStatus.DEGRADED
    assert [event.type for event in result.events] == [
        CeremonyEventType.CEREMONY_STARTED,
        CeremonyEventType.DEGRADED,
        CeremonyEventType.CEREMONY_CLOSED,
    ]
    assert [(s.user_id, s.text, s.start_ms, s.end_ms) for s in result.segments] == [
        (diego.user_id, "Ayer cerré la historia", 5000, 7500)
    ]


# ------------------------------------------------------- delivery on close (AGI-120, CA5) --


async def test_when_the_job_ends_the_whole_transcript_is_delivered_once() -> None:
    daily = Daily()
    diego, angelica = daily.context.participants
    daily.ctx.room.already_in(daily.diego)
    daily.transcriber.answers(f"{daily.diego}-1", "Ayer cerré la historia")
    daily.transcriber.answers(f"{daily.diego}-2", "Hoy sigo con las pruebas")
    daily.capture.hears(
        UtteranceBuilder().said_by(daily.diego).spanning(1005.0, 1007.5).build(),
        UtteranceBuilder().said_by(daily.diego).spanning(1009.0, 1010.0).build(),
    )
    await daily.run()
    await daily.start_by(daily.diego)
    await until(lambda: len(daily.heard()) == 2)
    daily.clock.current = CLOSED_AT

    await daily.job.finish()
    await daily.job.finish()

    [(tenant, result)] = daily.api.delivered
    assert tenant == TENANT
    assert result.ceremony_id == daily.context.ceremony_id
    assert result.status is CeremonyStatus.COMPLETED
    assert (result.started_at, result.closed_at) == (STARTED_AT, CLOSED_AT)
    assert [(s.user_id, s.text, s.start_ms, s.end_ms) for s in result.segments] == [
        (diego.user_id, "Ayer cerré la historia", 5000, 7500),
        (diego.user_id, "Hoy sigo con las pruebas", 9000, 10000),
    ]
    assert result.present_participants == [diego.user_id]
    assert result.absent_participants == [angelica.user_id]


async def test_three_people_speaking_at_once_are_delivered_each_with_their_own_identity() -> None:
    daily = Daily(context=CeremonyContextBuilder().with_three_people().build())
    diego, angelica, oscar = daily.context.participants
    daily.ctx.room.already_in(daily.diego, daily.angelica, oscar.room_identity)
    daily.transcriber.answers(f"{daily.diego}-1", "Ayer cerré la historia")
    daily.transcriber.answers(f"{daily.angelica}-1", "Diego me desbloqueó")
    daily.transcriber.answers(f"{oscar.room_identity}-1", "Hoy reviso las pruebas")
    daily.capture.hears(
        UtteranceBuilder().said_by(daily.diego).spanning(1001.0, 1005.0).build(),
        UtteranceBuilder().said_by(daily.angelica).spanning(1002.0, 1004.0).build(),
        UtteranceBuilder().said_by(oscar.room_identity).spanning(1003.0, 1006.0).build(),
    )
    await daily.run()
    await daily.start_by(daily.diego)
    await until(lambda: len(daily.heard()) == 3)
    daily.clock.current = CLOSED_AT

    await daily.job.finish()

    [(_, result)] = daily.api.delivered
    assert [
        (s.user_id, s.room_identity, s.text, s.start_ms, s.end_ms) for s in result.segments
    ] == [
        (diego.user_id, diego.room_identity, "Ayer cerré la historia", 1000, 5000),
        (angelica.user_id, angelica.room_identity, "Diego me desbloqueó", 2000, 4000),
        (oscar.user_id, oscar.room_identity, "Hoy reviso las pruebas", 3000, 6000),
    ]
    assert all(s.room_identity == str(s.user_id) for s in result.segments)
    assert result.present_participants == [diego.user_id, angelica.user_id, oscar.user_id]
    assert result.absent_participants == []


async def test_the_delivery_waits_for_the_final_of_who_was_speaking_at_the_close() -> None:
    daily = Daily()
    diego = daily.context.participants[0]
    daily.ctx.room.already_in(daily.diego)
    decoded = asyncio.Event()
    daily.transcriber.answers(f"{daily.diego}-1", "Y eso es todo", until=decoded)
    daily.capture.hears(UtteranceBuilder().said_by(daily.diego).build())
    await daily.run()
    await daily.start_by(daily.diego)
    await until(lambda: bool(daily.transcriber.sent))

    finishing = asyncio.create_task(daily.job.finish())
    await until(lambda: not daily.capture.is_open(daily.diego))
    # The final cannot land before ``decoded``: nothing is delivered without it.
    assert daily.api.delivered == []
    assert not finishing.done()

    decoded.set()
    await finishing

    [(_, result)] = daily.api.delivered
    assert [(s.user_id, s.text) for s in result.segments] == [(diego.user_id, "Y eso es todo")]


async def test_a_final_that_misses_the_grace_is_left_out_and_the_delivery_does_not_hang(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(room_job, "FINALS_GRACE_SECONDS", 0.01)
    daily = Daily()
    daily.ctx.room.already_in(daily.diego)
    daily.transcriber.answers(f"{daily.diego}-1", "Nunca llega", until=asyncio.Event())
    daily.capture.hears(UtteranceBuilder().said_by(daily.diego).build())
    await daily.run()
    await daily.start_by(daily.diego)
    await until(lambda: bool(daily.transcriber.sent))

    await asyncio.wait_for(daily.job.finish(), timeout=5.0)

    [(_, result)] = daily.api.delivered
    assert result.segments == []
    assert "1 segments had no final text when the daily ended" in caplog.text


async def test_a_daily_that_never_started_delivers_nothing() -> None:
    daily = Daily()
    await daily.run()

    await daily.job.finish()

    assert daily.api.delivered == []


async def test_a_delivery_that_fails_does_not_raise_nor_log_the_transcript(
    caplog: pytest.LogCaptureFixture,
) -> None:
    context = CeremonyContextBuilder().build()
    daily = Daily(
        context, api=FakeAgilinaApi(context, delivery_failure=RuntimeError("422 with body"))
    )
    daily.ctx.room.already_in(daily.diego)
    daily.transcriber.answers(f"{daily.diego}-1", "Algo privado")
    daily.capture.hears(UtteranceBuilder().said_by(daily.diego).build())
    await daily.run()
    await daily.start_by(daily.diego)
    await until(lambda: len(daily.heard()) == 1)

    with caplog.at_level(logging.INFO):
        await daily.job.finish()

    assert len(daily.api.delivered) == 1
    assert "was not delivered (RuntimeError)" in caplog.text
    assert "Algo privado" not in caplog.text


# ------------------------------------------------------- controls (AGI-65) --
def _job(
    context: CeremonyContext | None,
    broadcaster: RecordingBroadcaster | None = None,
    handler: RecordingControlHandler | None = None,
) -> RoomJob:
    return RoomJob(
        FakeAgilinaApi(context=context),
        RecordingSynthesizer(),
        FakeTranscriber(),
        default_language=Language.ES,
        capture=FakeSpeechCapture(),
        broadcaster_for=(broadcaster or RecordingBroadcaster()).for_room,
        handlers=None if handler is None else dict.fromkeys(ControlType, handler),
    )


async def _send(ctx: FakeJobContext, caller_identity: str, payload: str) -> ControlOutcome:
    answer = await ctx.room.local_participant.perform_rpc_from(
        caller_identity, CONTROL_METHOD, payload
    )
    return ControlOutcome.model_validate_json(answer)


async def test_a_control_of_the_roster_with_the_right_role_is_accepted_over_rpc() -> None:
    admin = ParticipantContextBuilder().named("Diego").as_admin().in_turn(1).build()
    context = CeremonyContextBuilder().with_participants(admin).build()
    handler = RecordingControlHandler()
    ctx = FakeJobContext(context.room)
    await _job(context, handler=handler).run(ctx)

    outcome = await _send(ctx, admin.room_identity, '{"v": 1, "type": "end_ceremony"}')

    assert outcome == ControlOutcome.accepted()
    assert [sender for sender, _ in handler.handled] == [admin]


async def test_the_sender_is_the_signed_identity_and_not_the_one_in_the_message() -> None:
    """A member writes the admin's identity in the message: LiveKit's wins (CA2)."""
    admin = ParticipantContextBuilder().named("Diego").as_admin().in_turn(1).build()
    member = ParticipantContextBuilder().named("Angélica").in_turn(2).build()
    context = CeremonyContextBuilder().with_participants(admin, member).build()
    handler = RecordingControlHandler()
    ctx = FakeJobContext(context.room)
    await _job(context, handler=handler).run(ctx)
    spoofed = json.dumps({"v": 1, "type": "end_ceremony", "sender": admin.room_identity})

    outcome = await _send(ctx, member.room_identity, spoofed)

    assert outcome == ControlOutcome.rejected(RejectionReason.ROLE_NOT_ALLOWED)
    assert handler.handled == []


async def test_a_control_from_outside_the_roster_is_rejected_over_rpc() -> None:
    context = CeremonyContextBuilder().build()
    handler = RecordingControlHandler()
    ctx = FakeJobContext(context.room)
    await _job(context, handler=handler).run(ctx)

    outcome = await _send(ctx, "not-invited", '{"v": 1, "type": "start_daily"}')

    assert outcome == ControlOutcome.rejected(RejectionReason.NOT_IN_ROSTER)
    assert handler.handled == []


async def test_without_the_context_controls_are_answered_with_no_facilitation() -> None:
    context = CeremonyContextBuilder().build()
    broadcaster = RecordingBroadcaster()
    ctx = FakeJobContext(context.room)
    await _job(None, broadcaster).run(ctx)

    outcome = await _send(ctx, "anyone", '{"v": 1, "type": "start_daily"}')

    assert outcome == ControlOutcome.rejected(RejectionReason.NO_FACILITATION)
    assert broadcaster.states == []
    assert broadcaster.room is None


async def test_until_its_story_arrives_a_valid_control_is_not_available() -> None:
    admin = ParticipantContextBuilder().as_admin().build()
    context = CeremonyContextBuilder().with_participants(admin).build()
    ctx = FakeJobContext(context.room)
    await _job(context).run(ctx)

    outcome = await _send(ctx, admin.room_identity, '{"v": 1, "type": "start_daily"}')

    assert outcome == ControlOutcome.rejected(RejectionReason.NOT_AVAILABLE)


async def test_those_already_in_the_room_get_the_state_of_the_ceremony() -> None:
    context = CeremonyContextBuilder().build()
    broadcaster = RecordingBroadcaster()
    ctx = FakeJobContext(context.room)

    await _job(context, broadcaster).run(ctx)

    assert broadcaster.room is ctx.room
    assert broadcaster.states == [(CeremonyState(phase=CeremonyPhase.WAITING), None)]


async def test_whoever_joins_late_gets_the_state_only_for_them() -> None:
    context = CeremonyContextBuilder().build()
    broadcaster = RecordingBroadcaster()
    ctx = FakeJobContext(context.room)
    await _job(context, broadcaster).run(ctx)

    await ctx.room.someone_joins("late-arrival")

    assert broadcaster.states[-1] == (CeremonyState(phase=CeremonyPhase.WAITING), "late-arrival")
