"""The mode HTTP API: change it and read its history (HU-11), with in-memory doubles behind the
use cases and the access ports. Ana is admin of Atlas (support mode), Carla one of its members."""

from dataclasses import replace
from datetime import timedelta

from agilina_shared.enums import OperationMode
from tests.api.builders import NOW
from tests.api.doubles import FakeActiveSprints
from tests.api.unit.teams.presentation.http.support import (
    TOKEN_ANA,
    TOKEN_BRUNO,
    TOKEN_CARLA,
)

INSTANT = NOW.isoformat().replace("+00:00", "Z")


async def _change(api, mode, token=TOKEN_ANA, team=None):
    return await api.request("PUT", f"/{team or api.atlas}/mode", token, json={"mode": mode})


async def test_an_admin_changes_the_mode_and_gets_the_new_mode_with_their_label(api):
    response = await _change(api, "autonomous")

    assert response.status_code == 200
    assert response.json() == {
        "team_id": str(api.atlas),
        "mode": "autonomous",
        "label": "admin",
        "changed_at": INSTANT,
        "changed_by": {"id": str(api.ana), "full_name": "Ana Gil"},
    }
    assert api.members_uow.teams.teams[api.atlas].mode is OperationMode.AUTONOMOUS
    assert api.members_uow.committed is True


async def test_going_back_to_support_gives_the_scrum_master_label_again(api):
    await _change(api, "autonomous")

    response = await _change(api, "support")

    assert response.json()["mode"] == "support" and response.json()["label"] == "scrum_master"


async def test_asking_for_the_current_mode_answers_200_without_a_change(api):
    response = await _change(api, "support")

    assert response.status_code == 200
    assert response.json()["changed_at"] is None and response.json()["changed_by"] is None
    assert (await api.request("GET", f"/{api.atlas}/mode-changes", TOKEN_ANA)).json() == []


async def test_with_a_sprint_in_progress_the_change_is_refused_with_409(api):
    api.members_uow.active_sprints = FakeActiveSprints({api.atlas})

    response = await _change(api, "autonomous")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "sprint_in_progress"
    assert api.members_uow.teams.teams[api.atlas].mode is OperationMode.SUPPORT


async def test_a_member_cannot_change_the_mode(api):
    response = await _change(api, "autonomous", TOKEN_CARLA)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "not_a_team_admin"
    assert api.members_uow.teams.teams[api.atlas].mode is OperationMode.SUPPORT


async def test_someone_outside_the_team_gets_403_not_a_team_member(api):
    response = await _change(api, "autonomous", TOKEN_BRUNO)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "not_a_team_member"


async def test_without_a_token_the_answer_is_401(api):
    response = await api.request("PUT", f"/{api.atlas}/mode", json={"mode": "autonomous"})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


async def test_an_unknown_mode_a_label_or_an_extra_field_is_422(api):
    for body in ({"mode": "scrum_master"}, {"mode": "nope"}, {}, {"mode": "support", "x": 1}):
        response = await api.request("PUT", f"/{api.atlas}/mode", TOKEN_ANA, json=body)

        assert response.status_code == 422, body
        assert response.json()["error"]["code"] == "validation_error"


async def test_a_team_id_that_is_not_a_uuid_is_422(api):
    response = await api.request("PUT", "/not-a-uuid/mode", TOKEN_ANA, json={"mode": "support"})

    assert response.status_code == 422


async def test_a_team_deleted_after_the_authorization_is_404_team_not_found(api, monkeypatch):
    async def gone(team_id):
        return None

    monkeypatch.setattr(api.members_uow.teams, "get", gone)

    response = await _change(api, "autonomous")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "team_not_found"


async def test_the_history_lists_each_change_most_recent_first_with_who_made_it(api):
    await _change(api, "autonomous")
    api.clock.advance(days=21)
    await _change(api, "support")

    response = await api.request("GET", f"/{api.atlas}/mode-changes", TOKEN_ANA)

    later = (NOW + timedelta(days=21)).isoformat().replace("+00:00", "Z")
    changer = {"id": str(api.ana), "full_name": "Ana Gil"}
    assert response.status_code == 200
    assert response.json() == [
        {
            "previous_mode": "autonomous",
            "mode": "support",
            "changed_at": later,
            "changed_by": changer,
        },
        {
            "previous_mode": "support",
            "mode": "autonomous",
            "changed_at": INSTANT,
            "changed_by": changer,
        },
    ]


async def test_an_author_without_an_account_shows_no_name(api):
    await _change(api, "autonomous")
    log = api.members_uow.mode_changes
    log.records[0] = replace(log.records[0], changed_by=api.bruno)

    [change] = (await api.request("GET", f"/{api.atlas}/mode-changes", TOKEN_ANA)).json()

    assert change["changed_by"] == {"id": str(api.bruno), "full_name": None}


async def test_a_member_cannot_read_the_history(api):
    response = await api.request("GET", f"/{api.atlas}/mode-changes", TOKEN_CARLA)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "not_a_team_admin"


async def test_the_history_needs_a_session_and_a_valid_team_id(api):
    assert (await api.request("GET", f"/{api.atlas}/mode-changes")).status_code == 401
    assert (await api.request("GET", "/x/mode-changes", TOKEN_ANA)).status_code == 422
