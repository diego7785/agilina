from typing import Literal

from pydantic import BaseModel, ConfigDict


class ControlMessage(BaseModel):
    """Base of the controls a person sends to the agent, as the payload of the
    ``agilina.control`` RPC.

    They come from browsers, not from another deployable of the system, so unknown fields are
    ignored instead of refused, and there is no sender field at all: the agent takes the sender
    from the identity LiveKit signed in the token (``caller_identity``), never from the message.
    A ``"sender"`` someone adds changes nothing.
    """

    model_config = ConfigDict(extra="ignore", frozen=True)

    v: Literal[1]
