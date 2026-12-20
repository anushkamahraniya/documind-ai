"""The hosted chat model, tested against a fake HTTP server (no network, no key)."""

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.generation import api_llm
from app.generation.api_llm import ApiChatLLM
from app.main import create_app
from app.services.model_manager import ModelManager, ModelUnavailableError
from tests.fakes import FakeEmbedder, FakeLLM, FakeReranker


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(api_llm.time, "sleep", lambda _s: None)


def make_llm(responses: list[httpx.Response], seen: list[httpx.Request] | None = None) -> ApiChatLLM:
    queue = list(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return queue.pop(0)

    return ApiChatLLM("https://api.example.com/v1/", "test-key", "some-model", transport=httpx.MockTransport(handler))


def reply(text: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": f"  {text}  "}}]})


def test_sends_an_openai_style_request_and_returns_the_text():
    seen: list[httpx.Request] = []
    llm = make_llm([reply("Hello there.")], seen)
    assert llm.generate([{"role": "user", "content": "hi"}], max_new_tokens=50) == "Hello there."
    request = seen[0]
    assert request.url == "https://api.example.com/v1/chat/completions"
    assert request.headers["Authorization"] == "Bearer test-key"
    body = request.read().decode()
    assert '"model":"some-model"' in body and '"max_tokens":50' in body and '"temperature":0' in body
    assert "reasoning_effort" not in body


def test_gpt_oss_gets_room_to_think():
    seen: list[httpx.Request] = []
    llm = ApiChatLLM("https://api.example.com/v1", "k", "openai/gpt-oss-120b",
                     transport=httpx.MockTransport(lambda r: (seen.append(r), reply("Ok."))[1]))
    assert llm.generate([{"role": "user", "content": "q"}], max_new_tokens=50) == "Ok."
    body = seen[0].read().decode()
    assert f'"max_tokens":{50 + api_llm.REASONING_TOKENS}' in body
    assert '"reasoning_effort":"low"' in body and '"include_reasoning":false' in body


def test_retries_when_rate_limited():
    llm = make_llm([httpx.Response(429, headers={"retry-after": "1"}), reply("Second time lucky.")])
    assert llm.generate([{"role": "user", "content": "q"}]) == "Second time lucky."


def test_gives_a_friendly_error_when_still_busy():
    llm = make_llm([httpx.Response(429)] * 3)
    with pytest.raises(ModelUnavailableError, match="busy"):
        llm.generate([{"role": "user", "content": "q"}])


def test_does_not_retry_a_rejected_request():
    llm = make_llm([httpx.Response(401)])
    with pytest.raises(ModelUnavailableError, match="401"):
        llm.generate([{"role": "user", "content": "q"}])


def test_needs_a_key():
    with pytest.raises(ValueError):
        ApiChatLLM("https://api.example.com/v1", "", "some-model")


def test_settings_report_the_model_that_writes_answers():
    assert Settings(_env_file=None).llm_name == "Qwen/Qwen2.5-3B-Instruct"
    api = Settings(_env_file=None, llm_provider="api", llm_api_model="llama-x")
    assert api.llm_name == "llama-x"
    assert "secret-value" not in repr(Settings(_env_file=None, llm_api_key="secret-value"))  # key never shown


def _client(tmp_path, **overrides) -> TestClient:
    settings = Settings(
        _env_file=None,
        secret_key="test-secret",
        raw_dir=tmp_path / "raw",
        processed_dir=tmp_path / "processed",
        database_url=f"sqlite:///{(tmp_path / 'db.sqlite').as_posix()}",
        qdrant_path=":memory:",
        warmup_models=False,
        frontend_dist=tmp_path / "no-frontend",
        **overrides,
    )
    models = ModelManager(settings, embedder=FakeEmbedder(), reranker=FakeReranker(), llm=FakeLLM())
    return TestClient(create_app(settings, models=models, synchronous_ingestion=True))


def test_blocks_framing_by_default(tmp_path):
    with _client(tmp_path) as client:
        headers = client.get("/api/system/status").headers
    assert headers["X-Frame-Options"] == "SAMEORIGIN"
    assert "Content-Security-Policy" not in headers


def test_allows_listed_sites_to_frame_the_app(tmp_path):
    with _client(tmp_path, frame_ancestors=["https://huggingface.co"]) as client:
        headers = client.get("/api/system/status").headers
    assert headers["Content-Security-Policy"] == "frame-ancestors 'self' https://huggingface.co"
    assert "X-Frame-Options" not in headers
