import pytest

from app.services.smalltalk import fallback_reply, small_talk_kind
from tests.test_api import POLICY, make_client, register, upload


@pytest.mark.parametrize("message, kind", [
    ("hi", "greeting"), ("Hello!", "greeting"), ("hey there", "greeting"), ("good morning", "greeting"),
    ("hi, how are you?", "greeting"), ("how are you", "wellbeing"), ("thanks!", "thanks"),
    ("thank you so much", "thanks"), ("bye", "farewell"), ("ok", "ack"), ("who are you?", "identity"),
    ("what can you do", "help"), ("hello, what can you do?", "greeting"), ("help", "help"),
])
def test_small_talk_is_recognised(message, kind):
    assert small_talk_kind(message) == kind


@pytest.mark.parametrize("message", [
    "hi, how many leave days do I get?", "What is the remote work policy?", "thanks, and what about sick leave?",
    "summarize my documents", "how are you supposed to request leave", "help me find the expense limit", "",
])
def test_document_questions_are_not_small_talk(message):
    assert small_talk_kind(message) is None


def test_fallback_replies_mention_uploading_only_without_documents():
    assert "Documents page" in fallback_reply("greeting", 0)
    assert "Documents page" not in fallback_reply("greeting", 3)


def test_greeting_gets_a_conversational_reply_without_documents(tmp_path):
    with make_client(tmp_path) as client:
        h = register(client)
        msg = client.post("/api/chat", headers=h, json={"content": "hi"}).json()["assistant_message"]
        assert msg["mode"] == "chat"
        assert msg["citations"] == []
        assert "Hello" in msg["content"]


def test_greeting_does_not_search_documents(tmp_path):
    with make_client(tmp_path) as client:
        h = register(client)
        upload(client, h, "policy.txt", POLICY.encode())
        msg = client.post("/api/chat", headers=h, json={"content": "thanks!"}).json()["assistant_message"]
        assert msg["mode"] == "chat" and msg["citations"] == []


def test_small_talk_without_language_model_uses_fallback(tmp_path):
    with make_client(tmp_path, llm=False) as client:
        h = register(client)
        msg = client.post("/api/chat", headers=h, json={"content": "who are you?"}).json()["assistant_message"]
        assert msg["mode"] == "chat"
        assert "DocuMind" in msg["content"]
