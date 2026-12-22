"""``CeremonyBroadcaster`` in memory: what the agent told the room, and to whom."""

from dataclasses import dataclass, field

from agilina_shared.room_protocol import CeremonyState, Modal


@dataclass
class RecordingBroadcaster:
    states: list[tuple[CeremonyState, str | None]] = field(default_factory=list)
    modals: list[tuple[Modal, str]] = field(default_factory=list)
    room: object = None

    async def publish_state(self, state: CeremonyState, to: str | None = None) -> None:
        self.states.append((state, to))

    async def open_modal(self, modal: Modal, to: str) -> None:
        self.modals.append((modal, to))

    def for_room(self, room: object) -> "RecordingBroadcaster":
        """The factory ``RoomJob`` receives: remembers the room and is the broadcaster."""
        self.room = room
        return self
