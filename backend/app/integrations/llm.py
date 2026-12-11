"""OpenAI-compatible chat completions client used by the RAG pipeline.

The client never logs prompts, response bodies or the API key. Error messages are
safe to show to API clients: they may contain an HTTP status code but never the
provider response body, request URL or credentials.
"""

import json
from collections.abc import AsyncGenerator
from typing import cast

import httpx

__all__ = [
    "LLMClient",
    "LLMError",
    "LLMNotConfiguredError",
    "LLMResponseError",
    "LLMTimeoutError",
]


class LLMError(Exception):
    """Base error for the LLM integration."""


class LLMNotConfiguredError(LLMError):
    """The LLM client is missing a base URL or a model."""


class LLMTimeoutError(LLMError):
    """The LLM provider did not respond within the configured timeout."""


class LLMResponseError(LLMError):
    """The LLM provider returned a response that cannot be used."""


class LLMClient:
    """Minimal async client for OpenAI-compatible ``/chat/completions`` endpoints.

    A short-lived ``httpx.AsyncClient`` is created for every call, so the instance
    is cheap to construct and safe to share between requests. The optional
    ``transport`` is forwarded to ``httpx.AsyncClient`` and is intended for tests.
    """

    def __init__(
        self,
        base_url: str | None,
        api_key: str | None,
        model: str | None,
        timeout: float = 60.0,
        temperature: float = 0.1,
        max_tokens: int = 1200,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url
        self._api_key = api_key
        self._model = model
        self._timeout = timeout
        self._temperature = temperature
        self._max_tokens = max_tokens
        self._transport = transport

    @property
    def is_configured(self) -> bool:
        """Whether both a base URL and a model are configured."""
        return bool(
            self._base_url and self._base_url.strip() and self._model and self._model.strip()
        )

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        """Return the assistant reply for the given system and user prompts."""
        if not self.is_configured:
            raise LLMNotConfiguredError("LLM is not configured: base URL and model are required")

        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": self._temperature,
            "max_tokens": self._max_tokens,
        }

        headers: dict[str, str] = {}
        api_key = (self._api_key or "").strip()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                response = await client.post(
                    self._chat_completions_url(), json=payload, headers=headers
                )
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("LLM request timed out") from exc
        except httpx.HTTPError as exc:
            raise LLMError("LLM request failed") from exc

        if not response.is_success:
            raise LLMError(f"LLM service returned HTTP {response.status_code}")

        return self._extract_content(response)

    async def stream(self, system_prompt: str, user_prompt: str) -> AsyncGenerator[str, None]:
        """Yield assistant text deltas from a streaming chat completion."""
        if not self.is_configured:
            raise LLMNotConfiguredError("LLM is not configured: base URL and model are required")

        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": self._temperature,
            "max_tokens": self._max_tokens,
            "stream": True,
        }
        headers: dict[str, str] = {}
        api_key = (self._api_key or "").strip()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                async with client.stream(
                    "POST", self._chat_completions_url(), json=payload, headers=headers
                ) as response:
                    if not response.is_success:
                        raise LLMError(f"LLM service returned HTTP {response.status_code}")
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if not data or data == "[DONE]":
                            continue
                        delta = self._extract_stream_delta(data)
                        if delta:
                            yield delta
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("LLM request timed out") from exc
        except httpx.HTTPError as exc:
            raise LLMError("LLM request failed") from exc

    @staticmethod
    def _extract_stream_delta(data: str) -> str:
        """Return the text delta from one SSE ``data:`` payload, ignoring service chunks."""
        try:
            raw: object = json.loads(data)
        except ValueError:
            return ""
        if not isinstance(raw, dict):
            return ""
        payload = cast(dict[str, object], raw)
        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            return ""
        first_choice = cast(list[object], choices)[0]
        if not isinstance(first_choice, dict):
            return ""
        delta = cast(dict[str, object], first_choice).get("delta")
        if not isinstance(delta, dict):
            return ""
        content = cast(dict[str, object], delta).get("content")
        return content if isinstance(content, str) else ""

    def _chat_completions_url(self) -> str:
        base_url = (self._base_url or "").strip().rstrip("/")
        if base_url.endswith("/chat/completions"):
            return base_url
        return f"{base_url}/chat/completions"

    @staticmethod
    def _extract_content(response: httpx.Response) -> str:
        try:
            raw: object = response.json()
        except ValueError as exc:
            raise LLMResponseError("LLM response is not valid JSON") from exc

        if not isinstance(raw, dict):
            raise LLMResponseError("LLM response is not a JSON object")
        data = cast(dict[str, object], raw)

        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise LLMResponseError("LLM response does not contain choices")
        choices_list = cast(list[object], choices)

        first_choice = choices_list[0]
        if not isinstance(first_choice, dict):
            raise LLMResponseError("LLM response contains an invalid choice")
        choice = cast(dict[str, object], first_choice)

        message = choice.get("message")
        if not isinstance(message, dict):
            raise LLMResponseError("LLM response does not contain a message")
        message_data = cast(dict[str, object], message)

        content = message_data.get("content")
        if not isinstance(content, str) or not content.strip():
            raise LLMResponseError("LLM response content is empty or invalid")

        return content
