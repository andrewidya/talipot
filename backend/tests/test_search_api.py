from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from talipot.api.deps import get_current_auth, get_db
from talipot.api.v1 import search as search_api
from talipot.core.rbac import Principal
from talipot.main import app
from talipot.services.retrieval import RetrievalDependencyError, RetrievalResult


class FakeLimiter:
    def __init__(self, retry_after: int | None = None) -> None:
        self.retry_after = retry_after
        self.keys: list[list[str]] = []

    def consume(self, keys: list[str]) -> int | None:
        self.keys.append(keys)
        return self.retry_after


def _result() -> RetrievalResult:
    document_id = uuid4()
    return RetrievalResult(
        chunk_id=uuid4(),
        document_id=document_id,
        collection_id=uuid4(),
        document_title="Runbook",
        chunk_index=2,
        page_start=3,
        page_end=4,
        content="Authorized content",
        allowed_roles=["public"],
        citation=f"document:{document_id}#chunk:2",
        final_score=0.8,
        vector_score=0.7,
        keyword_score=0.6,
        rrf_score=0.03,
        rerank_score=None,
    )


@pytest.fixture
def authenticated_client(db_session, monkeypatch) -> TestClient:
    principal = Principal(
        user_id=uuid4(),
        tenant_id=uuid4(),
        role="viewer",
        acl_roles=("public",),
    )
    app.dependency_overrides[get_current_auth] = lambda: SimpleNamespace(
        principal=principal
    )
    app.dependency_overrides[get_db] = lambda: db_session
    monkeypatch.setattr(search_api, "_search_rate_limiter", FakeLimiter())
    with TestClient(app, headers={"Origin": "http://localhost:5173"}) as client:
        yield client
    app.dependency_overrides.clear()


def test_search_returns_authorized_result_and_no_store_header(
    authenticated_client, monkeypatch
) -> None:
    monkeypatch.setattr(search_api, "search", lambda *_args, **_: ([_result()], False))

    response = authenticated_client.post(
        "/v1/search",
        json={"query": "runbook", "top_k": 8, "rerank": False},
    )

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    body = response.json()
    assert body["rerank_applied"] is False
    assert body["results"][0]["content"] == "Authorized content"
    assert body["results"][0]["citation"].startswith("document:")
    assert "embedding" not in body["results"][0]


def test_search_validation_error_has_no_store_and_skips_retrieval(
    authenticated_client, monkeypatch
) -> None:
    called = False

    def fail_if_called(*_args, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("retrieval should not run")

    monkeypatch.setattr(search_api, "search", fail_if_called)

    response = authenticated_client.post("/v1/search", json={"query": "x" * 2001})

    assert response.status_code == 422
    assert response.headers["Cache-Control"] == "no-store"
    assert called is False


def test_search_rate_limit_runs_before_retrieval(
    authenticated_client, monkeypatch
) -> None:
    limiter = FakeLimiter(retry_after=42)
    monkeypatch.setattr(search_api, "_search_rate_limiter", limiter)
    monkeypatch.setattr(
        search_api,
        "search",
        lambda *_args, **_kwargs: pytest.fail(
            "retrieval must not run after rate limiting"
        ),
    )

    response = authenticated_client.post("/v1/search", json={"query": "runbook"})

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "42"
    assert response.headers["Cache-Control"] == "no-store"
    assert limiter.keys[0][0].startswith("search:")


def test_search_dependency_failure_is_generic_and_non_sensitive(
    authenticated_client, monkeypatch
) -> None:
    monkeypatch.setattr(
        search_api,
        "search",
        lambda *_args, **_: (_ for _ in ()).throw(
            RetrievalDependencyError("private model path")
        ),
    )

    response = authenticated_client.post("/v1/search", json={"query": "runbook"})

    assert response.status_code == 503
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json()["error"]["code"] == "service_unavailable"
    assert "private" not in response.text


def test_search_without_session_is_unauthenticated(db_session) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app) as client:
            response = client.post("/v1/search", json={"query": "runbook"})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 401
    assert response.headers["Cache-Control"] == "no-store"


def test_search_telemetry_is_bounded_and_redacts_query(monkeypatch) -> None:
    from talipot import main

    events = []
    db = SimpleNamespace(
        rollback=lambda: None,
        commit=lambda: None,
    )
    request = SimpleNamespace(
        method="POST",
        url=SimpleNamespace(path="/v1/search"),
        state=SimpleNamespace(
            authenticated=SimpleNamespace(
                principal=Principal(
                    user_id=uuid4(),
                    tenant_id=uuid4(),
                    role="viewer",
                    acl_roles=("public",),
                ),
                actor_type="user",
                actor_id="user-1",
            ),
            db=db,
            request_id="req-search",
            result_count=2,
            rerank_applied=True,
        ),
        client=SimpleNamespace(host="127.0.0.1"),
        headers={"user-agent": "test", "authorization": "secret"},
    )
    response = SimpleNamespace(status_code=200)
    monkeypatch.setattr(
        main,
        "record_event",
        lambda *_args, **kwargs: events.append(kwargs),
    )

    main._record_search_telemetry(request, response, 0)

    metadata = events[0]["metadata"]
    assert events[0]["action"] == "search.completed"
    assert metadata["result_count"] == 2
    assert metadata["rerank_applied"] is True
    assert "query" not in metadata
    assert "authorization" not in metadata


def test_search_telemetry_write_failure_is_best_effort(monkeypatch) -> None:
    from talipot import main

    db = SimpleNamespace(
        rollback=lambda: None,
        commit=lambda: None,
    )
    request = SimpleNamespace(
        method="POST",
        url=SimpleNamespace(path="/v1/search"),
        state=SimpleNamespace(
            authenticated=SimpleNamespace(
                principal=Principal(
                    user_id=uuid4(),
                    tenant_id=uuid4(),
                    role="viewer",
                    acl_roles=("public",),
                ),
                actor_type="user",
                actor_id="user-1",
            ),
            db=db,
            request_id="req-search-failure",
        ),
        client=None,
        headers={},
    )
    monkeypatch.setattr(
        main,
        "record_event",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("db secret")),
    )

    main._record_search_telemetry(request, SimpleNamespace(status_code=503), 0)
