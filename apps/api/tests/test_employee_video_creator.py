"""An employee makes videos without being an administrator.

Real application, real routes, real policies and token verification (a test signing key stands in
for the identity provider), the rolled-back test transaction. Two sentences are being held to:
"an employee can create and manage their own projects" and "that gives them nothing else" - no
administration, nobody else's projects, no way to raise their own role.
"""

from __future__ import annotations

import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import text

from tests.role_fixtures import idem

pytestmark = pytest.mark.real_auth

SOURCE_TEXT = """Solar panels turn sunlight into electricity. Each panel is made of cells
containing silicon. When light reaches a cell it frees electrons, and the cell's electric field
pushes them in one direction, which is an electric current. An inverter changes that direct current
into the alternating current used in buildings. Panels produce less on cloudy days and nothing at
night, so a building stays connected to the grid or stores energy in batteries."""


async def _create_project(client, person, title="My lesson", source_type="text") -> str:
    response = await client.post(
        "/v1/projects",
        json={"title": title, "source_type": source_type},
        headers={**person.headers, **idem()},
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


async def _paste_text(client, person, project_id: str) -> str:
    response = await client.post(
        f"/v1/projects/{project_id}/sources/text",
        json={"title": "Notes", "text": SOURCE_TEXT},
        headers={**person.headers, **idem()},
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


async def _role_of(db_session, person) -> str:
    return (
        await db_session.execute(
            text("SELECT role FROM users WHERE id = :i"), {"i": person.user.id}
        )
    ).scalar_one()


async def test_an_employee_creates_a_project_adds_material_and_starts_generation(
    role_client, make_person
):
    employee = await make_person(role="employee")

    project_id = await _create_project(role_client, employee)
    source_id = await _paste_text(role_client, employee, project_id)
    listing = await role_client.get("/v1/projects", headers=employee.headers)
    sources = await role_client.get(f"/v1/projects/{project_id}/sources", headers=employee.headers)
    topics = await role_client.post(
        f"/v1/projects/{project_id}/topics/extraction",
        json={},
        headers={**employee.headers, **idem()},
    )
    jobs = await role_client.get(f"/v1/projects/{project_id}/jobs", headers=employee.headers)

    assert [item["id"] for item in listing.json()["items"]] == [project_id]
    assert [item["id"] for item in sources.json()["items"]] == [source_id]
    # Accepted, or refused only because the passages are not indexed yet - never for the role.
    assert topics.status_code in (202, 409), topics.text
    assert jobs.status_code == 200 and jobs.json()["items"]


async def test_an_employee_cannot_use_any_administration_route(role_client, make_person):
    admin = await make_person(role="admin")
    employee = await make_person(role="employee")
    invitation = await role_client.post(
        "/v1/admin/invitations",
        json={"email": "someone.new@example.com"},
        headers={**admin.headers, **idem()},
    )
    assert invitation.status_code == 201

    attempts = [
        ("GET", "/v1/admin/users", None),
        ("GET", "/v1/admin/invitations", None),
        ("POST", "/v1/admin/invitations", {"email": "friend@example.com", "role": "admin"}),
        ("POST", f"/v1/admin/invitations/{invitation.json()['id']}/revoke", None),
        ("PATCH", f"/v1/admin/users/{admin.user.id}", {"status": "suspended"}),
        ("GET", "/v1/admin/training/courses", None),
        ("POST", "/v1/admin/training/courses", {"title": "Mine"}),
    ]
    for method, url, body in attempts:
        response = await role_client.request(
            method, url, json=body, headers={**employee.headers, **idem()}
        )
        assert response.status_code == 403, f"{method} {url}: {response.status_code}"

    still = await role_client.get("/v1/admin/invitations", headers=admin.headers)
    statuses = {item["email"]: item["status"] for item in still.json()["items"]}
    assert statuses["someone.new@example.com"] == "pending"


async def test_an_employee_cannot_make_themselves_an_administrator(
    role_client, make_person, db_session
):
    employee = await make_person(role="employee")

    patch = await role_client.patch(
        f"/v1/admin/users/{employee.user.id}",
        json={"role": "admin"},
        headers={**employee.headers, **idem()},
    )
    smuggled = await role_client.post(
        "/v1/projects",
        json={"title": "Sneaky", "source_type": "text", "role": "admin"},
        headers={**employee.headers, **idem()},
    )
    owner = await role_client.post(
        "/v1/projects",
        json={"title": "Sneaky", "source_type": "text", "owner_id": str(employee.user.id)},
        headers={**employee.headers, **idem()},
    )

    assert patch.status_code == 403
    assert smuggled.status_code == owner.status_code == 422  # unknown fields are refused (rule 10)
    assert await _role_of(db_session, employee) == "employee"


@pytest.mark.parametrize("intruder_role", ["employee", "admin"])
async def test_nobody_else_can_reach_an_employees_project_by_changing_ids(
    role_client, make_person, intruder_role
):
    author = await make_person(role="employee")
    intruder = await make_person(role=intruder_role)
    theirs = await _create_project(role_client, author, title="Salary review")
    their_source = await _paste_text(role_client, author, theirs)
    mine = await _create_project(role_client, intruder, title="Unrelated")

    reads = [
        f"/v1/projects/{theirs}",
        f"/v1/projects/{theirs}/sources",
        f"/v1/projects/{theirs}/sources/{their_source}/chunks",
        f"/v1/projects/{theirs}/jobs",
        f"/v1/projects/{theirs}/jobs/usage",
        f"/v1/projects/{theirs}/topics",
        f"/v1/projects/{theirs}/claim-verifications",
        f"/v1/projects/{theirs}/scripts",
        # Their file through my own project: the source must belong to the project in the path.
        f"/v1/projects/{mine}/sources/{their_source}/chunks",
    ]
    for url in reads:
        response = await role_client.get(url, headers=intruder.headers)
        assert response.status_code == 404, f"GET {url}: {response.status_code} {response.text}"
        assert "Salary review" not in response.text and "inverter" not in response.text

    upload = await role_client.post(
        f"/v1/projects/{theirs}/sources/text",
        json={"text": SOURCE_TEXT},
        headers={**intruder.headers, **idem()},
    )
    delete = await role_client.delete(
        f"/v1/projects/{theirs}", headers={**intruder.headers, **idem()}
    )
    listing = await role_client.get("/v1/projects", headers=intruder.headers)
    after = await role_client.get(f"/v1/projects/{theirs}", headers=author.headers)

    assert upload.status_code == delete.status_code == 404
    assert [item["id"] for item in listing.json()["items"]] == [mine]
    assert after.status_code == 200 and after.json()["title"] == "Salary review"


async def test_a_suspended_employee_can_do_nothing(role_client, make_person):
    admin = await make_person(role="admin")
    employee = await make_person(role="employee")
    project_id = await _create_project(role_client, employee)

    suspend = await role_client.patch(
        f"/v1/admin/users/{employee.user.id}",
        json={"status": "suspended"},
        headers={**admin.headers, **idem()},
    )
    after = await role_client.get(f"/v1/projects/{project_id}", headers=employee.headers)

    assert suspend.status_code == 200
    assert after.status_code == 403 and after.json()["error"]["code"] == "account_inactive"


async def test_losing_the_administrator_role_keeps_the_projects_and_removes_the_powers(
    role_client, make_person
):
    boss = await make_person(role="admin")
    other = await make_person(role="admin")
    project_id = await _create_project(role_client, other)

    demoted = await role_client.patch(
        f"/v1/admin/users/{other.user.id}",
        json={"role": "employee"},
        headers={**boss.headers, **idem()},
    )
    project = await role_client.get(f"/v1/projects/{project_id}", headers=other.headers)
    admin_page = await role_client.get("/v1/admin/users", headers=other.headers)

    assert demoted.status_code == 200
    assert project.status_code == 200 and admin_page.status_code == 403


# --- who is asking at all ---------------------------------------------------------------------


def _token(private_pem: bytes, **changes) -> dict[str, str]:
    now = int(time.time())
    claims = {"sub": "clerk_x", "email": "x@example.com", "iat": now, "exp": now + 3600, **changes}
    return {"Authorization": f"Bearer {jwt.encode(claims, private_pem, algorithm='RS256')}"}


async def test_missing_expired_forged_and_foreign_sessions_are_all_401(
    role_client, role_keypair, mint_token
):
    private_pem, _ = role_keypair
    stranger = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    past = int(time.time()) - 7200
    good = jwt.decode(mint_token(), options={"verify_signature": False})
    cases = {
        "no session": {},
        "not a token": {"Authorization": "Bearer nonsense"},
        "expired": _token(private_pem, iss=good["iss"], iat=past, exp=past + 60),
        "signed by someone else": _token(stranger, iss=good["iss"]),
        "another issuer": _token(private_pem, iss="https://elsewhere.example.com"),
    }
    for name, headers in cases.items():
        for method, url in (
            ("GET", "/v1/projects"),
            ("POST", "/v1/projects"),
            ("GET", "/v1/admin/users"),
        ):
            body = {"title": "t", "source_type": "text"}
            response = await role_client.request(
                method, url, json=body, headers={**headers, **idem()}
            )
            assert response.status_code == 401, f"{name}: {method} {url} {response.status_code}"
