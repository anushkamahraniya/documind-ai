"""End-to-end API tests with fake models (no GPU, no downloads)."""

import json

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services.model_manager import ModelManager
from tests.fakes import FakeEmbedder, FakeLLM, FakeReranker

POLICY = (
    "Paid Leave. Full-time employees accrue 1.5 days of paid annual leave per month, up to 18 days per year. "
    "Remote Work. Employees may work remotely up to three days per week after approval by the team lead."
)
FINANCE = "Q3 revenue reached 4.8 million EUR, an increase of 18 percent, driven by the Enterprise Search product."


def make_client(tmp_path, llm=True, demo_dir=None):
    settings = Settings(
        _env_file=None,
        raw_dir=tmp_path / "raw",
        processed_dir=tmp_path / "processed",
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        qdrant_path=":memory:",
        warmup_models=False,
        secret_key="test-secret-key-with-enough-length-for-hs256",
        max_upload_mb=1,
        llm_enabled=llm,
        min_rerank_score=0.3,
        demo_data_dir=demo_dir or tmp_path / "demo",
    )
    models = ModelManager(settings, embedder=FakeEmbedder(), reranker=FakeReranker(), llm=FakeLLM() if llm else None)
    return TestClient(create_app(settings, models, synchronous_ingestion=True))


@pytest.fixture
def client(tmp_path):
    with make_client(tmp_path) as c:
        yield c


def register(client, email="alice@example.com", password="correct-horse-1"):
    r = client.post("/api/auth/register", json={"email": email, "name": email.split("@")[0], "password": password})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def upload(client, headers, name, content: bytes, collection_id=None, mime="text/plain"):
    data = {"collection_id": str(collection_id)} if collection_id else {}
    return client.post("/api/documents", headers=headers, files={"file": (name, content, mime)}, data=data)


# --- authentication ---------------------------------------------------------------


def test_register_login_and_me(client):
    headers = register(client)
    assert client.get("/api/auth/me", headers=headers).json()["email"] == "alice@example.com"

    r = client.post("/api/auth/login", json={"email": "ALICE@example.com", "password": "correct-horse-1"})
    assert r.status_code == 200 and r.json()["access_token"]


def test_auth_failures(client):
    register(client)
    assert client.post("/api/auth/register", json={"email": "alice@example.com", "name": "x",
                                                   "password": "another-pass"}).status_code == 409
    assert client.post("/api/auth/login", json={"email": "alice@example.com", "password": "wrong-pass"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "whatever"}).status_code == 401
    assert client.post("/api/auth/register", json={"email": "b@example.com", "name": "b", "password": "short"}).status_code == 422
    assert client.get("/api/documents").status_code == 401
    assert client.get("/api/documents", headers={"Authorization": "Bearer not.a.token"}).status_code == 401


def test_passwords_are_hashed(client, tmp_path):
    register(client, password="correct-horse-1")
    from app.database.models import User

    with client.app.state.ctx.session_factory() as db:
        user = db.query(User).one()
        assert user.password_hash.startswith("$argon2id$")
        assert "correct-horse-1" not in user.password_hash


# --- documents ---------------------------------------------------------------------


def test_upload_processes_and_indexes(client):
    h = register(client)
    r = upload(client, h, "policy.txt", POLICY.encode())
    assert r.status_code == 201 and r.json()["outcome"] == "created"
    doc = client.get(f"/api/documents/{r.json()['document']['id']}", headers=h).json()
    assert doc["status"] == "indexed" and doc["num_chunks"] >= 1

    chunks = client.get(f"/api/documents/{doc['id']}/chunks", headers=h).json()
    assert "18 days" in " ".join(c["text"] for c in chunks)

    f = client.get(f"/api/documents/{doc['id']}/file", headers=h)
    assert f.status_code == 200 and f.headers["content-type"].startswith("text/plain")
    assert f.headers["x-content-type-options"] == "nosniff"

    stats = client.get("/api/dashboard", headers=h).json()["stats"]
    assert stats["documents"] == 1 and stats["indexed"] == 1 and stats["chunks"] == doc["num_chunks"]


def test_upload_validation_and_duplicates(client):
    h = register(client)
    assert upload(client, h, "tool.exe", b"MZ...").status_code == 415
    assert upload(client, h, "fake.pdf", b"not a pdf", mime="application/pdf").status_code == 400
    assert upload(client, h, "big.txt", b"x" * (1024 * 1024 + 10)).status_code == 413

    first = upload(client, h, "notes.txt", b"Some notes about the project.")
    again = upload(client, h, "copy.txt", b"Some notes about the project.")
    assert again.status_code == 200 and again.json()["outcome"] == "duplicate"
    assert again.json()["document"]["id"] == first.json()["document"]["id"]

    updated = upload(client, h, "notes.txt", b"Changed notes about the project.")
    assert updated.json()["outcome"] == "updated" and updated.json()["document"]["version"] == 2


def test_delete_removes_vectors_and_file(client):
    h = register(client)
    doc = upload(client, h, "policy.txt", POLICY.encode()).json()["document"]
    ctx = client.app.state.ctx
    user_id = client.get("/api/auth/me", headers=h).json()["id"]
    assert ctx.vector_store.count(user_id) > 0

    assert client.delete(f"/api/documents/{doc['id']}", headers=h).status_code == 204
    assert ctx.vector_store.count(user_id) == 0
    assert client.get(f"/api/documents/{doc['id']}", headers=h).status_code == 404
    assert not any(ctx.ingestion.user_dir(user_id).glob("*"))


# --- isolation ------------------------------------------------------------------------


def test_users_cannot_access_each_others_data(client):
    alice = register(client, "alice@example.com")
    bob = register(client, "bob@example.com")
    doc = upload(client, alice, "policy.txt", POLICY.encode()).json()["document"]
    col = client.post("/api/collections", headers=alice, json={"name": "HR"}).json()

    for path in (f"/api/documents/{doc['id']}", f"/api/documents/{doc['id']}/chunks",
                 f"/api/documents/{doc['id']}/file", f"/api/collections/{col['id']}"):
        assert client.get(path, headers=bob).status_code == 404, path
    assert client.delete(f"/api/documents/{doc['id']}", headers=bob).status_code == 404
    assert client.get("/api/documents", headers=bob).json() == []

    # Bob explicitly asks for Alice's document and collection: nothing is retrieved.
    scope = {"document_ids": [doc["id"]], "collection_ids": [col["id"]]}
    r = client.post("/api/search", headers=bob, json={"query": "paid leave days", **scope}).json()
    assert r["results"] == [] and r["diagnostics"]["authorized_documents"] == 0
    answer = client.post("/api/chat", headers=bob, json={"content": "How many days of paid leave?", **scope}).json()
    # Bob gets a general answer, never one built from Alice's document.
    assert answer["assistant_message"]["mode"] == "general"
    assert answer["assistant_message"]["citations"] == []
    assert "18 days" not in answer["assistant_message"]["content"]

    bob_col = client.post("/api/collections", headers=bob, json={"name": "Mine"}).json()
    r = client.post(f"/api/collections/{bob_col['id']}/documents", headers=bob, json={"document_ids": [doc["id"]]})
    assert r.status_code == 404

    # Alice still sees her data.
    assert client.post("/api/search", headers=alice, json={"query": "paid leave"}).json()["results"]


# --- retrieval and chat ------------------------------------------------------------------


def test_search_modes_return_scores(client):
    h = register(client)
    upload(client, h, "policy.txt", POLICY.encode())
    upload(client, h, "finance.txt", FINANCE.encode())
    for mode in ("hybrid", "dense", "bm25"):
        r = client.post("/api/search", headers=h, json={"query": "Q3 revenue increase", "mode": mode}).json()
        assert r["results"][0]["filename"] == "finance.txt", mode
    top = client.post("/api/search", headers=h, json={"query": "Q3 revenue increase"}).json()["results"][0]
    assert top["rerank_score"] is not None and top["rrf_score"] is not None


def test_chat_answers_with_citations_and_persists(client):
    h = register(client)
    upload(client, h, "policy.txt", POLICY.encode())
    upload(client, h, "finance.txt", FINANCE.encode())

    r = client.post("/api/chat", headers=h, json={"content": "How much paid annual leave do employees accrue?"})
    assert r.status_code == 200
    body = r.json()
    msg = body["assistant_message"]
    assert msg["mode"] == "generated"
    assert "[S" in msg["content"]
    cited = [c for c in msg["citations"] if c["cited"]]
    assert cited and cited[0]["filename"] == "policy.txt"
    assert msg["meta"]["retrieval"]["reranked"] is True

    conv_id = body["conversation"]["id"]
    detail = client.get(f"/api/conversations/{conv_id}", headers=h).json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]

    follow = client.post("/api/chat", headers=h, json={"content": "And remote work days per week?", "conversation_id": conv_id})
    assert follow.json()["conversation"]["id"] == conv_id
    assert len(client.get(f"/api/conversations/{conv_id}", headers=h).json()["messages"]) == 4


def test_question_outside_documents_gets_labelled_general_answer(client):
    h = register(client)
    upload(client, h, "policy.txt", POLICY.encode())
    msg = client.post("/api/chat", headers=h, json={"content": "What is the company stock price?"}).json()["assistant_message"]
    assert msg["mode"] == "general"
    assert msg["citations"] == []
    assert "general knowledge" in msg["content"]


def test_question_without_any_documents_gets_general_answer(client):
    h = register(client)
    msg = client.post("/api/chat", headers=h, json={"content": "Explain what a balance sheet is"}).json()["assistant_message"]
    assert msg["mode"] == "general"


def test_unanswerable_question_without_language_model_is_insufficient(tmp_path):
    with make_client(tmp_path, llm=False) as c:
        h = register(c)
        upload(c, h, "policy.txt", POLICY.encode())
        msg = c.post("/api/chat", headers=h, json={"content": "What is the company stock price?"}).json()["assistant_message"]
        assert msg["mode"] == "insufficient"
        assert "enough evidence" in msg["content"]


def test_chat_scope_limits_to_selected_collection(client):
    h = register(client)
    hr = client.post("/api/collections", headers=h, json={"name": "HR"}).json()
    upload(client, h, "policy.txt", POLICY.encode(), collection_id=hr["id"])
    upload(client, h, "finance.txt", FINANCE.encode())
    msg = client.post("/api/chat", headers=h, json={"content": "Q3 revenue increase", "collection_ids": [hr["id"]]}).json()
    assert all(c["filename"] == "policy.txt" for c in msg["assistant_message"]["citations"])


def test_without_llm_answers_are_labelled_extractive(tmp_path):
    with make_client(tmp_path, llm=False) as client:
        h = register(client)
        upload(client, h, "policy.txt", POLICY.encode())
        msg = client.post("/api/chat", headers=h, json={"content": "How much paid annual leave?"}).json()["assistant_message"]
        assert msg["mode"] == "extractive"
        assert any("NOT a generated answer" in w for w in msg["meta"]["warnings"])
        doc_id = client.get("/api/documents", headers=h).json()[0]["id"]
        r = client.post("/api/analysis/summarize", headers=h, json={"document_id": doc_id})
        assert r.status_code == 503 and "language model" in r.json()["detail"]
        status = client.get("/api/system/status").json()
        assert {c["name"]: c["status"] for c in status["components"]}["Language model"] == "disabled"


# --- collections ----------------------------------------------------------------------------


def test_collection_crud(client):
    h = register(client)
    doc = upload(client, h, "policy.txt", POLICY.encode()).json()["document"]
    c = client.post("/api/collections", headers=h, json={"name": "Research", "description": "Papers"}).json()
    assert client.post("/api/collections", headers=h, json={"name": "research"}).status_code == 409

    assert client.post(f"/api/collections/{c['id']}/documents", headers=h, json={"document_ids": [doc["id"]]}).json()["document_count"] == 1
    assert client.get(f"/api/documents?collection_id={c['id']}", headers=h).json()[0]["id"] == doc["id"]
    assert client.patch(f"/api/collections/{c['id']}", headers=h, json={"name": "Papers"}).json()["name"] == "Papers"
    assert client.delete(f"/api/collections/{c['id']}/documents/{doc['id']}", headers=h).json()["document_count"] == 0
    assert client.delete(f"/api/collections/{c['id']}", headers=h).status_code == 204
    assert client.get(f"/api/documents/{doc['id']}", headers=h).status_code == 200  # documents survive


# --- analysis ---------------------------------------------------------------------------------


def test_analysis_endpoints(client):
    h = register(client)
    a = upload(client, h, "policy.txt", POLICY.encode()).json()["document"]["id"]
    b = upload(client, h, "finance.txt", FINANCE.encode()).json()["document"]["id"]

    s = client.post("/api/analysis/summarize", headers=h, json={"document_id": a}).json()
    assert s["mode"] == "generated" and s["citations"]
    assert client.post("/api/analysis/summarize", headers=h, json={"document_id": a, "kind": "key_points"}).status_code == 200
    assert client.post("/api/analysis/compare", headers=h, json={"document_ids": [a, b]}).status_code == 200
    assert client.post("/api/analysis/compare", headers=h, json={"document_ids": [a, a]}).status_code == 422

    e = client.post("/api/analysis/extract", headers=h, json={"document_ids": [b], "fields": ["revenue", "ceo"]}).json()
    assert {f["field"]: f["value"] for f in e["fields"]} == {"revenue": "4.8 million EUR", "ceo": None}


# --- demo and account deletion --------------------------------------------------------------------


def test_demo_account_gets_sample_documents(tmp_path):
    demo = tmp_path / "demo"
    demo.mkdir()
    (demo / "policy.txt").write_text(POLICY)
    (demo / "manifest.json").write_text(json.dumps({
        "collections": [{"name": "Handbook", "description": ""}],
        "documents": [{"file": "policy.txt", "collection": "Handbook"}],
        "questions": ["How much leave?"],
    }))
    with make_client(tmp_path, demo_dir=demo) as client:
        token = client.post("/api/auth/demo").json()["access_token"]
        h = {"Authorization": f"Bearer {token}"}
        assert client.get("/api/auth/me", headers=h).json()["is_demo"] is True
        docs = client.get("/api/documents", headers=h).json()
        assert [d["status"] for d in docs] == ["indexed"]
        assert client.get("/api/collections", headers=h).json()[0]["document_count"] == 1
        assert client.get("/api/auth/demo/info").json()["questions"] == ["How much leave?"]
        # A second visitor gets a separate workspace.
        other = client.post("/api/auth/demo").json()["access_token"]
        assert other != token


def test_delete_account_erases_everything(client):
    h = register(client)
    upload(client, h, "policy.txt", POLICY.encode())
    user_id = client.get("/api/auth/me", headers=h).json()["id"]
    assert client.delete("/api/auth/me", headers=h).status_code == 204
    assert client.app.state.ctx.vector_store.count(user_id) == 0
    assert client.get("/api/auth/me", headers=h).status_code == 401
