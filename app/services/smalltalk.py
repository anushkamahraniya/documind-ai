"""Replies to small talk like "hi", "thanks" or "what can you do?".

These have nothing to search for, so they'd always end in "not found". A greeting
with a real question ("hi, how many leave days do I get?") still goes to search.
"""

from __future__ import annotations

import re

_FILLER = r"(?:there|everyone|all|again|so much|a lot|very much|buddy|friend|man|bro|mate|documind|bot|team|!|\.|,|\?|\s)*"

_PATTERNS: dict[str, str] = {
    "greeting": r"(?:hi+|hey+|hello+|hiya|howdy|yo|sup|greetings|namaste|good (?:morning|afternoon|evening|day))",
    "wellbeing": r"(?:how (?:are|r) (?:you|u)(?: doing| today)?|how'?s it going|what'?s up|wh?at'?s new|how do you do)",
    "thanks": r"(?:thanks?(?: you| u)?|thank you|thx|ty|cheers|much appreciated|appreciate it|great,? thanks?)",
    "farewell": r"(?:bye+|goodbye|good night|see (?:you|ya)(?: later)?|later|take care|cya)",
    "ack": r"(?:ok(?:ay)?|k|cool|nice|great|awesome|perfect|got it|i see|alright|sure|fine|good|wow|lol|haha+|yes|no|yep|nope)",
    "identity": r"(?:who (?:are|r) (?:you|u)|what (?:are|r) (?:you|u)|what(?:'s| is) your name|are you (?:a )?(?:bot|ai|human|real))",
    "help": r"(?:help|what can (?:you|u) do|how (?:do|does) (?:this|it|you) work|what (?:do|can) i (?:ask|do)(?: here)?"
            r"|how (?:can|do) i use (?:this|you|it)|what should i ask|how to use(?: this)?|get started|start)",
}
_COMPILED = {kind: re.compile(rf"^\W*(?:{p}){_FILLER}$", re.IGNORECASE) for kind, p in _PATTERNS.items()}
# A greeting plus "how are you?" or "what can you do?".
_COMBINED = re.compile(
    rf"^\W*{_PATTERNS['greeting']}{_FILLER}(?:{_PATTERNS['wellbeing']}|{_PATTERNS['help']}|{_PATTERNS['identity']}){_FILLER}$",
    re.IGNORECASE,
)


def small_talk_kind(message: str) -> str | None:
    """The kind of small talk, or None if this should be answered from documents."""
    text = message.strip()
    if not text or len(text) > 80:
        return None
    for kind, pattern in _COMPILED.items():
        if pattern.match(text):
            return kind
    if _COMBINED.match(text):
        return "greeting"
    return None


CHAT_SYSTEM = """You are DocuMind, a friendly assistant inside an app where people upload their own documents (PDF, Word, text, Markdown) and ask questions about them. Answers about documents come from those documents, with sources; you can also answer general questions.

Right now the user sent a conversational message, not a question about their documents. Reply naturally and warmly in 1-2 short sentences, like a helpful person would.
- Do not state any facts from documents and do not make up what the documents contain.
- You answer questions about the user's documents (with sources) and general questions too.
- If they have ready documents, invite them to ask about those, naming one if it helps. If they have none, mention they can add one on the Documents page or just ask you anything.
- No headings, no lists, no citations, no sign-off phrases.

Examples of the tone:
User: hi -> Hi! How can I help you today?
User: thanks -> You're welcome! Anything else you'd like to check?"""


GENERAL_SYSTEM = """You are DocuMind, a helpful assistant. The user's documents do not cover this message (or they have no documents yet), so answer from your general knowledge.
- Be accurate, clear and concise. Use short bullet points or steps when they help.
- If you are not sure or the question needs current information (news, prices, today's date), say so plainly instead of guessing.
- Never say or imply the answer comes from the user's documents, and never write citations like [S1]."""


def build_general_messages(history: list[tuple[str, str]], message: str) -> list[dict[str, str]]:
    messages = [{"role": "system", "content": GENERAL_SYSTEM}]
    for role, text in history[-6:]:
        messages.append({"role": "assistant" if role == "assistant" else "user", "content": text[:1500]})
    messages.append({"role": "user", "content": message})
    return messages


def _context_line(doc_names: list[str], total: int) -> str:
    if total == 0:
        return "The user has no ready documents yet."
    shown = ", ".join(doc_names[:5]) + (f" and {total - 5} more" if total > 5 else "")
    return f"The user has {total} ready document{'s' if total != 1 else ''}: {shown}."


def build_chat_messages(history: list[tuple[str, str]], message: str, doc_names: list[str],
                        total: int) -> list[dict[str, str]]:
    messages = [{"role": "system", "content": f"{CHAT_SYSTEM}\n\n{_context_line(doc_names, total)}"}]
    for role, text in history[-4:]:
        messages.append({"role": "assistant" if role == "assistant" else "user", "content": text[:500]})
    messages.append({"role": "user", "content": message})
    return messages


def fallback_reply(kind: str, total: int) -> str:
    """Used when the language model is unavailable."""
    nudge = ("Ask me anything about your documents and I'll answer with the sources."
             if total else "Add a document on the Documents page, then ask me anything about it.")
    return {
        "greeting": f"Hi! {nudge}",
        "wellbeing": f"I'm doing well, thanks for asking. {nudge}",
        "thanks": "You're welcome! Let me know if there's anything else you'd like to know.",
        "farewell": "Bye! Your documents and chats will be here when you come back.",
        "ack": "Great. What would you like to know next?",
        "identity": f"I'm DocuMind. I read the documents you upload and answer questions about them, "
                    f"showing exactly where each answer came from. {nudge}",
        "help": "I answer questions using only the documents you upload, and show the sources for every answer. "
                "You can ask for a fact (\"How many leave days do I get?\"), a summary, or a comparison. "
                + ("" if total else "Start by adding a document on the Documents page."),
    }.get(kind, nudge).strip()
