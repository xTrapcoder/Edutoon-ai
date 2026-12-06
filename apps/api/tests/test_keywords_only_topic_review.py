"""The keywords-only review step: every keyword starts as "Needs review" (``proposed``), the owner
decides each one (one at a time or many at once), decisions are stored and can be changed, and
nothing downstream runs - claims or a script - until every topic has a decision, and then only on
the accepted ones.

Written after the 2026-11-04 investigation of the "Data Science" project: its 200 keywords were
stored ``accepted`` the moment they were added, so claims could be extracted at once and no review
ever happened. A project with a document keeps the older rule (its keywords steer the document and
arrive ``accepted``), which is held here too.
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Callable
from typing import Any
from uuid import uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from edutoon.core.config import get_settings
from edutoon.core.errors import ValidationError
from edutoon.db.session import get_session
from edutoon.main import create_app
from edutoon.providers import clerk
from edutoon.providers.cache import get_redis_client
from edutoon.repositories import claim_verifications as claim_verifications_repo
from edutoon.repositories import project_topics as project_topics_repo
from edutoon.repositories import projects as projects_repo
from edutoon.repositories import users as users_repo
from edutoon.services import claim_extraction as claim_service
from edutoon.services import scripts as scripts_service
from tests.test_services_claim_extraction import _claims_llm, _fake_embeddings

pytestmark = pytest.mark.provider_mocked

TEST_ISSUER = "https://test.clerk.accounts.dev"


@pytest.fixture(scope="module")
def rsa_keypair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return pem, private_key.public_key()


@pytest.fixture
def auth_headers(rsa_keypair, monkeypatch) -> Callable[[], dict[str, str]]:
    private_pem, public_key = rsa_keypair
    monkeypatch.setattr(clerk, "get_signing_key", lambda token: public_key)

    def _make() -> dict[str, str]:
        now = int(time.time())
        token = jwt.encode(
            {
                "sub": f"clerk_{uuid4()}",
                "email": f"{uuid4()}@example.com",
                "iat": now,
                "exp": now + 3600,
                "iss": TEST_ISSUER,
            },
            private_pem,
            algorithm="RS256",
        )
        return {"Authorization": f"Bearer {token}"}

    return _make


@pytest.fixture
async def client_factory(db_session) -> AsyncIterator[Callable[[], httpx.AsyncClient]]:
    app = create_app()

    async def _session_override():
        yield db_session

    app.dependency_overrides[get_session] = _session_override
    app.state.redis = get_redis_client(get_settings().REDIS_URL)

    def _make() -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    yield _make
    await app.state.redis.aclose()


def _headers(headers: dict[str, str]) -> dict[str, str]:
    return {**headers, "Idempotency-Key": str(uuid4())}


async def _create_keywords_project(client: httpx.AsyncClient, headers: dict[str, str]) -> str:
    response = await client.post(
        "/v1/projects",
        json={"title": "Data Science", "source_type": "topic"},
        headers=_headers(headers),
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


async def _add_keywords(
    client: httpx.AsyncClient, headers: dict[str, str], project_id: str, keywords: list[str]
) -> list[dict[str, Any]]:
    response = await client.post(
        f"/v1/projects/{project_id}/topics", json={"keywords": keywords}, headers=_headers(headers)
    )
    assert response.status_code == 201, response.text
    return list(response.json()["items"])


async def _topics(
    client: httpx.AsyncClient, headers: dict[str, str], project_id: str
) -> list[dict[str, Any]]:
    response = await client.get(f"/v1/projects/{project_id}/topics", headers=headers)
    assert response.status_code == 200, response.text
    return list(response.json()["items"])


async def _decide(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    project_id: str,
    topic_id: str,
    status: str,
) -> httpx.Response:
    return await client.patch(
        f"/v1/projects/{project_id}/topics/{topic_id}",
        json={"status": status},
        headers=_headers(headers),
    )


def _counts(topics: list[dict[str, Any]]) -> dict[str, int]:
    """What the page shows: Total, Accepted, Needs review, Rejected."""
    return {
        "total": len(topics),
        "accepted": sum(t["status"] == "accepted" for t in topics),
        "needs_review": sum(t["status"] == "proposed" for t in topics),
        "rejected": sum(t["status"] == "rejected" for t in topics),
    }


KEYWORDS = ["Linear regression", "Neural networks", "Pandas", "Gradient descent"]


# =========================================================================================
# the initial state
# =========================================================================================


async def test_keywords_added_to_a_keywords_only_project_start_as_needs_review(
    client_factory, auth_headers
):
    headers = auth_headers()
    async with client_factory() as client:
        project_id = await _create_keywords_project(client, headers)
        created = await _add_keywords(client, headers, project_id, KEYWORDS)

        assert [t["status"] for t in created] == ["proposed"] * 4
        assert all(t["origin"] == "user" for t in created)
        assert _counts(await _topics(client, headers, project_id)) == {
            "total": 4,
            "accepted": 0,
            "needs_review": 4,
            "rejected": 0,
        }


async def test_keywords_added_to_a_document_project_are_still_accepted(
    client_factory, auth_headers
):
    """Keywords on a PDF project steer the document and keep the earlier rule."""
    headers = auth_headers()
    async with client_factory() as client:
        response = await client.post(
            "/v1/projects",
            json={"title": "Report", "source_type": "pdf"},
            headers=_headers(headers),
        )
        project_id = response.json()["id"]
        created = await _add_keywords(client, headers, project_id, ["Cells"])
        assert [t["status"] for t in created] == ["accepted"]


# =========================================================================================
# one decision at a time
# =========================================================================================


async def test_accept_needs_review_and_reject_each_save_and_survive_a_reload(
    client_factory, auth_headers
):
    headers = auth_headers()
    async with client_factory() as client:
        project_id = await _create_keywords_project(client, headers)
        a, b, c, _d = await _add_keywords(client, headers, project_id, KEYWORDS)

        for topic, decision in ((a, "accepted"), (b, "rejected"), (c, "accepted")):
            response = await _decide(client, headers, project_id, topic["id"], decision)
            assert response.status_code == 200, response.text
            assert response.json()["status"] == decision  # the saved response, not an echo

        # A reload is a fresh GET: the stored state, not the page's memory.
        stored = {t["id"]: t["status"] for t in await _topics(client, headers, project_id)}
        assert stored[a["id"]] == "accepted"
        assert stored[b["id"]] == "rejected"
        assert stored[c["id"]] == "accepted"

        # Needs review is a real decision of its own: an accepted topic can go back to it.
        back = await _decide(client, headers, project_id, c["id"], "proposed")
        assert back.status_code == 200 and back.json()["status"] == "proposed"
        stored = {t["id"]: t["status"] for t in await _topics(client, headers, project_id)}
        assert stored[c["id"]] == "proposed"


async def test_a_decision_can_be_changed_later_in_any_direction(client_factory, auth_headers):
    headers = auth_headers()
    async with client_factory() as client:
        project_id = await _create_keywords_project(client, headers)
        [topic] = await _add_keywords(client, headers, project_id, ["Pandas"])

        for decision in ("accepted", "rejected", "proposed", "accepted", "rejected", "accepted"):
            response = await _decide(client, headers, project_id, topic["id"], decision)
            assert response.status_code == 200, response.text
            [stored] = await _topics(client, headers, project_id)
            assert stored["status"] == decision


async def test_counts_follow_the_decisions(client_factory, auth_headers):
    headers = auth_headers()
    async with client_factory() as client:
        project_id = await _create_keywords_project(client, headers)
        a, b, c, d = await _add_keywords(client, headers, project_id, KEYWORDS)
        await _decide(client, headers, project_id, a["id"], "accepted")
        await _decide(client, headers, project_id, b["id"], "accepted")
        await _decide(client, headers, project_id, c["id"], "rejected")

        assert _counts(await _topics(client, headers, project_id)) == {
            "total": 4,
            "accepted": 2,
            "needs_review": 1,
            "rejected": 1,
        }
        assert d["id"]  # untouched: still Needs review


async def test_a_decision_is_scoped_to_its_own_project(client_factory, auth_headers):
    headers = auth_headers()
    async with client_factory() as client:
        mine = await _create_keywords_project(client, headers)
        other = await _create_keywords_project(client, headers)
        [mine_topic] = await _add_keywords(client, headers, mine, ["Pandas"])
        [other_topic] = await _add_keywords(client, headers, other, ["Pandas"])

        # A topic id under the wrong project is a 404, and the other project's topic is untouched.
        wrong = await _decide(client, headers, other, mine_topic["id"], "accepted")
        assert wrong.status_code == 404
        assert (await _topics(client, headers, other))[0]["status"] == "proposed"
        assert (await _topics(client, headers, mine))[0]["status"] == "proposed"
        assert other_topic["id"] != mine_topic["id"]


async def test_another_owner_gets_a_404_not_a_403(client_factory, auth_headers):
    owner_headers = auth_headers()
    stranger_headers = auth_headers()
    async with client_factory() as client:
        project_id = await _create_keywords_project(client, owner_headers)
        [topic] = await _add_keywords(client, owner_headers, project_id, ["Pandas"])
        single = await _decide(client, stranger_headers, project_id, topic["id"], "accepted")
        bulk = await client.post(
            f"/v1/projects/{project_id}/topics/decisions",
            json={"status": "accepted", "topic_ids": [topic["id"]]},
            headers=_headers(stranger_headers),
        )
        assert single.status_code == 404
        assert bulk.status_code == 404
        assert (await _topics(client, owner_headers, project_id))[0]["status"] == "proposed"


# =========================================================================================
# many at once
# =========================================================================================


async def test_a_bulk_decision_saves_every_topic_and_returns_what_is_stored(
    client_factory, auth_headers
):
    headers = auth_headers()
    async with client_factory() as client:
        project_id = await _create_keywords_project(client, headers)
        keywords = [f"Keyword {n}" for n in range(200)]
        created = await _add_keywords(client, headers, project_id, keywords)
        assert _counts(created)["needs_review"] == 200

        response = await client.post(
            f"/v1/projects/{project_id}/topics/decisions",
            json={"status": "accepted", "topic_ids": [t["id"] for t in created]},
            headers=_headers(headers),
        )
        assert response.status_code == 200, response.text
        assert [t["status"] for t in response.json()["items"]] == ["accepted"] * 200

        assert _counts(await _topics(client, headers, project_id))["accepted"] == 200


async def test_a_bulk_decision_touches_only_the_topics_it_names(client_factory, auth_headers):
    headers = auth_headers()
    async with client_factory() as client:
        project_id = await _create_keywords_project(client, headers)
        a, b, c, d = await _add_keywords(client, headers, project_id, KEYWORDS)
        await _decide(client, headers, project_id, d["id"], "rejected")

        response = await client.post(
            f"/v1/projects/{project_id}/topics/decisions",
            json={"status": "accepted", "topic_ids": [a["id"], b["id"]]},
            headers=_headers(headers),
        )
        assert response.status_code == 200
        stored = {t["id"]: t["status"] for t in await _topics(client, headers, project_id)}
        assert stored == {
            a["id"]: "accepted",
            b["id"]: "accepted",
            c["id"]: "proposed",
            d["id"]: "rejected",
        }


async def test_a_bulk_decision_naming_a_foreign_topic_changes_nothing(client_factory, auth_headers):
    headers = auth_headers()
    async with client_factory() as client:
        mine = await _create_keywords_project(client, headers)
        other = await _create_keywords_project(client, headers)
        [mine_topic] = await _add_keywords(client, headers, mine, ["Pandas"])
        [other_topic] = await _add_keywords(client, headers, other, ["Pandas"])

        for ids in (
            [mine_topic["id"], other_topic["id"]],
            [mine_topic["id"], str(uuid4())],
        ):
            response = await client.post(
                f"/v1/projects/{mine}/topics/decisions",
                json={"status": "accepted", "topic_ids": ids},
                headers=_headers(headers),
            )
            assert response.status_code == 404, response.text
        assert (await _topics(client, headers, mine))[0]["status"] == "proposed"
        assert (await _topics(client, headers, other))[0]["status"] == "proposed"


@pytest.mark.parametrize(
    "body",
    [
        {"status": "accepted", "topic_ids": []},
        {"status": "maybe", "topic_ids": [str(uuid4())]},
        {"topic_ids": [str(uuid4())]},
        {"status": "accepted", "topic_ids": ["not-a-uuid"]},
        {"status": "accepted", "topic_ids": [str(uuid4())], "extra": 1},
    ],
)
async def test_a_malformed_bulk_decision_is_a_422(client_factory, auth_headers, body):
    headers = auth_headers()
    async with client_factory() as client:
        project_id = await _create_keywords_project(client, headers)
        response = await client.post(
            f"/v1/projects/{project_id}/topics/decisions", json=body, headers=_headers(headers)
        )
        assert response.status_code == 422


async def test_a_bulk_decision_requires_an_idempotency_key(client_factory, auth_headers):
    headers = auth_headers()
    async with client_factory() as client:
        project_id = await _create_keywords_project(client, headers)
        [topic] = await _add_keywords(client, headers, project_id, ["Pandas"])
        response = await client.post(
            f"/v1/projects/{project_id}/topics/decisions",
            json={"status": "accepted", "topic_ids": [topic["id"]]},
            headers=headers,
        )
        assert response.status_code == 422


# =========================================================================================
# the gate: nothing runs until every topic has a decision
# =========================================================================================


async def _topic_project(db_session):
    owner = await users_repo.create(db_session, email=f"{uuid4()}@example.com")
    project = await projects_repo.create(
        db_session, owner_id=owner.id, title="Data Science", source_type="topic"
    )
    return owner, project


async def _topic(db_session, project, title: str, status: str):
    return await project_topics_repo.create(
        db_session,
        project_id=project.id,
        title=title,
        status=status,
        origin="user",
        position=await project_topics_repo.next_position(
            db_session, project_id=project.id, parent_id=None
        ),
    )


async def test_claims_cannot_start_while_a_keyword_still_needs_review(db_session):
    owner, project = await _topic_project(db_session)
    await _topic(db_session, project, "Pandas", "accepted")
    await _topic(db_session, project, "Gradient descent", "proposed")

    with pytest.raises(ValidationError, match="1 topic still needs your review"):
        await claim_service.enqueue_claim_extraction(
            db_session, project_id=project.id, owner_id=owner.id, idempotency_key="k1"
        )


async def test_claims_cannot_start_with_every_keyword_rejected(db_session):
    owner, project = await _topic_project(db_session)
    await _topic(db_session, project, "Pandas", "rejected")

    with pytest.raises(ValidationError, match="no accepted topics"):
        await claim_service.enqueue_claim_extraction(
            db_session, project_id=project.id, owner_id=owner.id, idempotency_key="k1"
        )


async def test_claims_start_once_every_keyword_has_a_decision(db_session):
    owner, project = await _topic_project(db_session)
    await _topic(db_session, project, "Pandas", "accepted")
    await _topic(db_session, project, "Gradient descent", "rejected")

    enqueued = await claim_service.enqueue_claim_extraction(
        db_session, project_id=project.id, owner_id=owner.id, idempotency_key="k1"
    )
    assert enqueued.job.status == "queued"


async def test_a_script_cannot_be_started_while_a_keyword_still_needs_review(db_session):
    owner, project = await _topic_project(db_session)
    await _topic(db_session, project, "Pandas", "accepted")
    await _topic(db_session, project, "Gradient descent", "proposed")

    with pytest.raises(ValidationError, match="still needs your review"):
        await scripts_service.enqueue_script_generation(
            db_session, project_id=project.id, owner_id=owner.id, idempotency_key="s1"
        )


async def test_a_document_project_may_leave_topics_undecided(db_session):
    """The gate is the keywords-only rule; a document's own topics keep the earlier behaviour."""
    owner = await users_repo.create(db_session, email=f"{uuid4()}@example.com")
    project = await projects_repo.create(
        db_session, owner_id=owner.id, title="Report", source_type="pdf"
    )
    await _topic(db_session, project, "Pandas", "accepted")
    await _topic(db_session, project, "Gradient descent", "proposed")

    enqueued = await claim_service.enqueue_claim_extraction(
        db_session, project_id=project.id, owner_id=owner.id, idempotency_key="k1"
    )
    assert enqueued.job.status == "queued"


async def test_claims_are_written_for_accepted_topics_only_and_never_twice(db_session, monkeypatch):
    owner, project = await _topic_project(db_session)
    accepted = await _topic(db_session, project, "Pandas", "accepted")
    rejected = await _topic(db_session, project, "Gradient descent", "rejected")

    enqueued = await claim_service.enqueue_claim_extraction(
        db_session, project_id=project.id, owner_id=owner.id, idempotency_key="k1"
    )
    llm, create = _claims_llm(
        monkeypatch, [["Pandas is a Python library for working with tables of data."]]
    )
    finished = await claim_service.run_extract_claims_job(
        db_session, _fake_embeddings(monkeypatch), llm, job_id=enqueued.job.id
    )

    assert finished.status == "succeeded"
    assert finished.result["topics_processed"] == 1
    assert create.await_count >= 1
    assert await claim_verifications_repo.list_claim_texts_by_topic(db_session, accepted.id)
    assert await claim_verifications_repo.list_claim_texts_by_topic(db_session, rejected.id) == []

    # Running it again must not write the same claims a second time.
    again = await claim_service.enqueue_claim_extraction(
        db_session, project_id=project.id, owner_id=owner.id, idempotency_key="k2"
    )
    llm2, create2 = _claims_llm(monkeypatch, [])
    second = await claim_service.run_extract_claims_job(
        db_session, _fake_embeddings(monkeypatch), llm2, job_id=again.job.id
    )
    assert second.result["topics_processed"] == 0
    assert second.result["topics_skipped_already_extracted"] == 1
    assert create2.await_count == 0
    assert (
        len(await claim_verifications_repo.list_claim_texts_by_topic(db_session, accepted.id)) == 1
    )


async def test_a_topic_rejected_after_queuing_is_left_out_of_the_run(db_session, monkeypatch):
    """The accepted set is read when the job runs, so a late rejection is respected."""
    owner, project = await _topic_project(db_session)
    keep = await _topic(db_session, project, "Pandas", "accepted")
    late = await _topic(db_session, project, "Gradient descent", "accepted")
    enqueued = await claim_service.enqueue_claim_extraction(
        db_session, project_id=project.id, owner_id=owner.id, idempotency_key="k1"
    )
    await project_topics_repo.update_for_project(
        db_session, topic_id=late.id, project_id=project.id, status="rejected"
    )

    llm, _create = _claims_llm(monkeypatch, [["Pandas is a Python library for tables."]])
    finished = await claim_service.run_extract_claims_job(
        db_session, _fake_embeddings(monkeypatch), llm, job_id=enqueued.job.id
    )

    assert finished.result["topics_processed"] == 1
    assert await claim_verifications_repo.list_claim_texts_by_topic(db_session, keep.id)
    assert await claim_verifications_repo.list_claim_texts_by_topic(db_session, late.id) == []


# =========================================================================================
# end to end through the API
# =========================================================================================


async def test_keywords_only_review_end_to_end(client_factory, auth_headers):
    """Keywords in -> all Needs review -> claims refused -> decisions -> claims queued."""
    headers = auth_headers()
    async with client_factory() as client:
        project_id = await _create_keywords_project(client, headers)
        a, b, c, d = await _add_keywords(client, headers, project_id, KEYWORDS)

        # 1. Nothing is accepted for the owner, and claims are refused.
        assert _counts(await _topics(client, headers, project_id))["needs_review"] == 4
        blocked = await client.post(
            f"/v1/projects/{project_id}/claim-verifications/extraction", headers=_headers(headers)
        )
        assert blocked.status_code == 400
        assert "4 topics still need your review" in blocked.json()["error"]["message"]

        # 2. A partial review still blocks: one topic is undecided.
        await _decide(client, headers, project_id, a["id"], "accepted")
        await _decide(client, headers, project_id, b["id"], "accepted")
        await _decide(client, headers, project_id, c["id"], "rejected")
        blocked = await client.post(
            f"/v1/projects/{project_id}/claim-verifications/extraction", headers=_headers(headers)
        )
        assert blocked.status_code == 400
        assert "1 topic still needs your review" in blocked.json()["error"]["message"]

        # 3. Once the last one is decided, the owner can go on.
        await _decide(client, headers, project_id, d["id"], "rejected")
        queued = await client.post(
            f"/v1/projects/{project_id}/claim-verifications/extraction", headers=_headers(headers)
        )
        assert queued.status_code == 202, queued.text
        assert queued.json()["kind"] == "extract_claims"

        # 4. The decisions are what was stored.
        assert _counts(await _topics(client, headers, project_id)) == {
            "total": 4,
            "accepted": 2,
            "needs_review": 0,
            "rejected": 2,
        }


def test_the_review_message_is_singular_and_plural():
    from edutoon.domain.topic_tree import review_required_message

    assert "1 topic still needs your review" in review_required_message(1)
    assert "200 topics still need your review" in review_required_message(200)
