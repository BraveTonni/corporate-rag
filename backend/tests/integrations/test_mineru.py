"""Tests for the MinerU V1 Tasks API client using `httpx.MockTransport`."""

from __future__ import annotations

import io
import json
import zipfile

import httpx
import pytest

from app.integrations.mineru import MinerUClient, MinerUError


def _zip_bytes(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


async def test_mineru_successful_task_flow() -> None:
    # Arrange
    result_archive = _zip_bytes(
        {"markdown.md": b"# Parsed", "structured_content.json": b'{"pages": []}'}
    )
    requests: list[httpx.Request] = []
    polls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal polls
        requests.append(request)
        if request.method == "POST" and request.url.path == "/v1/tasks":
            body = json.loads(request.content)
            assert body["output_formats"] == ["default"]
            assert body["tier"] == "standard"
            assert body["files"] == [{"file_name": "report.pdf", "bytes": 3}]
            return httpx.Response(
                202,
                json={
                    "task_id": "job-1",
                    "status": "waiting-file",
                    "files": [
                        {
                            "file_id": "file-1",
                            "file_name": "report.pdf",
                            "status": "waiting-file",
                            "upload": {
                                "url": "https://storage.test/upload?token=abc",
                                "headers": {"X-Signed": "yes"},
                                "expires_at": 1800003600,
                            },
                        }
                    ],
                },
            )
        if request.method == "PUT" and request.url.host == "storage.test":
            assert request.headers.get("X-Signed") == "yes"
            assert "Authorization" not in request.headers
            assert request.content == b"abc"
            return httpx.Response(200, json={"status": "ok"})
        if request.method == "GET" and request.url.path == "/v1/tasks/job-1":
            polls += 1
            if polls == 1:
                return httpx.Response(
                    200,
                    json={
                        "task_id": "job-1",
                        "status": "running",
                        "files": [{"file_id": "file-1", "status": "running"}],
                    },
                )
            return httpx.Response(
                200,
                json={
                    "task_id": "job-1",
                    "status": "completed",
                    "files": [
                        {
                            "file_id": "file-1",
                            "status": "completed",
                            "result_url": "http://mineru.test/v1/files/file-1/content",
                        }
                    ],
                },
            )
        if request.method == "GET" and request.url.path == "/v1/files/file-1/content":
            assert request.headers["Authorization"] == "Bearer secret"
            return httpx.Response(200, content=result_archive)
        raise AssertionError(f"unexpected request: {request.method} {request.url}")

    client = MinerUClient(
        "http://mineru.test",
        api_key="secret",
        timeout=5.0,
        poll_interval=0.01,
        tier="standard",
        transport=httpx.MockTransport(handler),
    )

    # Act
    archive = await client.parse_document("docs/report.pdf", b"abc")

    # Assert
    assert archive == result_archive
    assert requests[0].headers["Authorization"] == "Bearer secret"


async def test_mineru_failed_task_message_is_safe() -> None:
    # Arrange
    failed_task = {
        "task_id": "job-2",
        "status": "failed",
        "error": {"code": "parse_error", "message": "secret body /internal/path?token=abc"},
        "files": [
            {
                "file_id": "file-2",
                "status": "failed",
                "error": {"code": "parse_error", "message": "secret body"},
            }
        ],
    }

    def failed_task_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(
                202,
                json={
                    "task_id": "job-2",
                    "status": "waiting-file",
                    "files": [
                        {
                            "file_id": "file-2",
                            "status": "waiting-file",
                            "upload": {"url": "http://mineru.test/upload/file-2", "headers": {}},
                        }
                    ],
                },
            )
        if request.method == "PUT":
            return httpx.Response(200, json={})
        return httpx.Response(200, json=failed_task)

    client = MinerUClient(
        "http://mineru.test",
        api_key="super-secret",
        timeout=5.0,
        poll_interval=0.01,
        transport=httpx.MockTransport(failed_task_handler),
    )

    # Act
    with pytest.raises(MinerUError) as error:
        await client.parse_document("doc.pdf", b"abc")

    # Assert
    message = str(error.value)
    assert "super-secret" not in message
    assert "token=abc" not in message
    assert "secret body" not in message


async def test_mineru_server_error_raises_safe_error() -> None:
    # Arrange
    def server_error_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": {"message": "internal failure"}})

    client = MinerUClient("http://mineru.test", transport=httpx.MockTransport(server_error_handler))

    # Act
    with pytest.raises(MinerUError):
        await client.parse_document("doc.pdf", b"abc")

    # Assert
    # pytest.raises above is the check: a 5xx response must become MinerUError.


async def test_mineru_network_error_does_not_leak_url() -> None:
    # Arrange
    def connection_error_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out for http://mineru.test?api_key=leaked")

    client = MinerUClient(
        "http://mineru.test", transport=httpx.MockTransport(connection_error_handler)
    )

    # Act
    with pytest.raises(MinerUError) as network_error:
        await client.parse_document("doc.pdf", b"abc")

    # Assert
    assert "api_key=leaked" not in str(network_error.value)


async def test_mineru_invalid_archive_raises_safe_error() -> None:
    # Arrange
    def bad_archive_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(
                202,
                json={
                    "task_id": "job-3",
                    "status": "waiting-file",
                    "files": [
                        {
                            "file_id": "file-3",
                            "status": "waiting-file",
                            "upload": {"url": "http://mineru.test/upload/file-3", "headers": {}},
                        }
                    ],
                },
            )
        if request.method == "PUT":
            return httpx.Response(200, json={})
        if request.url.path == "/v1/tasks/job-3":
            return httpx.Response(
                200,
                json={
                    "task_id": "job-3",
                    "status": "completed",
                    "files": [
                        {
                            "file_id": "file-3",
                            "status": "completed",
                            "result_url": "http://mineru.test/v1/files/file-3/content",
                        }
                    ],
                },
            )
        return httpx.Response(200, content=b"this is not a zip archive")

    client = MinerUClient("http://mineru.test", transport=httpx.MockTransport(bad_archive_handler))

    # Act
    with pytest.raises(MinerUError):
        await client.parse_document("doc.pdf", b"abc")

    # Assert
    # pytest.raises above is the check: a non-zip result must become MinerUError.


async def test_mineru_rejects_empty_file_without_network() -> None:
    # Arrange
    client = MinerUClient("http://mineru.test")

    # Act
    with pytest.raises(MinerUError):
        await client.parse_document("doc.pdf", b"")

    # Assert
    # pytest.raises above is the check: empty input must be rejected.


async def test_mineru_polling_timeout() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(
                202,
                json={
                    "task_id": "job-4",
                    "status": "waiting-file",
                    "files": [
                        {
                            "file_id": "file-4",
                            "status": "waiting-file",
                            "upload": {"url": "http://mineru.test/upload/file-4", "headers": {}},
                        }
                    ],
                },
            )
        if request.method == "PUT":
            return httpx.Response(200, json={})
        return httpx.Response(
            200,
            json={
                "task_id": "job-4",
                "status": "running",
                "files": [{"file_id": "file-4", "status": "running"}],
            },
        )

    client = MinerUClient(
        "http://mineru.test",
        timeout=0.15,
        poll_interval=0.01,
        transport=httpx.MockTransport(handler),
    )

    # Act
    with pytest.raises(MinerUError) as error:
        await client.parse_document("doc.pdf", b"abc")

    # Assert
    assert "timed out" in str(error.value).lower()
