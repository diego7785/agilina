"""The record of a daily keeps what was said attributed to the track it was heard from, in the
order it was said, and becomes the result the API stores (AGI-120, criteria 3 and 5)."""

import pytest

from agilina_agent.domain.ceremony_record import CeremonyRecord
from agilina_shared.contract import CeremonyContext, CeremonyResult
from agilina_shared.enums import CeremonyEventType, CeremonyStatus
from tests.shared.builders import (
    CLOSED_AT,
    NOW,
    STARTED_AT,
    CeremonyContextBuilder,
    ParticipantContextBuilder,
)


def _three_people() -> CeremonyContext:
    return (
        CeremonyContextBuilder()
        .with_participants(
            ParticipantContextBuilder().named("Diego").as_admin().in_turn(1).build(),
            ParticipantContextBuilder().named("Angélica").in_turn(2).build(),
            ParticipantContextBuilder().named("Oscar").in_turn(3).build(),
        )
        .build()
    )


def _identities(context: CeremonyContext) -> list[str]:
    return [participant.room_identity for participant in context.participants]


def test_a_segment_is_attributed_to_the_person_of_the_track_it_was_heard_from() -> None:
    context = CeremonyContextBuilder().build()
    diego, angelica = context.participants
    record = CeremonyRecord(context, STARTED_AT)

    assert record.heard(angelica.room_identity, "Terminé la migración", 1200, 3400)

    [segment] = record.result(CLOSED_AT).segments
    assert segment.user_id == angelica.user_id
    assert segment.room_identity == angelica.room_identity
    assert segment.text == "Terminé la migración"
    assert (segment.start_ms, segment.end_ms) == (1200, 3400)
    assert segment.user_id != diego.user_id


@pytest.mark.parametrize("text", ["", "   ", "\n\t"])
def test_a_final_without_words_is_not_kept(text: str) -> None:
    context = CeremonyContextBuilder().build()
    record = CeremonyRecord(context, STARTED_AT)

    assert not record.heard(context.participants[0].room_identity, text, 0, 500)

    assert record.result(CLOSED_AT).segments == []


def test_an_identity_outside_the_roster_never_reaches_the_result() -> None:
    context = CeremonyContextBuilder().build()
    stranger = str(ParticipantContextBuilder().build().user_id)
    record = CeremonyRecord(context, STARTED_AT)

    assert not record.joined(stranger)
    assert not record.heard(stranger, "Hola", 0, 500)

    result = record.result(CLOSED_AT)
    assert result.segments == []
    assert stranger not in {str(user_id) for user_id in result.present_participants}


def test_segments_come_out_in_the_order_they_were_said_whatever_order_they_arrived() -> None:
    context = CeremonyContextBuilder().build()
    diego, angelica = _identities(context)
    record = CeremonyRecord(context, STARTED_AT)

    record.heard(angelica, "segundo", 4000, 6000)
    record.heard(diego, "tercero", 4000, 7000)
    record.heard(diego, "primero", 1000, 3000)

    texts = [segment.text for segment in record.result(CLOSED_AT).segments]
    assert texts == ["primero", "segundo", "tercero"]


def test_a_daily_that_went_well_is_completed_from_its_start_to_its_close() -> None:
    context = CeremonyContextBuilder().build()
    record = CeremonyRecord(context, STARTED_AT)

    result = record.result(CLOSED_AT)

    assert result.ceremony_id == context.ceremony_id
    assert result.status is CeremonyStatus.COMPLETED
    assert (result.started_at, result.closed_at) == (STARTED_AT, CLOSED_AT)
    assert not result.degraded
    assert result.degradation_detail is None
    assert [(event.type, event.at, event.user_id) for event in result.events] == [
        (CeremonyEventType.CEREMONY_STARTED, STARTED_AT, None),
        (CeremonyEventType.CEREMONY_CLOSED, CLOSED_AT, None),
    ]


def test_a_degraded_daily_says_when_and_why_and_keeps_the_first_time() -> None:
    record = CeremonyRecord(CeremonyContextBuilder().build(), STARTED_AT)

    record.degraded(NOW, "The transcription service did not answer")
    record.degraded(CLOSED_AT, "Another failure")

    result = record.result(CLOSED_AT)
    assert result.status is CeremonyStatus.DEGRADED
    assert result.degraded
    assert result.degradation_detail == "The transcription service did not answer"
    assert [(event.type, event.at) for event in result.events] == [
        (CeremonyEventType.CEREMONY_STARTED, STARTED_AT),
        (CeremonyEventType.DEGRADED, NOW),
        (CeremonyEventType.CEREMONY_CLOSED, CLOSED_AT),
    ]


def test_present_and_absent_split_the_roster_in_turn_order() -> None:
    context = _three_people()
    diego, angelica, oscar = context.participants
    record = CeremonyRecord(context, STARTED_AT)

    record.joined(oscar.room_identity)
    record.joined(diego.room_identity)
    record.joined(diego.room_identity)

    result = record.result(CLOSED_AT)
    assert result.present_participants == [diego.user_id, oscar.user_id]
    assert result.absent_participants == [angelica.user_id]


def test_the_result_is_a_valid_contract_result() -> None:
    context = CeremonyContextBuilder().build()
    diego, angelica = _identities(context)
    record = CeremonyRecord(context, STARTED_AT)
    record.joined(diego)
    record.heard(diego, "Ayer cerré el ticket", 0, 1800)
    record.heard(angelica, "Hoy sigo con las pruebas", 2000, 3500)
    record.degraded(NOW, "The transcription service did not answer")

    result = record.result(CLOSED_AT)

    assert CeremonyResult.model_validate_json(result.model_dump_json()) == result
