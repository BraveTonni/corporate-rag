"""Async client for the MinerU V1 Tasks API."""

# Pyright cannot infer the shape of MinerU's dynamic JSON payloads.
# pyright: reportUnknownArgumentType=false, reportUnknownMemberType=false, reportUnknownVariableType=false

from __future__ import annotations

import asyncio
import re
import time
from typing import Any
from urllib.parse import quote, urlsplit

import httpx

CREATE_TASK_PATH = "/v1/tasks"
TASK_PATH = "/v1/tasks/{task_id}"
OUTPUT_FORMATS = ("default",)

_EMPTY_FILE_NAME_CHARS = re.compile(r"[\x00-\x1f\x7f/\\:]")
_TERMINAL_PARENT_STATUSES = frozenset({"completed", "partial", "failed", "canceled"})
_FAILED_FILE_STATUSES = frozenset({"failed", "canceled"})
_COMPLETED_FILE_STATUS = "completed"


class MinerUError(Exception):
    """Raised when MinerU cannot parse a document."""


class MinerUClient:
    """Minimal async client for the MinerU V1 Tasks API.

    Implements the create -> upload -> poll -> download flow and wraps every
    transport, HTTP and payload problem into a safe :class:`MinerUError`.
    """

    def __init__(
        self,
        base_url: str,
        api_key: str | None = None,
        timeout: float = 900.0,
        poll_interval: float = 2.0,
        tier: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not base_url.strip():
            raise ValueError("base_url must not be empty")
        self._base_url = base_url.strip().rstrip("/")
        self._api_key = api_key.strip() if isinstance(api_key, str) and api_key.strip() else None
        self._timeout = max(float(timeout), 0.0)
        self._poll_interval = max(float(poll_interval), 0.0)
        self._tier = tier.strip() if isinstance(tier, str) and tier.strip() else None
        self._transport = transport

    @property
    def base_url(self) -> str:
        """Configured MinerU API base URL."""
        return self._base_url

    def _headers(self) -> dict[str, str]:
        """Return authorization headers, sent only when an API key is set."""
        if self._api_key:
            return {"Authorization": f"Bearer {self._api_key}"}
        return {}

    async def parse_document(self, filename: str, content: bytes) -> bytes:
        """Submit a document to MinerU and return the resulting ZIP archive."""
        if not content:
            raise MinerUError("Document content is empty")
        file_name = _safe_file_name(filename)

        task_payload: dict[str, Any] = {
            "files": [{"file_name": file_name, "bytes": len(content)}],
            "output_formats": list(OUTPUT_FORMATS),
        }
        if self._tier:
            task_payload["tier"] = self._tier

        deadline = time.monotonic() + self._timeout
        request_timeout = httpx.Timeout(max(self._timeout, 0.001))
        async with httpx.AsyncClient(
            transport=self._transport,
            timeout=request_timeout,
            follow_redirects=False,
        ) as client:
            task = await self._create_task(client, task_payload, deadline)
            task_id = task["task_id"]
            file_entry = task["file"]

            upload = file_entry.get("upload")
            if isinstance(upload, dict):
                await self._upload(client, upload, content, deadline)

            file_entry = await self._poll_task(client, task_id, file_entry.get("file_id"), deadline)
            result_url = file_entry.get("result_url")
            if not isinstance(result_url, str) or not result_url:
                raise MinerUError("MinerU did not return a result archive")
            return await self._download(client, result_url, deadline)

    async def _create_task(
        self,
        client: httpx.AsyncClient,
        payload: dict[str, Any],
        deadline: float,
    ) -> dict[str, Any]:
        """Create a task and return its id plus the first file entry."""
        response = await self._request(
            client,
            "POST",
            f"{self._base_url}{CREATE_TASK_PATH}",
            headers=self._headers(),
            json_body=payload,
            deadline=deadline,
        )
        if response.status_code not in (200, 201, 202):
            raise MinerUError(f"MinerU request failed with status {response.status_code}")

        data = _json_object(response)
        task_id = data.get("task_id")
        if not isinstance(task_id, str) or not task_id:
            raise MinerUError("MinerU returned an invalid response")

        files = data.get("files")
        file_entry: dict[str, Any] = {}
        if isinstance(files, list) and files and isinstance(files[0], dict):
            file_entry = files[0]
        return {"task_id": task_id, "file": file_entry}

    async def _upload(
        self,
        client: httpx.AsyncClient,
        upload: dict[str, Any],
        content: bytes,
        deadline: float,
    ) -> None:
        """Upload raw bytes to the upload link returned by MinerU."""
        upload_url = upload.get("url")
        if not isinstance(upload_url, str) or not upload_url:
            raise MinerUError("MinerU returned an invalid response")

        headers: dict[str, str] = {}
        raw_headers = upload.get("headers")
        if isinstance(raw_headers, dict):
            headers = {
                str(key): str(value)
                for key, value in raw_headers.items()
                if isinstance(key, str) and isinstance(value, str)
            }
        if self._same_origin(upload_url):
            headers = {**self._headers(), **headers}

        response = await self._request(
            client,
            "PUT",
            upload_url,
            headers=headers or None,
            content=content,
            deadline=deadline,
        )
        if not response.is_success:
            raise MinerUError(f"MinerU upload failed with status {response.status_code}")

    async def _poll_task(
        self,
        client: httpx.AsyncClient,
        task_id: str,
        file_id: str | None,
        deadline: float,
    ) -> dict[str, Any]:
        """Poll a task until it reaches a terminal state and return its file entry."""
        endpoint = f"{self._base_url}{TASK_PATH.format(task_id=quote(task_id, safe=''))}"
        while True:
            self._remaining(deadline)
            response = await self._request(
                client,
                "GET",
                endpoint,
                headers=self._headers(),
                deadline=deadline,
            )
            if response.status_code != 200:
                raise MinerUError(f"MinerU request failed with status {response.status_code}")

            data = _json_object(response)
            parent_status = data.get("status")
            file_entry = _select_file(data, file_id)
            file_status = file_entry.get("status") if file_entry else None

            if file_status == _COMPLETED_FILE_STATUS:
                return file_entry
            if (
                file_status in _FAILED_FILE_STATUSES
                or parent_status in _FAILED_FILE_STATUSES
                or parent_status == "partial"
                or isinstance(data.get("error"), dict)
            ):
                raise MinerUError("MinerU could not process the document")
            if parent_status in _TERMINAL_PARENT_STATUSES:
                raise MinerUError("MinerU returned an invalid response")

            remaining = self._remaining(deadline)
            await asyncio.sleep(min(self._poll_interval, remaining))

    async def _download(
        self,
        client: httpx.AsyncClient,
        result_url: str,
        deadline: float,
    ) -> bytes:
        """Download and validate the result ZIP archive."""
        headers = self._headers() if self._same_origin(result_url) else None
        response = await self._request(
            client,
            "GET",
            result_url,
            headers=headers,
            deadline=deadline,
        )
        if not response.is_success:
            raise MinerUError(f"MinerU download failed with status {response.status_code}")

        archive = response.content
        if not archive:
            raise MinerUError("MinerU returned an empty result archive")
        if not archive.startswith(b"PK"):
            raise MinerUError("MinerU returned an invalid result archive")
        return archive

    async def _request(
        self,
        client: httpx.AsyncClient,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        json_body: Any | None = None,
        content: bytes | None = None,
        deadline: float,
    ) -> httpx.Response:
        """Perform one HTTP request, translating transport failures safely."""
        remaining = self._remaining(deadline)
        request_timeout = min(max(self._timeout, 0.001), remaining)
        try:
            return await client.request(
                method,
                url,
                headers=headers,
                json=json_body,
                content=content,
                timeout=request_timeout,
            )
        except httpx.TimeoutException:
            raise MinerUError("MinerU request timed out") from None
        except httpx.HTTPError:
            raise MinerUError("MinerU service is unavailable") from None

    def _remaining(self, deadline: float) -> float:
        """Return seconds left before the overall deadline or raise a timeout."""
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise MinerUError("MinerU request timed out")
        return remaining

    def _same_origin(self, url: str) -> bool:
        """Return True when ``url`` targets the configured MinerU API origin."""
        try:
            target = urlsplit(url)
            base = urlsplit(self._base_url)
        except ValueError:
            return False
        return (
            target.scheme.lower() == base.scheme.lower()
            and target.netloc.lower() == base.netloc.lower()
        )


def _json_object(response: httpx.Response) -> dict[str, Any]:
    """Decode a JSON object or raise a safe MinerUError."""
    try:
        payload = response.json()
    except ValueError:
        raise MinerUError("MinerU returned an invalid response") from None
    if not isinstance(payload, dict):
        raise MinerUError("MinerU returned an invalid response")
    return payload


def _select_file(data: dict[str, Any], file_id: str | None) -> dict[str, Any]:
    """Select the task file entry matching ``file_id`` (or the first one)."""
    files = data.get("files")
    if not isinstance(files, list):
        return {}
    entries = [entry for entry in files if isinstance(entry, dict)]
    for entry in entries:
        if file_id is not None and entry.get("file_id") == file_id:
            return entry
    return entries[0] if entries else {}


def _safe_file_name(filename: str) -> str:
    """Return a basename accepted by the MinerU Tasks API."""
    raw = str(filename or "").strip()
    base = raw.replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = _EMPTY_FILE_NAME_CHARS.sub("_", base).strip()
    if not cleaned or cleaned in {".", ".."}:
        raise MinerUError("Invalid document filename")
    return cleaned[:255]
