"""Tests for the OpenAI-compatible LLM client using ``httpx.MockTransport``."""

import json
from collections.abc import Callable

import httpx
import pytest

from app.integrations.llm import (
    LLMClient,
    LLMError,
    LLMNotConfiguredError,
    LLMResponseError,
    LLMTimeoutError,
)

BASE_URL = "https://llm.example.com/v1"
API_KEY = "secret-api-key"
MODEL = "test-model"

Handler = Callable[[httpx.Request], httpx.Response]


def _client(
    handler: Handler,
    *,
    base_url: str | None = BASE_URL,
    api_key: str | None = API_KEY,
    model: str | None = MODEL,
) -> LLMClient:
    return LLMClient(
        base_url=base_url,
        api_key=api_key,
        model=model,
        transport=httpx.MockTransport(handler),
    )


def _success_handler(
    captured: list[httpx.Request] | None = None, content: str = "Ответ"
) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        if captured is not None:
            captured.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    return handler


async def test_complete_sends_openai_payload_and_returns_content() -> None:
    # Arrange
    captured: list[httpx.Request] = []
    client = _client(_success_handler(captured, content="Ответ модели"))
    assert client.is_configured is True

    # Act
    result = await client.complete("Системный промпт", "Вопрос пользователя")

    # Assert
    assert result == "Ответ модели"
    assert len(captured) == 1
    request = captured[0]
    assert request.method == "POST"
    assert str(request.url) == f"{BASE_URL}/chat/completions"
    assert request.headers["authorization"] == f"Bearer {API_KEY}"
    assert request.headers["content-type"] == "application/json"
    assert json.loads(request.content) == {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": "Системный промпт"},
            {"role": "user", "content": "Вопрос пользователя"},
        ],
        "temperature": 0.1,
        "max_tokens": 1200,
    }


@pytest.mark.parametrize("api_key", [None, ""])
async def test_complete_without_api_key_sends_no_authorization(api_key: str | None) -> None:
    # Arrange
    captured: list[httpx.Request] = []
    client = _client(_success_handler(captured), api_key=api_key)

    # Act
    result = await client.complete("system", "user")

    # Assert
    assert result == "Ответ"
    assert "authorization" not in captured[0].headers


@pytest.mark.parametrize(
    ("base_url", "model"),
    [
        (None, MODEL),
        ("", MODEL),
        ("   ", MODEL),
        (BASE_URL, None),
        (BASE_URL, ""),
    ],
)
async def test_not_configured_client_raises_without_sending_request(
    base_url: str | None, model: str | None
) -> None:
    # Arrange
    captured: list[httpx.Request] = []
    client = _client(_success_handler(captured), base_url=base_url, model=model)
    assert client.is_configured is False

    # Act
    with pytest.raises(LLMNotConfiguredError):
        await client.complete("system", "user")

    # Assert
    assert captured == []


async def test_timeout_raises_timeout_error_with_safe_message() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("upstream timeout details", request=request)

    client = _client(handler)

    # Act
    with pytest.raises(LLMTimeoutError) as excinfo:
        await client.complete("system", "user")

    # Assert
    message = str(excinfo.value)
    assert "upstream timeout details" not in message
    assert API_KEY not in message


@pytest.mark.parametrize("status_code", [429, 500])
async def test_http_error_raises_llm_error_without_response_body(status_code: int) -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code,
            json={"error": {"message": f"provider rejected key {API_KEY}, body details"}},
        )

    client = _client(handler)

    # Act
    with pytest.raises(LLMError) as excinfo:
        await client.complete("system", "user")

    # Assert
    error = excinfo.value
    assert type(error) is LLMError
    message = str(error)
    assert str(status_code) in message
    assert API_KEY not in message
    assert "provider rejected key" not in message


async def test_malformed_json_raises_response_error() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>not a json payload</html>")

    client = _client(handler)

    # Act
    with pytest.raises(LLMResponseError):
        await client.complete("system", "user")

    # Assert
    # pytest.raises above is the check: malformed JSON must not be accepted.


@pytest.mark.parametrize("content", ["", "   "])
async def test_empty_content_raises_response_error(content: str) -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    client = _client(handler)

    # Act
    with pytest.raises(LLMResponseError):
        await client.complete("system", "user")

    # Assert
    # pytest.raises above is the check: blank content must be rejected.


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"choices": []},
        {"choices": [{}]},
        {"choices": [{"message": "not a mapping"}]},
        {"choices": [{"message": {}}]},
        {"choices": [{"message": {"content": None}}]},
    ],
)
async def test_missing_or_invalid_choices_raise_response_error(payload: object) -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    client = _client(handler)

    # Act
    with pytest.raises(LLMResponseError):
        await client.complete("system", "user")

    # Assert
    # pytest.raises above is the check: an invalid choices payload must not pass.


async def test_base_url_with_chat_completions_suffix_is_not_duplicated() -> None:
    # Arrange
    captured: list[httpx.Request] = []
    client = _client(
        _success_handler(captured),
        base_url=f"{BASE_URL}/chat/completions/",
    )

    # Act
    result = await client.complete("system", "user")

    # Assert
    assert result == "Ответ"
    assert str(captured[0].url) == f"{BASE_URL}/chat/completions"


async def test_transport_error_raises_generic_llm_error() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client = _client(handler)

    # Act
    with pytest.raises(LLMError) as excinfo:
        await client.complete("system", "user")

    # Assert
    assert type(excinfo.value) is LLMError
    assert str(excinfo.value) == "LLM request failed"


async def test_non_object_json_raises_response_error() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[{"choices": []}])

    client = _client(handler)

    # Act
    with pytest.raises(LLMResponseError, match="not a JSON object"):
        await client.complete("system", "user")

    # Assert
    # A JSON array is not a valid OpenAI-compatible response object.


async def test_non_object_choice_raises_response_error() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": ["not a choice"]})

    client = _client(handler)

    # Act
    with pytest.raises(LLMResponseError, match="invalid choice"):
        await client.complete("system", "user")

    # Assert
    # A malformed choice entry must be rejected instead of silently ignored.


def _sse_handler(
    frames: list[str],
    captured: list[httpx.Request] | None = None,
    status_code: int = 200,
) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        if captured is not None:
            captured.append(request)
        if status_code != 200:
            return httpx.Response(status_code, json={"error": "upstream"})
        body = "".join(f"data: {frame}\n\n" for frame in frames)
        return httpx.Response(
            200,
            content=body.encode(),
            headers={"content-type": "text/event-stream"},
        )

    return handler


async def _collect(client: LLMClient) -> list[str]:
    return [delta async for delta in client.stream("system", "user")]


async def test_stream_yields_text_deltas_and_requests_streaming() -> None:
    # Arrange
    captured: list[httpx.Request] = []
    frames = [
        json.dumps({"choices": [{"delta": {"content": "Монтаж "}}]}),
        json.dumps({"choices": [{"delta": {"content": "оборудования"}}]}),
        "[DONE]",
    ]
    client = _client(_sse_handler(frames, captured))

    # Act
    deltas = await _collect(client)

    # Assert
    assert deltas == ["Монтаж ", "оборудования"]
    payload = json.loads(captured[0].content)
    assert payload["stream"] is True
    assert captured[0].headers["authorization"] == f"Bearer {API_KEY}"


async def test_stream_ignores_service_and_malformed_frames() -> None:
    # Arrange
    frames = [
        "not-json",
        json.dumps([1, 2, 3]),
        json.dumps({"choices": []}),
        json.dumps({"choices": ["not a choice"]}),
        json.dumps({"choices": [{"delta": {"role": "assistant"}}]}),
        json.dumps({"choices": [{"delta": "not a mapping"}]}),
        json.dumps({"choices": [{"delta": {"content": None}}]}),
        json.dumps({"choices": [{"delta": {"content": 42}}]}),
        json.dumps({"choices": [{"delta": {"content": "Текст"}}]}),
    ]
    body = "event: ping\n\n: comment\n\n" + "".join(f"data: {frame}\n\n" for frame in frames)
    client = _client(lambda request: httpx.Response(200, content=body.encode()))

    # Act
    deltas = await _collect(client)

    # Assert
    assert deltas == ["Текст"]


@pytest.mark.parametrize("base_url", [None, "", "   "])
async def test_stream_rejects_unconfigured_client(base_url: str | None) -> None:
    # Arrange
    client = _client(_sse_handler([]), base_url=base_url)

    # Act
    with pytest.raises(LLMNotConfiguredError):
        await _collect(client)

    # Assert
    # An unconfigured streaming client must fail before any network request.


@pytest.mark.parametrize("status_code", [429, 500])
async def test_stream_maps_http_errors_without_body(status_code: int) -> None:
    # Arrange
    client = _client(_sse_handler([], status_code=status_code))

    # Act
    with pytest.raises(LLMError) as excinfo:
        await _collect(client)

    # Assert
    assert str(status_code) in str(excinfo.value)
    assert "upstream" not in str(excinfo.value)


async def test_stream_timeout_raises_timeout_error() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout details", request=request)

    client = _client(handler)

    # Act
    with pytest.raises(LLMTimeoutError) as excinfo:
        await _collect(client)

    # Assert
    assert "timeout details" not in str(excinfo.value)


async def test_stream_transport_error_raises_llm_error() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection details", request=request)

    client = _client(handler)

    # Act
    with pytest.raises(LLMError) as excinfo:
        await _collect(client)

    # Assert
    assert str(excinfo.value) == "LLM request failed"

