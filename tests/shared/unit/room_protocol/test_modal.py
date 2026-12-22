"""A question the agent asks one person on screen."""

import json

import pytest
from pydantic import ValidationError

from agilina_shared.room_protocol import ROOM_PROTOCOL_VERSION, Modal, ModalKind


@pytest.mark.parametrize("kind", list(ModalKind))
def test_it_travels_with_its_id_and_kind(kind: ModalKind) -> None:
    modal = Modal(modal_id="m-1", kind=kind)

    assert json.loads(modal.to_json()) == {
        "v": ROOM_PROTOCOL_VERSION,
        "type": "modal",
        "modal_id": "m-1",
        "kind": kind.value,
    }


def test_it_needs_an_id_to_be_answered() -> None:
    with pytest.raises(ValidationError):
        Modal(modal_id="", kind=ModalKind.STILL_TALKING)
