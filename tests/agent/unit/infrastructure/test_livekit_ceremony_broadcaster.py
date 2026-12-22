"""The ceremony state and the modals travel as reliable messages on the ``agilina.ceremony``
topic, to everyone or to one person (AGI-65)."""

import json

from agilina_agent.infrastructure.livekit_ceremony_broadcaster import LiveKitCeremonyBroadcaster
from agilina_shared.room_protocol import (
    CEREMONY_TOPIC,
    CeremonyPhase,
    CeremonyState,
    Modal,
    ModalKind,
)
from tests.agent.doubles import FakeJobContext, PublishedData


async def test_the_state_goes_to_everyone_on_the_ceremony_topic() -> None:
    room = FakeJobContext("acme-room").room
    state = CeremonyState(phase=CeremonyPhase.IN_PROGRESS, turn="ana")

    await LiveKitCeremonyBroadcaster(room).publish_state(state)  # type: ignore[arg-type]

    assert room.local_participant.published == [
        PublishedData(
            state.to_json(), reliable=True, topic=CEREMONY_TOPIC, destination_identities=[]
        )
    ]
    assert json.loads(room.local_participant.published[0].payload)["turn"] == "ana"


async def test_the_state_can_go_to_only_the_person_who_joined() -> None:
    room = FakeJobContext("acme-room").room
    state = CeremonyState(phase=CeremonyPhase.WAITING)

    await LiveKitCeremonyBroadcaster(room).publish_state(state, to="ana")  # type: ignore[arg-type]

    [published] = room.local_participant.published
    assert published.destination_identities == ["ana"]


async def test_a_modal_goes_only_to_its_addressee() -> None:
    room = FakeJobContext("acme-room").room
    modal = Modal(modal_id="m-1", kind=ModalKind.STILL_TALKING)

    await LiveKitCeremonyBroadcaster(room).open_modal(modal, to="ana")  # type: ignore[arg-type]

    assert room.local_participant.published == [
        PublishedData(
            modal.to_json(), reliable=True, topic=CEREMONY_TOPIC, destination_identities=["ana"]
        )
    ]
