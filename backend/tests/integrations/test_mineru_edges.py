"""Edge-case tests for the MinerU V1 Tasks API client."""

from __future__ import annotations

import json
import zipfile
from io import BytesIO

import httpx
import pytest

from app.integrations.mineru import (
    MinerUClient,
    MinerUError,
    _json_object,
    _safe_file_name,
    _select_file,
)

RESULT_ARCHIVE = b"PK\x03\x04zip"


def _zip_bytes(entries: dict[str, bytes]) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def _make_client(handler: httpx.MockTransport) -> MinerUClient:
    return MinerUClient("http://mineru.test", transport=handler)


def test_client_rejects_blank_base_url() -> None:
    # Arrange: a blank base URL is supplied by the caller.

    # Act
    with pytest.raises(ValueError, match="base_url"):
        MinerUClient("   ")

    # Assert
    # A blank base URL would produce invalid requests, so construction fails.


def test_client_normalizes_configuration() -> None:
    # Arrange
    base_url = "http://mineru.test/"

    # Act
    client = MinerUClient(base_url, api_key="  ", tier="  ", timeout=-5, poll_interval=-1)

    # Assert
    assert client.base_url == "http://mineru.test"
    assert client._api_key is None  # type: ignore[attr-defined]
    assert client._tier is None  # type: ignore[attr-defined]
    assert client._timeout == 0.0  # type: ignore[attr-defined]
    assert client._poll_interval == 0.0  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("docs/report.pdf", "report.pdf"),
        ("..\\..\\report.PDF", "report.PDF"),
        ("weird\x00name.pdf", "weird_name.pdf"),
        ("x" * 400 + ".pdf", "x" * 255),
    ],
)
def test_safe_file_name_strips_paths_and_unsafe_characters(
    filename: str,
    expected: str,
) -> None:
    # Arrange: the filename is supplied by the parameter.

    # Act
    sanitized = _safe_file_name(filename)

    # Assert
    assert sanitized == expected


@pytest.mark.parametrize("filename", ["", "   ", ".", "..", "/", "\\"])
def test_safe_file_name_rejects_empty_results(filename: str) -> None:
    # Arrange: the invalid filename is supplied by the parameter.

    # Act
    with pytest.raises(MinerUError, match="filename"):
        _safe_file_name(filename)

    # Assert
    # A filename that sanitizes to nothing must be rejected.


async def test_parse_rejects_empty_content_without_network() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no request expected")

    client = _make_client(httpx.MockTransport(handler))

    # Act
    with pytest.raises(MinerUError, match="empty"):
        await client.parse_document("doc.pdf", b"")

    # Assert
    assert _zip_bytes({"a": b"b"}).startswith(b"PK")


async def test_invalid_task_id_is_rejected() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(202, json={"files": []})

    client = _make_client(httpx.MockTransport(handler))

    # Act
    with pytest.raises(MinerUError, match="invalid response"):
        await client.parse_document("doc.pdf", b"data")

    # Assert
    # A response without a usable task id must not be polled.


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(202, text="not json"),
        httpx.Response(202, json=[]),
    ],
)
async def test_create_task_rejects_malformed_payloads(response: httpx.Response) -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        return response

    client = _make_client(httpx.MockTransport(handler))

    # Act
    with pytest.raises(MinerUError, match="invalid response"):
        await client.parse_document("doc.pdf", b"data")

    # Assert
    # Malformed provider payloads must be converted into a safe MinerUError.


async def test_create_task_without_files_entry_polls_and_downloads() -> None:
    # Arrange
    archive = _zip_bytes({"markdown.md": b"# Done"})

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(202, json={"task_id": "job-1"})
        if request.url.path == "/v1/tasks/job-1":
            return httpx.Response(
                200,
                json={
                    "status": "completed",
                    "files": [{"status": "completed", "result_url": "https://files.test/result"}],
                },
            )
        return httpx.Response(200, content=archive)

    client = _make_client(httpx.MockTransport(handler))

    # Act
    result = await client.parse_document("doc.pdf", b"data")

    # Assert
    assert result == archive


async def test_upload_entry_without_url_is_rejected() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            202,
            json={"task_id": "job-1", "files": [{"file_id": "f", "upload": {}}]},
        )

    client = _make_client(httpx.MockTransport(handler))

    # Act
    with pytest.raises(MinerUError, match="invalid response"):
        await client.parse_document("doc.pdf", b"data")

    # Assert
    # An upload entry without a URL cannot be used, so the task fails safely.


async def test_upload_failure_status_is_reported_without_body() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(
                202,
                json={
                    "task_id": "job-1",
                    "files": [{"file_id": "f", "upload": {"url": "http://mineru.test/upload"}}],
                },
            )
        return httpx.Response(500, json={"error": "secret provider body"})

    client = _make_client(httpx.MockTransport(handler))

    # Act
    with pytest.raises(MinerUError, match="upload failed with status 500") as error:
        await client.parse_document("doc.pdf", b"data")

    # Assert
    assert "secret provider body" not in str(error.value)


async def test_poll_failure_status_is_reported() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(202, json={"task_id": "job-1"})
        return httpx.Response(503, text="busy")

    client = _make_client(httpx.MockTransport(handler))

    # Act
    with pytest.raises(MinerUError, match="status 503"):
        await client.parse_document("doc.pdf", b"data")

    # Assert
    # A non-200 poll response must stop the polling loop safely.


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="not json"),
        httpx.Response(200, json=["not", "an", "object"]),
    ],
)
async def test_poll_rejects_malformed_payloads(response: httpx.Response) -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(202, json={"task_id": "job-1"})
        return response

    client = _make_client(httpx.MockTransport(handler))

    # Act
    with pytest.raises(MinerUError, match="invalid response"):
        await client.parse_document("doc.pdf", b"data")

    # Assert
    # Malformed polling payloads must not crash the client with raw errors.


@pytest.mark.parametrize(
    "poll_payload",
    [
        {"status": "completed", "files": [{"file_id": "f", "status": "running"}]},
        {"status": "partial", "files": [{"file_id": "f", "status": "running"}]},
        {"status": "running", "files": [], "error": {"code": "parse_error"}},
    ],
)
async def test_poll_rejects_terminal_and_error_states(
    poll_payload: dict[str, object],
) -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(202, json={"task_id": "job-1"})
        return httpx.Response(200, json=poll_payload)

    client = _make_client(httpx.MockTransport(handler))

    # Act
    with pytest.raises(MinerUError):
        await client.parse_document("doc.pdf", b"data")

    # Assert
    # Terminal states without a completed file must not loop forever.


async def test_completed_task_without_result_url_is_rejected() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(202, json={"task_id": "job-1"})
        return httpx.Response(
            200,
            json={"status": "completed", "files": [{"file_id": "f", "status": "completed"}]},
        )

    client = _make_client(httpx.MockTransport(handler))

    # Act
    with pytest.raises(MinerUError, match="result archive"):
        await client.parse_document("doc.pdf", b"data")

    # Assert
    # A completed file without a result URL cannot produce an archive.


def _completed_task_handler(
    download_response: httpx.Response,
) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(202, json={"task_id": "job-1"})
        if request.url.path == "/v1/tasks/job-1":
            return httpx.Response(
                200,
                json={
                    "status": "completed",
                    "files": [
                        {
                            "file_id": "f",
                            "status": "completed",
                            "result_url": "https://files.test/result",
                        }
                    ],
                },
            )
        return download_response

    return httpx.MockTransport(handler)


async def test_download_failure_status_is_reported() -> None:
    # Arrange
    transport = _completed_task_handler(httpx.Response(404, text="gone"))
    client = _make_client(transport)

    # Act
    with pytest.raises(MinerUError, match="download failed with status 404"):
        await client.parse_document("doc.pdf", b"data")

    # Assert
    # A failed archive download must become a safe MinerUError.


async def test_download_empty_archive_is_rejected() -> None:
    # Arrange
    transport = _completed_task_handler(httpx.Response(200, content=b""))
    client = _make_client(transport)

    # Act
    with pytest.raises(MinerUError, match="empty result archive"):
        await client.parse_document("doc.pdf", b"data")

    # Assert
    # An empty archive cannot be unpacked, so it is rejected early.


async def test_transport_error_is_reported_safely() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused for private url", request=request)

    client = _make_client(httpx.MockTransport(handler))

    # Act
    with pytest.raises(MinerUError, match="service is unavailable") as error:
        await client.parse_document("doc.pdf", b"data")

    # Assert
    assert "private url" not in str(error.value)


def test_same_origin_rejects_invalid_urls() -> None:
    # Arrange
    client = MinerUClient("http://mineru.test")

    # Act
    same_origin = client._same_origin("http://[::1")

    # Assert
    assert same_origin is False


def test_same_origin_is_case_insensitive() -> None:
    # Arrange
    client = MinerUClient("http://mineru.test")

    # Act
    same_origin = client._same_origin("HTTP://MINERU.TEST/upload")

    # Assert
    assert same_origin is True


def test_json_object_rejects_invalid_payloads() -> None:
    # Arrange
    invalid_json = httpx.Response(200, text="not json")
    non_object_json = httpx.Response(200, json=[1, 2, 3])

    # Act
    with pytest.raises(MinerUError):
        _json_object(invalid_json)
    with pytest.raises(MinerUError):
        _json_object(non_object_json)

    # Assert
    # Both payload problems must produce the same safe error type.


def test_select_file_handles_missing_and_matching_entries() -> None:
    # Arrange
    first = {"file_id": "first", "status": "completed"}
    second = {"file_id": "second", "status": "completed"}

    # Act
    missing_list = _select_file({"files": "not a list"}, None)
    no_match_default = _select_file({"files": [first, second]}, "unknown")
    matching = _select_file({"files": [first, second]}, "second")
    empty_list = _select_file({"files": []}, "first")

    # Assert
    assert missing_list == {}
    assert no_match_default == first
    assert matching == second
    assert empty_list == {}


async def test_filename_is_sanitized_before_upload() -> None:
    # Arrange
    captured: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            captured.append(json.loads(request.content))
            return httpx.Response(500)
        return httpx.Response(500)

    client = _make_client(httpx.MockTransport(handler))

    # Act
    with pytest.raises(MinerUError):
        await client.parse_document("../../private\\report.pdf", b"data")

    # Assert
    assert captured[0]["files"] == [{"file_name": "report.pdf", "bytes": 4}]
