"""The record of a daily keeps what was said attributed to the track it was heard from, in the
order it was said, and becomes the result the API stores (AGI-120, criteria 3 and 5). Who said
it comes from the identity of the track, never from the words: a name said aloud changes
nothing, and two people who speak at once keep their own segments (AGI-67)."""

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


def test_each_of_three_people_is_attributed_to_the_track_they_were_heard_from() -> None:
    context = CeremonyContextBuilder().with_three_people().build()
    record = CeremonyRecord(context, STARTED_AT)

    for turn, participant in enumerate(context.participants):
        record.heard(participant.room_identity, f"Update {turn}", turn * 1000, turn * 1000 + 500)

    assert [(s.user_id, s.room_identity) for s in record.result(CLOSED_AT).segments] == [
        (participant.user_id, participant.room_identity) for participant in context.participants
    ]


def test_a_name_said_aloud_does_not_change_who_said_it() -> None:
    context = CeremonyContextBuilder().with_three_people().build()
    diego, angelica, oscar = context.participants
    record = CeremonyRecord(context, STARTED_AT)

    record.heard(diego.room_identity, "Angélica sigue bloqueada, Oscar la ayuda", 1000, 3000)

    [segment] = record.result(CLOSED_AT).segments
    assert (segment.user_id, segment.room_identity) == (diego.user_id, diego.room_identity)
    assert segment.user_id not in {angelica.user_id, oscar.user_id}


def test_two_people_starting_and_ending_together_keep_their_segments_in_a_fixed_order() -> None:
    context = CeremonyContextBuilder().build()
    diego, angelica = context.participants
    said = {diego.room_identity: "Yo sigo con la API", angelica.room_identity: "Yo con la web"}
    results = []
    for arrival in ([diego, angelica], [angelica, diego]):
        record = CeremonyRecord(context, STARTED_AT)
        for participant in arrival:
            record.heard(participant.room_identity, said[participant.room_identity], 2000, 4500)
        results.append(record.result(CLOSED_AT).segments)

    first, second = results
    assert first == second
    in_identity_order = sorted([diego, angelica], key=lambda p: p.room_identity)
    assert [(s.user_id, s.room_identity, s.text, s.start_ms, s.end_ms) for s in first] == [
        (p.user_id, p.room_identity, said[p.room_identity], 2000, 4500) for p in in_identity_order
    ]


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
    context = CeremonyContextBuilder().with_three_people().build()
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
