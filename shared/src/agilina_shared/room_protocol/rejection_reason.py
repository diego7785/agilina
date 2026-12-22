from enum import StrEnum


class RejectionReason(StrEnum):
    """Why the agent did not carry out a control. Stable codes the room translates."""

    NOT_IN_ROSTER = "not_in_roster"
    """The sender, as LiveKit signed it, is not a participant of this ceremony."""
    ROLE_NOT_ALLOWED = "role_not_allowed"
    """The sender's role cannot perform that control."""
    UNSUPPORTED_VERSION = "unsupported_version"
    """The message speaks another version of the protocol."""
    INVALID_MESSAGE = "invalid_message"
    """Not JSON, an unknown type or a missing field."""
    NOT_AVAILABLE = "not_available"
    """A valid control that the agent cannot carry out yet."""
    NO_FACILITATION = "no_facilitation"
    """The agent has no ceremony context, so there is no roster to check against."""
