# ruff: noqa: F811 - the shared `auth_mode` fixture is imported, then used as a parameter
"""The local workspace: a browser on this machine works as one existing account's projects.

Added 2026-11-04 so that projects made before sign-in was switched off are reachable at the one
normal address. The tests are mostly attacks on its boundaries: it is off unless configured, it
never applies off the loopback address, behind a proxy or outside development, a wrong setting
changes nothing, and it never hands out administration.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest

from edutoon.core.config import Settings, get_settings
from edutoon.domain import anonymous_session as domain
from tests.test_anonymous_access import _project, _visitor, auth_mode  # noqa: F401

pytestmark = pytest.mark.real_auth


@pytest.fixture
async def role_client(role_app) -> AsyncIterator[httpx.AsyncClient]:
    """As the shared ``role_client``, but addressing the API the way a local browser does: the
    workspace only applies to a loopback ``Host``."""
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=role_app), base_url="http://localhost:8000"
    ) as client:
        yield client


# --- the rule itself (pure) ------------------------------------------------------------------

GOOD = {
    "environment": "development",
    "owner_email": "owner@example.com",
    "client_host": "127.0.0.1",
    "host_header": "localhost:8000",
    "header_names": ["authorization", "host"],
}


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({}, True),
        ({"client_host": "::1"}, True),
        ({"owner_email": ""}, False),
        ({"owner_email": "   "}, False),
        ({"environment": "production"}, False),
        ({"environment": "staging"}, False),
        ({"client_host": "192.168.1.20"}, False),
        ({"client_host": "10.0.0.5"}, False),
        ({"client_host": None}, False),
        ({"client_host": "testclient"}, False),
        ({"host_header": "127.0.0.1:8000"}, True),
        ({"host_header": "[::1]:8000"}, True),
        ({"host_header": "LocalHost"}, True),
        ({"host_header": None}, False),
        ({"host_header": ""}, False),
        ({"host_header": "attacker.example:8000"}, False),
        ({"host_header": "localhost.attacker.example"}, False),
        ({"host_header": "192.168.1.20:8000"}, False),
        ({"header_names": ["authorization", "X-Forwarded-For"]}, False),
        ({"header_names": ["x-real-ip"]}, False),
        ({"header_names": ["Forwarded"]}, False),
        ({"header_names": ["x-forwarded-host"]}, False),
    ],
)
def test_the_rule_needs_every_condition(change, expected):
    assert domain.local_workspace_applies(**{**GOOD, **change}) is expected


# --- through the real application -------------------------------------------------------------


@pytest.fixture
def workspace(auth_mode, monkeypatch):
    def _on(email: str, **settings: str) -> None:
        auth_mode("anonymous")
        monkeypatch.setenv("ENVIRONMENT", settings.pop("ENVIRONMENT", "development"))
        # So that the "never outside development" cases can run anonymous mode at all.
        monkeypatch.setenv("ANON_ALLOW_OUTSIDE_DEVELOPMENT", "true")
        monkeypatch.setenv("LOCAL_WORKSPACE_OWNER_EMAIL", email)
        for name, value in settings.items():
            monkeypatch.setenv(name, value)
        get_settings.cache_clear()

    return _on


async def test_a_local_visitor_works_as_the_owners_projects_without_administration(
    role_app, role_client, workspace, make_person
):
    owner = await make_person(role="admin")
    mine = await _project(role_client, owner.headers, "Made while signed in")
    workspace(owner.email)

    headers, _ = await _visitor(role_client)
    me = (await role_client.get("/v1/auth/me", headers=headers)).json()
    assert me["id"] == str(owner.user.id)
    assert me["role"] == "anonymous"  # never the owner's administrator role

    listing = (await role_client.get("/v1/projects", headers=headers)).json()
    assert [p["id"] for p in listing["items"]] == [mine]
    assert (await role_client.get(f"/v1/projects/{mine}", headers=headers)).status_code == 200
    # No administration and no training for a visitor, whoever they are working as.
    assert (await role_client.get("/v1/admin/users", headers=headers)).status_code == 403
    assert (await role_client.get("/v1/training/courses", headers=headers)).status_code == 403


async def test_a_new_project_belongs_to_the_owner_and_the_visitor_cap_does_not_apply(
    role_app, role_client, workspace, make_person
):
    owner = await make_person(role="admin")
    for n in range(3):
        await _project(role_client, owner.headers, f"Existing {n}")
    workspace(owner.email, ANON_MAX_PROJECTS="2")  # fewer than the owner already holds

    headers, _ = await _visitor(role_client)
    created = await _project(role_client, headers, "Made in the workspace")
    # Visible when the owner looks through their own (Clerk) credentials too: it is theirs.
    ids = {
        p["id"]
        for p in (await role_client.get("/v1/projects", headers=owner.headers)).json()["items"]
    }
    assert created in ids and len(ids) == 4


async def test_without_the_setting_a_visitor_is_a_new_empty_visitor(
    role_app, role_client, auth_mode, make_person
):
    auth_mode("anonymous")
    owner = await make_person(role="admin")
    await _project(role_client, owner.headers, "Private")

    headers, body = await _visitor(role_client)
    listing = (await role_client.get("/v1/projects", headers=headers)).json()
    assert listing["items"] == [] and body["user"]["id"] != str(owner.user.id)


@pytest.mark.parametrize("environment", ["production", "staging"])
async def test_outside_development_it_never_applies(
    role_app, role_client, workspace, make_person, environment
):
    owner = await make_person(role="admin")
    await _project(role_client, owner.headers, "Private")
    workspace(owner.email, ENVIRONMENT=environment)

    headers, _ = await _visitor(role_client)
    assert (await role_client.get("/v1/projects", headers=headers)).json()["items"] == []


async def test_a_proxied_request_is_never_the_owner(role_app, role_client, workspace, make_person):
    owner = await make_person(role="admin")
    await _project(role_client, owner.headers, "Private")
    workspace(owner.email)

    headers, _ = await _visitor(role_client)
    proxied = {**headers, "X-Forwarded-For": "203.0.113.9"}
    assert (await role_client.get("/v1/projects", headers=proxied)).json()["items"] == []


async def test_a_rebound_host_name_is_never_the_owner(
    role_app, role_client, workspace, make_person
):
    owner = await make_person(role="admin")
    await _project(role_client, owner.headers, "Private")
    workspace(owner.email)

    headers, _ = await _visitor(role_client)
    rebound = {**headers, "Host": "attacker.example:8000"}
    assert (await role_client.get("/v1/projects", headers=rebound)).json()["items"] == []


@pytest.mark.parametrize("environment", ["production", "staging"])
def test_no_sign_in_is_refused_outside_development(monkeypatch, environment):
    monkeypatch.setenv("ENVIRONMENT", environment)
    monkeypatch.setenv("AUTH_MODE", "anonymous")
    monkeypatch.delenv("ANON_ALLOW_OUTSIDE_DEVELOPMENT", raising=False)
    with pytest.raises(ValueError, match="AUTH_MODE=anonymous"):
        Settings(_env_file=None)

    monkeypatch.setenv("AUTH_MODE", "clerk")
    assert Settings(_env_file=None).AUTH_MODE == "clerk"

    monkeypatch.setenv("AUTH_MODE", "anonymous")
    monkeypatch.setenv("ANON_ALLOW_OUTSIDE_DEVELOPMENT", "true")  # the deliberate exception
    assert Settings(_env_file=None).AUTH_MODE == "anonymous"


async def test_a_wrong_setting_changes_nothing(role_app, role_client, workspace, make_person):
    owner = await make_person(role="admin")
    await _project(role_client, owner.headers, "Private")
    workspace("nobody@example.com")

    headers, body = await _visitor(role_client)
    me = (await role_client.get("/v1/auth/me", headers=headers)).json()
    assert me["id"] == body["user"]["id"] != str(owner.user.id)
    assert (await role_client.get("/v1/projects", headers=headers)).json()["items"] == []


async def test_a_suspended_or_visitor_account_cannot_be_the_workspace(
    role_app, role_client, workspace, make_person
):
    suspended = await make_person(role="admin", status="suspended")
    workspace(suspended.email)
    headers, body = await _visitor(role_client)
    assert (await role_client.get("/v1/auth/me", headers=headers)).json()["id"] == body["user"][
        "id"
    ]

    # Pointing the setting at another visitor's placeholder address does not adopt them either.
    other_headers, other = await _visitor(role_client)
    workspace(other["user"]["email"])
    headers, body = await _visitor(role_client)
    assert (await role_client.get("/v1/auth/me", headers=headers)).json()["id"] == body["user"][
        "id"
    ]


async def test_another_account_is_not_exposed_by_the_workspace(
    role_app, role_client, workspace, make_person
):
    owner = await make_person(role="admin")
    stranger = await make_person(role="admin")
    theirs = await _project(role_client, stranger.headers, "Someone else's")
    workspace(owner.email)

    headers, _ = await _visitor(role_client)
    assert (await role_client.get(f"/v1/projects/{theirs}", headers=headers)).status_code == 404
    assert (await role_client.get("/v1/projects", headers=headers)).json()["items"] == []


async def test_clerk_mode_still_ends_every_anonymous_session(
    role_app,
    role_client,
    workspace,
    auth_mode,
    make_person,
):
    owner = await make_person(role="admin")
    workspace(owner.email)
    headers, _ = await _visitor(role_client)
    assert (await role_client.get("/v1/projects", headers=headers)).status_code == 200

    auth_mode("clerk")  # sign-in re-enabled: the setting cannot keep a session alive
    assert (await role_client.get("/v1/projects", headers=headers)).status_code == 401
    assert (await role_client.get("/v1/projects", headers=owner.headers)).status_code == 200
