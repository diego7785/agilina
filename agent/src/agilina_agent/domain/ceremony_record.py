"""What the worker keeps of a daily while it happens, and the result it becomes at the end.

The record is created when the daily starts and only grows: who was in the room, the final
text of each segment attributed to the track it came from, and the instant the ceremony
went on without transcription, if it did. At the end it becomes the ``CeremonyResult``
the worker hands to the API (AGI-64, AGI-120).

Times of the segments are milliseconds since the daily started (``started_at``), on one
timeline for every speaker. Only roster members are kept: an identity outside the roster
would make the API refuse the whole result.
"""

from dataclasses import dataclass, field
from datetime import datetime

from agilina_shared.contract import (
    CeremonyContext,
    CeremonyEvent,
    CeremonyResult,
    ParticipantContext,
    TranscriptSegment,
)
from agilina_shared.enums import CeremonyEventType, CeremonyStatus


@dataclass
class CeremonyRecord:
    """The daily of one room, from its start to its result. ``started_at`` is in UTC."""

    context: CeremonyContext
    started_at: datetime
    _members: dict[str, ParticipantContext] = field(init=False, repr=False)
    _present: set[str] = field(default_factory=set, init=False, repr=False)
    _segments: list[TranscriptSegment] = field(default_factory=list, init=False, repr=False)
    _degraded_at: datetime | None = field(default=None, init=False)
    _degradation_detail: str | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        self._members = {
            participant.room_identity: participant for participant in self.context.participants
        }

    @property
    def is_degraded(self) -> bool:
        return self._degraded_at is not None

    def is_member(self, room_identity: str) -> bool:
        return room_identity in self._members

    def joined(self, room_identity: str) -> bool:
        """Someone was in the room after the daily started. Only roster members count.

        Present means "in the room at some moment after the start": AGI-120's minimal
        criterion to fill the result, not a product rule; attendance is still to be decided.
        """
        if not self.is_member(room_identity):
            return False
        self._present.add(room_identity)
        return True

    def heard(self, room_identity: str, text: str, start_ms: int, end_ms: int) -> bool:
        """Keeps the final text of a segment, attributed to the track it was heard from.

        Blank text (a segment without speech) and identities outside the roster are not
        kept: the answer says whether it was.
        """
        member = self._members.get(room_identity)
        said = text.strip()
        if member is None or not said:
            return False
        self._segments.append(
            TranscriptSegment(
                user_id=member.user_id,
                room_identity=room_identity,
                text=said,
                start_ms=start_ms,
                end_ms=end_ms,
            )
        )
        return True

    def degraded(self, at: datetime, detail: str) -> None:
        """The transcription stopped answering. Only the first time counts."""
        if self._degraded_at is not None:
            return
        self._degraded_at = at
        self._degradation_detail = detail

    def result(self, closed_at: datetime) -> CeremonyResult:
        """The result of the daily, closed at ``closed_at`` (UTC).

        Segments are ordered by when they were said, not by when their text arrived: the
        order of the list is the position the API stores.
        """
        in_turn_order = sorted(self._members.values(), key=lambda p: p.turn_order)
        segments = sorted(self._segments, key=lambda s: (s.start_ms, s.end_ms, s.room_identity))
        events = [CeremonyEvent(type=CeremonyEventType.CEREMONY_STARTED, at=self.started_at)]
        if self._degraded_at is not None:
            events.append(CeremonyEvent(type=CeremonyEventType.DEGRADED, at=self._degraded_at))
        events.append(CeremonyEvent(type=CeremonyEventType.CEREMONY_CLOSED, at=closed_at))
        return CeremonyResult(
            ceremony_id=self.context.ceremony_id,
            status=CeremonyStatus.DEGRADED if self.is_degraded else CeremonyStatus.COMPLETED,
            started_at=self.started_at,
            closed_at=closed_at,
            present_participants=[
                p.user_id for p in in_turn_order if p.room_identity in self._present
            ],
            absent_participants=[
                p.user_id for p in in_turn_order if p.room_identity not in self._present
            ],
            segments=segments,
            events=events,
            degraded=self.is_degraded,
            degradation_detail=self._degradation_detail,
        )
