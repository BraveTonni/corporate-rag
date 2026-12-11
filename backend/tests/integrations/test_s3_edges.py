"""Edge-case tests for the S3-compatible object storage adapter."""

from types import SimpleNamespace

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

from app.integrations import s3 as s3_module
from app.integrations.s3 import S3ObjectStorage, S3StorageError, get_configured_s3_storage


class FakeBody:
    """Minimal streaming body returned by the fake S3 client."""

    def __init__(self, payload: bytes) -> None:
        self._payload = payload
        self.closed = False

    def read(self) -> bytes:
        return self._payload

    def close(self) -> None:
        self.closed = True


class ScriptedS3Client:
    """Fake boto3 client with configurable failures and pagination."""

    def __init__(self) -> None:
        self.head_error: Exception | None = None
        self.create_error: Exception | None = None
        self.get_error: Exception | None = None
        self.get_response: dict[str, object] | None = None
        self.delete_error: Exception | None = None
        self.pages: list[dict[str, object]] = []
        self.list_errors: Exception | None = None
        self.list_calls: list[dict[str, object]] = []
        self.deleted: list[str] = []
        self.put_calls: list[tuple[str, bytes, str]] = []

    def head_bucket(self, Bucket: str) -> dict[str, object]:
        assert Bucket == "corporate-rag"
        if self.head_error is not None:
            raise self.head_error
        return {}

    def create_bucket(self, Bucket: str) -> dict[str, object]:
        if self.create_error is not None:
            raise self.create_error
        return {}

    def put_object(
        self,
        Bucket: str,
        Key: str,
        Body: bytes,
        ContentType: str,
    ) -> dict[str, object]:
        self.put_calls.append((Key, Body, ContentType))
        return {}

    def get_object(self, Bucket: str, Key: str) -> dict[str, object]:
        if self.get_error is not None:
            raise self.get_error
        if self.get_response is not None:
            return self.get_response
        return {"Body": FakeBody(b"payload")}

    def list_objects_v2(self, **kwargs: object) -> dict[str, object]:
        self.list_calls.append(kwargs)
        if self.list_errors is not None:
            raise self.list_errors
        index = len(self.list_calls) - 1
        assert index < len(self.pages)
        return self.pages[index]

    def delete_objects(self, Bucket: str, Delete: dict[str, object]) -> dict[str, object]:
        if self.delete_error is not None:
            raise self.delete_error
        objects = Delete["Objects"]
        assert isinstance(objects, list)
        for item in objects:
            assert isinstance(item, dict)
            key = item["Key"]
            assert isinstance(key, str)
            self.deleted.append(key)
        return {}


def _storage(client: object) -> S3ObjectStorage:
    return S3ObjectStorage(
        endpoint_url="http://seaweedfs:8333",
        access_key="key",
        secret_key="secret",
        bucket="corporate-rag",
        client=client,
    )


def test_bucket_property_exposes_configured_bucket() -> None:
    # Arrange
    storage = _storage(ScriptedS3Client())

    # Act
    bucket = storage.bucket

    # Assert
    assert bucket == "corporate-rag"


def test_client_is_created_lazily_once(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    created: list[ScriptedS3Client] = []
    scripted = ScriptedS3Client()

    def fake_client(service_name: str, **kwargs: object) -> ScriptedS3Client:
        assert service_name == "s3"
        created.append(scripted)
        return scripted

    monkeypatch.setattr(s3_module.boto3, "client", fake_client)
    storage = S3ObjectStorage(
        endpoint_url="http://seaweedfs:8333",
        access_key="key",
        secret_key="secret",
        bucket="corporate-rag",
    )

    # Act
    storage.ensure_bucket()
    storage.ensure_bucket()

    # Assert
    assert len(created) == 1
    assert scripted.put_calls == []


def test_ensure_bucket_wraps_unexpected_client_error() -> None:
    # Arrange
    client = ScriptedS3Client()
    client.head_error = ClientError(
        {"Error": {"Code": "403", "Message": "Forbidden"}},
        "HeadBucket",
    )

    # Act
    with pytest.raises(S3StorageError, match="bucket is unavailable"):
        _storage(client).ensure_bucket()

    # Assert
    # A permission error is not a missing bucket, so it must not be swallowed.


def test_ensure_bucket_wraps_boto_core_error() -> None:
    # Arrange
    client = ScriptedS3Client()
    client.head_error = EndpointConnectionError(endpoint_url="http://seaweedfs:8333")

    # Act
    with pytest.raises(S3StorageError, match="Object storage is unavailable"):
        _storage(client).ensure_bucket()

    # Assert
    # A transport-level failure must become a safe storage error.


def test_ensure_bucket_wraps_create_failure() -> None:
    # Arrange
    client = ScriptedS3Client()
    client.head_error = ClientError({"Error": {"Code": "404"}}, "HeadBucket")
    client.create_error = ClientError({"Error": {"Code": "500"}}, "CreateBucket")

    # Act
    with pytest.raises(S3StorageError, match="Could not create"):
        _storage(client).ensure_bucket()

    # Assert
    # A failed bucket creation must be reported without provider details.


def test_get_object_wraps_boto_core_error() -> None:
    # Arrange
    client = ScriptedS3Client()
    client.get_error = EndpointConnectionError(endpoint_url="http://seaweedfs:8333")

    # Act
    with pytest.raises(S3StorageError, match="Could not download"):
        _storage(client).get_object("external/acme/a.pdf")

    # Assert
    # A transport failure during download must become a safe storage error.


def test_get_object_wraps_missing_body() -> None:
    # Arrange
    client = ScriptedS3Client()
    client.get_response = {}

    # Act
    with pytest.raises(S3StorageError, match="Could not download"):
        _storage(client).get_object("external/acme/a.pdf")

    # Assert
    # A malformed provider response must not raise a raw KeyError.


def test_delete_prefix_paginates_through_all_pages() -> None:
    # Arrange
    client = ScriptedS3Client()
    client.pages = [
        {
            "Contents": [{"Key": "processed/1/a"}, {"Key": "processed/1/b"}],
            "IsTruncated": True,
            "NextContinuationToken": "token-1",
        },
        {
            "Contents": [{"Key": "processed/1/c"}],
            "IsTruncated": False,
        },
    ]
    storage = _storage(client)

    # Act
    storage.delete_prefix("processed/1/")

    # Assert
    assert client.deleted == ["processed/1/a", "processed/1/b", "processed/1/c"]
    assert "ContinuationToken" not in client.list_calls[0]
    assert client.list_calls[1]["ContinuationToken"] == "token-1"


def test_delete_prefix_wraps_errors() -> None:
    # Arrange
    client = ScriptedS3Client()
    client.list_errors = ClientError({"Error": {"Code": "500"}}, "ListObjectsV2")

    # Act
    with pytest.raises(S3StorageError, match="Could not delete"):
        _storage(client).delete_prefix("processed/1/")

    # Assert
    # A listing failure must not leak botocore exceptions to callers.


def test_delete_prefix_handles_truncated_page_without_token() -> None:
    # Arrange
    client = ScriptedS3Client()
    client.pages = [
        {"Contents": [{"Key": "processed/1/a"}], "IsTruncated": True},
        {"Contents": [], "IsTruncated": False},
    ]

    # Act
    storage = _storage(client)
    storage.delete_prefix("processed/1/")

    # Assert
    assert client.deleted == ["processed/1/a"]
    assert len(client.list_calls) == 2


def test_get_configured_storage_returns_none_when_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    get_configured_s3_storage.cache_clear()
    monkeypatch.setattr(
        s3_module,
        "get_settings",
        lambda: SimpleNamespace(s3_enabled=False),
    )

    # Act
    storage = get_configured_s3_storage()

    # Assert
    assert storage is None
    get_configured_s3_storage.cache_clear()


def test_get_configured_storage_builds_client_when_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    get_configured_s3_storage.cache_clear()
    settings = SimpleNamespace(
        s3_enabled=True,
        s3_endpoint_url="http://seaweedfs:8333",
        s3_access_key="key",
        s3_secret_key="secret",
        s3_bucket="corporate-rag",
        s3_region="us-east-1",
    )
    monkeypatch.setattr(s3_module, "get_settings", lambda: settings)

    # Act
    storage = get_configured_s3_storage()

    # Assert
    assert storage is not None
    assert storage.bucket == "corporate-rag"
    assert storage._endpoint_url == "http://seaweedfs:8333"  # type: ignore[attr-defined]
    get_configured_s3_storage.cache_clear()
