"""Version and names of the room protocol (docs/protocolo-sala.md).

The protocol has its own version, apart from ``CONTRACT_VERSION``: that one is the contract
between the worker and the API, this one is between the browsers and the agent. A change that
an older page or agent would not understand bumps it, and both sides change in the same commit.
"""

from typing import Final

ROOM_PROTOCOL_VERSION: Final = 1
"""The ``v`` every message carries."""

CONTROL_METHOD: Final = "agilina.control"
"""The LiveKit RPC method the agent registers: the only way a control reaches it."""

CEREMONY_TOPIC: Final = "agilina.ceremony"
"""The data channel topic the agent publishes the ceremony state and the modals on."""
