import json

from pydantic import TypeAdapter, ValidationError

from agilina_shared.room_protocol.control import Control
from agilina_shared.room_protocol.invalid_control_error import InvalidControlError
from agilina_shared.room_protocol.rejection_reason import RejectionReason
from agilina_shared.room_protocol.version import ROOM_PROTOCOL_VERSION

_CONTROL: TypeAdapter[Control] = TypeAdapter(Control)


def parse_control(payload: str) -> Control:
    """The control in ``payload``, or ``InvalidControlError``.

    The version is read first, so a page of another version gets ``unsupported_version``
    instead of a confusing ``invalid_message`` about a field it does not know.
    """
    try:
        data = json.loads(payload)
    except ValueError as error:
        raise InvalidControlError(RejectionReason.INVALID_MESSAGE) from error
    if not isinstance(data, dict):
        raise InvalidControlError(RejectionReason.INVALID_MESSAGE)

    version = data.get("v")
    if type(version) is not int:  # a bool is an int to isinstance
        raise InvalidControlError(RejectionReason.INVALID_MESSAGE)
    if version != ROOM_PROTOCOL_VERSION:
        raise InvalidControlError(RejectionReason.UNSUPPORTED_VERSION)

    try:
        return _CONTROL.validate_python(data)
    except ValidationError as error:
        raise InvalidControlError(RejectionReason.INVALID_MESSAGE) from error
