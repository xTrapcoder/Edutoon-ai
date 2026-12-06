"""``GET /v1/limits``: the web app's source for how long a video may be (2026-11-12).

The number is the one the service enforces (``services.limits``), read from the settings on every
call, so changing ``MAX_RENDER_DURATION_MS`` changes both what is shown and what is refused - with
no second copy anywhere to edit. The schema, the database and the domain keep holding 1 to 60
minutes; this endpoint never reports more than they hold and never less than the service allows.
"""

from __future__ import annotations

import pytest

from edutoon.core.config import get_settings
from edutoon.domain.generation_settings import MAX_TARGET_DURATION_MS, MIN_TARGET_DURATION_MS

MINUTE = 60_000


@pytest.fixture
def set_render_limit(monkeypatch, request):
    """Change ``MAX_RENDER_DURATION_MS`` for one test, and put the cached settings back after."""

    def apply(value_ms: int) -> None:
        monkeypatch.setenv("MAX_RENDER_DURATION_MS", str(value_ms))
        get_settings.cache_clear()

    request.addfinalizer(get_settings.cache_clear)
    return apply


async def test_it_reports_the_shipped_policy_of_one_to_ten_minutes(role_client, make_person):
    person = await make_person(role="admin")

    response = await role_client.get("/v1/limits", headers=person.headers)

    assert response.status_code == 200
    assert response.json() == {
        "min_target_duration_ms": 1 * MINUTE,
        "max_target_duration_ms": 10 * MINUTE,
    }


@pytest.mark.parametrize("role", ["admin", "employee"])  # a visitor: test_anonymous_access.py
async def test_any_signed_in_role_may_read_it_and_it_exposes_nothing_else(
    role_client, make_person, role
):
    person = await make_person(role=role)

    signed_in = await role_client.get("/v1/limits", headers=person.headers)

    assert signed_in.status_code == 200
    # Exactly the two numbers: no setting, address, key or path can have slipped in.
    assert sorted(signed_in.json()) == ["max_target_duration_ms", "min_target_duration_ms"]


async def test_a_caller_with_no_token_is_refused(role_client):
    assert (await role_client.get("/v1/limits")).status_code == 401


@pytest.mark.parametrize("limit_ms", [5 * MINUTE, 7 * MINUTE + 30_000, 20 * MINUTE])
async def test_a_changed_setting_changes_what_is_reported_and_what_is_enforced(
    role_client, make_person, set_render_limit, limit_ms
):
    """One source: the reported maximum is accepted by create, and one second more is refused."""
    set_render_limit(limit_ms)
    person = await make_person(role="admin")
    body = {"title": "Limits", "source_type": "pdf", "orientation": "horizontal"}

    reported = (await role_client.get("/v1/limits", headers=person.headers)).json()
    at_limit = await role_client.post(
        "/v1/projects",
        headers={**person.headers, "Idempotency-Key": "limits-at-the-limit"},
        json={**body, "target_duration_ms": reported["max_target_duration_ms"]},
    )
    over = await role_client.post(
        "/v1/projects",
        headers={**person.headers, "Idempotency-Key": "limits-one-second-over"},
        json={**body, "target_duration_ms": reported["max_target_duration_ms"] + 1_000},
    )

    assert reported["max_target_duration_ms"] == limit_ms
    assert at_limit.status_code == 201
    assert over.status_code == 400
    assert over.json()["error"]["details"] == {
        "reason": "target_too_long",
        "max_target_duration_ms": limit_ms,
    }


async def test_the_reported_maximum_never_exceeds_what_the_schema_and_database_hold(
    role_client, make_person, set_render_limit
):
    """A render limit above sixty minutes is still capped at what a project can store."""
    set_render_limit(3 * 60 * MINUTE)
    person = await make_person(role="admin")

    reported = (await role_client.get("/v1/limits", headers=person.headers)).json()

    assert reported["max_target_duration_ms"] == MAX_TARGET_DURATION_MS
    assert reported["min_target_duration_ms"] == MIN_TARGET_DURATION_MS


async def test_a_suspended_account_is_refused(role_client, make_person):
    person = await make_person(role="employee", status="suspended")

    response = await role_client.get("/v1/limits", headers=person.headers)

    assert response.status_code == 403


async def test_the_response_schema_holds_the_two_numbers_and_nothing_else():
    """What can ever be sent is fixed by the model, so a setting cannot be added by accident."""
    from edutoon.api.schemas.limits import LimitsResponse

    assert set(LimitsResponse.model_fields) == {"min_target_duration_ms", "max_target_duration_ms"}
    assert LimitsResponse.model_config.get("extra") == "forbid"


@pytest.mark.parametrize("limit_ms", [5 * MINUTE, 10 * MINUTE])
async def test_the_reported_maximum_is_the_one_every_enforcing_service_reads(
    set_render_limit, limit_ms
):
    """Create/update (``services.projects``), script enqueue and the render all read
    ``MAX_RENDER_DURATION_MS``; the endpoint reports the same setting, capped only at what the
    schema holds."""
    from edutoon.services import limits as limits_service

    set_render_limit(limit_ms)

    assert limit_ms == get_settings().MAX_RENDER_DURATION_MS
    assert limits_service.max_target_duration_ms() == limit_ms


async def test_updating_a_project_is_refused_at_the_reported_maximum_too(
    role_client, make_person, set_render_limit
):
    set_render_limit(5 * MINUTE)
    person = await make_person(role="admin")
    created = await role_client.post(
        "/v1/projects",
        headers={**person.headers, "Idempotency-Key": "limits-update-create"},
        json={
            "title": "Limits",
            "source_type": "pdf",
            "orientation": "horizontal",
            "target_duration_ms": 2 * MINUTE,
        },
    )
    assert created.status_code == 201
    project_id = created.json()["id"]
    reported = (await role_client.get("/v1/limits", headers=person.headers)).json()

    over = await role_client.patch(
        f"/v1/projects/{project_id}",
        headers={**person.headers, "Idempotency-Key": "limits-update-over"},
        json={"target_duration_ms": reported["max_target_duration_ms"] + 1_000},
    )
    at_limit = await role_client.patch(
        f"/v1/projects/{project_id}",
        headers={**person.headers, "Idempotency-Key": "limits-update-at"},
        json={"target_duration_ms": reported["max_target_duration_ms"]},
    )

    assert over.status_code == 400
    assert over.json()["error"]["details"]["reason"] == "target_too_long"
    assert at_limit.status_code == 200
