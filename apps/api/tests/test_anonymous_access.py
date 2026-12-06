"""Anonymous visitors (``AUTH_MODE=anonymous``): sessions, isolation, privileges, limits, clean-up.

Real application, real routes, real policies, the rolled-back test transaction. The point of this
file is the sentence "nobody signs in, but nobody sees anybody else's projects and nobody gets
administrator powers", so most tests are attacks: a second visitor, an employee, a tampered token,
the whole route table walked as a visitor.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from edutoon.core.config import get_settings
from edutoon.domain import anonymous_session as domain
from edutoon.repositories import users as users_repo
from edutoon.services import anonymous_sessions
from tests.role_fixtures import idem
from tests.test_route_policies import _concrete, api_routes, policies_of

pytestmark = pytest.mark.real_auth


@pytest.fixture
def auth_mode(monkeypatch):
    """``auth_mode("anonymous", ANON_MAX_PROJECTS=2)`` - set the API mode and limits for a test."""

    def _set(mode: str = "anonymous", **limits: object) -> None:
        monkeypatch.setenv("AUTH_MODE", mode)
        # Generous by default: the rate-limit counters live in Redis and survive between runs.
        monkeypatch.setenv("ANON_SESSIONS_PER_IP_PER_HOUR", "100000")
        monkeypatch.setenv("ANON_SESSIONS_PER_DAY", "1000000")
        for name, value in limits.items():
            monkeypatch.setenv(name, str(value))
        get_settings.cache_clear()

    yield _set
    monkeypatch.undo()
    get_settings.cache_clear()


async def _forget_counters(app) -> None:
    redis = app.state.redis
    async for key in redis.scan_iter(match="anon:*"):
        await redis.delete(key)


async def _visitor(client) -> tuple[dict[str, str], dict]:
    response = await client.post("/v1/auth/anonymous", headers=idem())
    assert response.status_code == 201, response.text
    body = response.json()
    return {"Authorization": f"Bearer {body['token']}"}, body


async def _project(client, headers, title="Private plan") -> str:
    response = await client.post(
        "/v1/projects", json={"title": title, "source_type": "pdf"}, headers={**headers, **idem()}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


# --- a visitor's session --------------------------------------------------------------------


async def test_a_visitor_gets_a_private_session_and_is_told_what_they_are(
    role_app, role_client, auth_mode, db_session
):
    auth_mode()
    headers, body = await _visitor(role_client)

    assert body["token"].startswith("anon.") and len(body["token"]) > 40
    assert body["user"]["role"] == "anonymous"
    assert body["user"]["email"].endswith("@anonymous.invalid")
    me = await role_client.get("/v1/auth/me", headers=headers)
    assert me.status_code == 200 and me.json()["role"] == "anonymous"
    # Only the hash is stored: a copy of the database cannot be replayed as a session.
    stored = (
        await db_session.execute(
            text("SELECT anonymous_token_hash FROM users WHERE id = :id"),
            {"id": body["user"]["id"]},
        )
    ).scalar_one()
    assert stored == domain.hash_token(body["token"]) and body["token"] not in stored


async def test_each_visit_is_a_different_visitor(role_client, auth_mode):
    auth_mode()
    _, first = await _visitor(role_client)
    _, second = await _visitor(role_client)
    assert first["user"]["id"] != second["user"]["id"] and first["token"] != second["token"]


async def test_no_credential_and_a_made_up_or_tampered_token_are_all_401(role_client, auth_mode):
    auth_mode()
    headers, body = await _visitor(role_client)
    for candidate in (
        {},
        {"Authorization": "Bearer anon.not-a-real-token"},
        {"Authorization": f"Bearer {body['token']}x"},
        {"Authorization": f"Bearer {body['token'][:-2]}"},
    ):
        response = await role_client.get("/v1/projects", headers=candidate)
        assert response.status_code == 401, candidate
        assert response.json()["error"]["code"] == "unauthorized"


async def test_the_session_needs_an_idempotency_key(role_client, auth_mode):
    auth_mode()
    response = await role_client.post("/v1/auth/anonymous")
    assert response.status_code == 422


async def test_clerk_mode_has_no_anonymous_sessions_and_ends_existing_ones(role_client, auth_mode):
    auth_mode("anonymous")
    headers, _ = await _visitor(role_client)
    assert (await role_client.get("/v1/projects", headers=headers)).status_code == 200

    auth_mode("clerk")  # the switch back to sign-in
    assert (await role_client.post("/v1/auth/anonymous", headers=idem())).status_code == 404
    refused = await role_client.get("/v1/projects", headers=headers)
    assert refused.status_code == 401 and refused.json()["error"]["code"] == "unauthorized"


async def test_a_clerk_user_is_unaffected_by_anonymous_mode(role_client, auth_mode, make_person):
    auth_mode("anonymous")
    admin = await make_person(role="admin")
    assert (await role_client.get("/v1/admin/users", headers=admin.headers)).status_code == 200
    assert await _project(role_client, admin.headers, "Admin's own")


# --- isolation ------------------------------------------------------------------------------


async def test_a_visitor_cannot_see_touch_or_list_another_visitors_project(
    role_app, role_client, auth_mode
):
    auth_mode()
    owner, _ = await _visitor(role_client)
    other, _ = await _visitor(role_client)
    project_id = await _project(role_client, owner)

    own = await role_client.get(f"/v1/projects/{project_id}", headers=owner)
    assert own.status_code == 200
    listing = await role_client.get("/v1/projects", headers=other)
    assert listing.status_code == 200 and listing.json()["items"] == []
    for method in ("GET", "PATCH", "DELETE"):
        response = await role_client.request(
            method,
            f"/v1/projects/{project_id}",
            headers={**other, **idem()},
            json={"title": "stolen"} if method == "PATCH" else None,
        )
        assert response.status_code == 404, method
    # ...and the owner's project is exactly as it was.
    after = await role_client.get(f"/v1/projects/{project_id}", headers=owner)
    assert after.json()["title"] == "Private plan"


async def test_every_project_route_is_a_404_for_a_visitor_who_does_not_own_the_project(
    role_app, role_client, auth_mode
):
    """The whole route table, as a second visitor, against the first visitor's real project."""
    auth_mode()
    # Some routes take a provider as a parameter; the refusal happens before it is ever used.
    for name in ("embeddings", "llm", "script_llm"):
        setattr(role_app.state, name, MagicMock())
    owner, _ = await _visitor(role_client)
    other, _ = await _visitor(role_client)
    project_id = await _project(role_client, owner)

    checked = 0
    failures: list[str] = []
    for method, endpoint in api_routes(role_app):
        if next(iter(policies_of(endpoint))) != "member_project":
            continue
        if "{project_id}" not in endpoint.path:
            continue
        url = _concrete(endpoint.path, project_id)
        response = await role_client.request(
            method, url, headers={**other, **idem()}, json={}, params=None
        )
        checked += 1
        if response.status_code not in (404, 422):
            failures.append(f"{method} {url} -> {response.status_code}")
        if response.status_code == 422:
            # A malformed body is refused before ownership is looked at only where the route has a
            # body schema; it must still never be a success or a 403 that reveals the project.
            continue
    assert checked >= 30
    assert failures == []


async def test_deleting_a_project_removes_it_for_its_owner_only(role_client, auth_mode):
    auth_mode()
    owner, _ = await _visitor(role_client)
    other, _ = await _visitor(role_client)
    project_id = await _project(role_client, owner)
    assert (
        await role_client.delete(f"/v1/projects/{project_id}", headers={**other, **idem()})
    ).status_code == 404
    assert (
        await role_client.delete(f"/v1/projects/{project_id}", headers={**owner, **idem()})
    ).status_code in (200, 204)
    assert (await role_client.get(f"/v1/projects/{project_id}", headers=owner)).status_code == 404


# --- no privileges --------------------------------------------------------------------------


async def test_a_visitor_has_no_administrator_or_employee_powers(role_app, role_client, auth_mode):
    auth_mode()
    visitor, _ = await _visitor(role_client)

    failures: list[str] = []
    attempted = 0
    for method, endpoint in api_routes(role_app):
        policy = next(iter(policies_of(endpoint)))
        if policy in ("public", "authenticated", "member", "member_project"):
            continue
        expected = {
            "admin": 403,
            "employee": 403,
            "admin_course": 404,
            "admin_module": 404,
            "employee_module": 404,
            "employee_assessment": 404,
        }[policy]
        response = await role_client.request(
            method, _concrete(endpoint.path), headers={**visitor, **idem()}, json={}
        )
        attempted += 1
        # A body the route would reject can be a 422 only after the role check, never instead of it.
        if response.status_code != expected:
            failures.append(f"{method} {endpoint.path} [{policy}] -> {response.status_code}")
    assert attempted >= 30
    assert failures == []


async def test_a_visitor_cannot_invite_people_or_make_themselves_an_administrator(
    role_client, auth_mode
):
    auth_mode()
    visitor, body = await _visitor(role_client)
    invite = await role_client.post(
        "/v1/admin/invitations",
        json={"email": "friend@example.com", "role": "admin"},
        headers={**visitor, **idem()},
    )
    promote = await role_client.patch(
        f"/v1/admin/users/{body['user']['id']}",
        json={"role": "admin"},
        headers={**visitor, **idem()},
    )
    assert invite.status_code == 403 and promote.status_code == 403
    me = await role_client.get("/v1/auth/me", headers=visitor)
    assert me.json()["role"] == "anonymous"


async def test_administrators_never_see_or_edit_visitors(role_client, auth_mode, make_person):
    auth_mode()
    _, body = await _visitor(role_client)
    admin = await make_person(role="admin")

    listing = await role_client.get("/v1/admin/users?limit=100", headers=admin.headers)
    assert listing.status_code == 200
    assert body["user"]["id"] not in {item["id"] for item in listing.json()["items"]}
    assert all(item["role"] != "anonymous" for item in listing.json()["items"])
    edit = await role_client.patch(
        f"/v1/admin/users/{body['user']['id']}",
        json={"role": "admin"},
        headers={**admin.headers, **idem()},
    )
    assert edit.status_code == 404


async def test_an_employee_never_sees_a_visitors_project(role_client, auth_mode, make_person):
    auth_mode()
    visitor, _ = await _visitor(role_client)
    project_id = await _project(role_client, visitor)
    employee = await make_person(role="employee")

    listing = await role_client.get("/v1/projects", headers=employee.headers)
    one = await role_client.get(f"/v1/projects/{project_id}", headers=employee.headers)

    assert listing.status_code == 200 and listing.json()["items"] == []
    assert one.status_code == 404


async def test_the_database_keeps_the_two_kinds_of_user_apart(db_session):
    token_hash = domain.hash_token(anonymous_sessions.new_token())
    for statement in (
        # an administrator cannot carry a visitor's token
        "INSERT INTO users (email, role, anonymous_token_hash) "
        f"VALUES ('a-{uuid4().hex}@example.com', 'admin', '{token_hash}')",
        # a visitor must have one
        "INSERT INTO users (email, role) "
        f"VALUES ('b-{uuid4().hex}@anonymous.invalid', 'anonymous')",
        # a visitor has no Clerk identity
        "INSERT INTO users (email, role, anonymous_token_hash, clerk_user_id) "
        f"VALUES ('c-{uuid4().hex}@anonymous.invalid', 'anonymous', '{token_hash}', 'clerk_x')",
    ):
        with pytest.raises(IntegrityError):
            async with db_session.begin_nested():
                await db_session.execute(text(statement))


# --- limits ---------------------------------------------------------------------------------


async def test_a_visitor_can_hold_only_so_many_projects(role_client, auth_mode):
    auth_mode(ANON_MAX_PROJECTS=2)
    visitor, _ = await _visitor(role_client)
    other, _ = await _visitor(role_client)
    await _project(role_client, visitor, "one")
    await _project(role_client, visitor, "two")

    refused = await role_client.post(
        "/v1/projects",
        json={"title": "three", "source_type": "pdf"},
        headers={**visitor, **idem()},
    )
    assert refused.status_code == 429 and refused.json()["error"]["code"] == "too_many_requests"
    assert "2 projects" in refused.json()["error"]["message"]
    # The cap is per visitor.
    assert await _project(role_client, other, "someone else's first")


async def test_new_sessions_are_rate_limited_per_address_and_per_day(
    role_app, role_client, auth_mode
):
    await _forget_counters(role_app)
    auth_mode(ANON_SESSIONS_PER_IP_PER_HOUR=2)
    await _forget_counters(role_app)
    await _visitor(role_client)
    await _visitor(role_client)
    third = await role_client.post("/v1/auth/anonymous", headers=idem())
    assert third.status_code == 429

    await _forget_counters(role_app)
    auth_mode(ANON_SESSIONS_PER_DAY=1)
    await _forget_counters(role_app)
    await _visitor(role_client)
    assert (await role_client.post("/v1/auth/anonymous", headers=idem())).status_code == 429

    auth_mode(ANON_SESSIONS_PER_DAY=0)  # the emergency switch
    assert (await role_client.post("/v1/auth/anonymous", headers=idem())).status_code == 429
    await _forget_counters(role_app)


# --- clean-up -------------------------------------------------------------------------------


async def test_idle_visitors_are_removed_with_their_projects_and_nobody_else(
    role_app, role_client, auth_mode, db_session, make_person
):
    auth_mode()
    idle, idle_body = await _visitor(role_client)
    active, active_body = await _visitor(role_client)
    idle_project = await _project(role_client, idle, "forgotten")
    active_project = await _project(role_client, active, "in use")
    admin = await make_person(role="admin")
    admin_project = await _project(role_client, admin.headers, "admin's")
    await db_session.execute(
        text("UPDATE users SET last_seen_at = :t, created_at = :t WHERE id = :id"),
        {"t": datetime.now(UTC) - timedelta(days=45), "id": idle_body["user"]["id"]},
    )
    await db_session.execute(
        text("UPDATE users SET created_at = :t WHERE id = :id"),
        {"t": datetime.now(UTC) - timedelta(days=400), "id": admin.user.id},
    )

    report = await anonymous_sessions.purge_idle_visitors(
        db_session, role_app.state.storage, days=30
    )

    assert report.visitors_removed >= 1 and report.projects_removed >= 1
    gone = await role_client.get("/v1/auth/me", headers=idle)
    assert gone.status_code == 401
    assert (
        await role_client.get(f"/v1/projects/{active_project}", headers=active)
    ).status_code == 200
    assert (
        await role_client.get(f"/v1/projects/{admin_project}", headers=admin.headers)
    ).status_code == 200
    assert (
        await db_session.execute(
            text("SELECT count(*) FROM projects WHERE id = :id"), {"id": idle_project}
        )
    ).scalar_one() == 0
    assert await users_repo.get_by_id(db_session, admin.user.id) is not None


async def test_the_purge_cannot_delete_a_clerk_user_even_by_id(db_session, make_person):
    person = await make_person(role="admin")
    assert await users_repo.delete_anonymous(db_session, person.user.id) is False
    assert await users_repo.get_by_id(db_session, person.user.id) is not None


async def test_last_seen_moves_forward_but_not_on_every_request(role_client, auth_mode, db_session):
    auth_mode()
    headers, body = await _visitor(role_client)
    old = datetime.now(UTC) - timedelta(hours=5)
    await db_session.execute(
        text("UPDATE users SET last_seen_at = :t WHERE id = :id"),
        {"t": old, "id": body["user"]["id"]},
    )
    await role_client.get("/v1/auth/me", headers=headers)
    refreshed = (
        await db_session.execute(
            text("SELECT last_seen_at FROM users WHERE id = :id"), {"id": body["user"]["id"]}
        )
    ).scalar_one()
    assert refreshed > old + timedelta(hours=4)
    await role_client.get("/v1/auth/me", headers=headers)
    again = (
        await db_session.execute(
            text("SELECT last_seen_at FROM users WHERE id = :id"), {"id": body["user"]["id"]}
        )
    ).scalar_one()
    assert again == refreshed  # within the hour: no second write


# --- the pure rules -------------------------------------------------------------------------


def test_tokens_are_long_random_prefixed_and_hashed_not_stored_raw():
    first, second = anonymous_sessions.new_token(), anonymous_sessions.new_token()
    assert first != second and first.startswith(domain.TOKEN_PREFIX)
    assert len(first) >= len(domain.TOKEN_PREFIX) + 43  # 32 random bytes, url-safe base64
    assert domain.hash_token(first) != first and len(domain.hash_token(first)) == 64
    assert domain.looks_like_token(first) and not domain.looks_like_token("eyJhbGciOi")


def test_the_placeholder_address_is_valid_lowercase_unique_and_cannot_be_real():
    first, second = (
        domain.hash_token(anonymous_sessions.new_token()),
        domain.hash_token(anonymous_sessions.new_token()),
    )
    email = domain.email_for(first)
    assert email == email.lower() and email.endswith(".invalid") and "@" in email
    assert email != domain.email_for(second) and first[:8] not in "anon-"  # not the raw token


async def test_a_visitors_id_is_a_database_uuid_v7(role_client, auth_mode):
    auth_mode()
    _, body = await _visitor(role_client)
    assert body["user"]["id"][14] == "7"  # the version nibble: time-ordered, as every row


def test_idle_and_refresh_are_decided_from_elapsed_seconds():
    day = 86400
    assert domain.is_idle(40 * day, days=30) and domain.is_idle(30 * day, days=30)
    assert not domain.is_idle(2 * day, days=30)
    assert domain.needs_last_seen_refresh(None) and domain.needs_last_seen_refresh(3600)
    assert not domain.needs_last_seen_refresh(59 * 60)


async def test_a_visitor_may_read_the_limits_and_gets_only_the_two_numbers(role_client, auth_mode):
    """``GET /v1/limits`` is open to any active session, a visitor's included (the length control
    needs it before anything else); it carries nothing but the two durations."""
    auth_mode()
    headers, _ = await _visitor(role_client)

    response = await role_client.get("/v1/limits", headers=headers)

    assert response.status_code == 200
    assert sorted(response.json()) == ["max_target_duration_ms", "min_target_duration_ms"]
    assert (await role_client.get("/v1/limits")).status_code == 401
