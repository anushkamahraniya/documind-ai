"""Chat model behind an OpenAI-compatible API (Groq by default).

Used where there's no GPU, such as the free online demo. It has the same
generate() as the local model, so the rest of the app doesn't care which runs.
"""

from __future__ import annotations

import time

import httpx

from app.services.model_manager import ModelUnavailableError

MAX_ATTEMPTS = 3
MAX_WAIT_SECONDS = 8.0
# gpt-oss models think before answering, and the thinking counts toward max_tokens.
REASONING_TOKENS = 1024


class ApiChatLLM:
    def __init__(self, base_url: str, api_key: str, model: str, max_new_tokens: int = 512,
                 timeout: float = 60.0, transport: httpx.BaseTransport | None = None):
        if not api_key:
            raise ValueError("RAG_LLM_API_KEY is not set.")
        self.model_name = model
        self.max_new_tokens = max_new_tokens
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
            transport=transport,
        )

    def generate(self, messages: list[dict[str, str]], max_new_tokens: int | None = None) -> str:
        payload = {
            "model": self.model_name,
            "messages": messages,
            "max_tokens": max_new_tokens or self.max_new_tokens,
            "temperature": 0,  # same input, same answer
        }
        if "gpt-oss" in self.model_name:
            payload["max_tokens"] += REASONING_TOKENS
            payload["reasoning_effort"] = "low"
            payload["include_reasoning"] = False
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                response = self._client.post("/chat/completions", json=payload)
            except httpx.HTTPError as exc:
                if attempt == MAX_ATTEMPTS:
                    raise ModelUnavailableError("the answer service can't be reached. Please try again.") from exc
                time.sleep(attempt)
                continue

            if response.status_code == 429 or response.status_code >= 500:
                # Rate-limited or a hiccup on their side: wait a little and retry.
                if attempt == MAX_ATTEMPTS:
                    break
                time.sleep(_retry_after(response, default=float(attempt * 2)))
                continue
            if response.status_code >= 400:
                raise ModelUnavailableError(f"the answer service rejected the request ({response.status_code}).")

            try:
                return (response.json()["choices"][0]["message"]["content"] or "").strip()
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise ModelUnavailableError("the answer service sent back something unexpected.") from exc

        raise ModelUnavailableError("the free answer service is busy right now. Please try again in a minute.")


def _retry_after(response: httpx.Response, default: float) -> float:
    try:
        return min(float(response.headers.get("retry-after", default)), MAX_WAIT_SECONDS)
    except ValueError:
        return default
