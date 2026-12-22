"""LiveKit implementation of ``CeremonyBroadcaster``: reliable messages on the
``agilina.ceremony`` data channel topic (docs/protocolo-sala.md).

Reliable, because a lost state would leave a screen behind until the next change. The room only
takes these messages from an agent, so a person publishing on the same topic changes nothing.
"""

from livekit import rtc

from agilina_shared.room_protocol import CEREMONY_TOPIC, CeremonyState, Modal


class LiveKitCeremonyBroadcaster:
    def __init__(self, room: rtc.Room) -> None:
        self._room = room

    async def publish_state(self, state: CeremonyState, to: str | None = None) -> None:
        await self._publish(state.to_json(), [] if to is None else [to])

    async def open_modal(self, modal: Modal, to: str) -> None:
        await self._publish(modal.to_json(), [to])

    async def _publish(self, payload: str, destinations: list[str]) -> None:
        # No destinations means everyone in the room.
        await self._room.local_participant.publish_data(
            payload, reliable=True, topic=CEREMONY_TOPIC, destination_identities=destinations
        )
