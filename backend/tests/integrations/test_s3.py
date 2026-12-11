"""Tests for the S3-compatible object storage adapter."""

import pytest
from botocore.exceptions import ClientError

from app.integrations.s3 import S3ObjectStorage, S3StorageError


class FakeBody:
    """Minimal streaming body returned by the fake S3 client."""

    def __init__(self, payload: bytes) -> None:
        self._payload = payload
        self.closed = False

    def read(self) -> bytes:
        return self._payload

    def close(self) -> None:
        self.closed = True


class FakeS3Client:
    """In-memory boto3 S3 client double."""

    def __init__(self) -> None:
        self.buckets: set[str] = set()
        self.objects: dict[str, bytes] = {}
        self.created_buckets: list[str] = []
        self.content_types: dict[str, str] = {}
        self.fail_on_put = False

    def head_bucket(self, Bucket: str) -> dict:
        if Bucket not in self.buckets:
            raise ClientError(
                {"Error": {"Code": "404", "Message": "Not Found"}},
                "HeadBucket",
            )
        return {}

    def create_bucket(self, Bucket: str) -> dict:
        self.buckets.add(Bucket)
        self.created_buckets.append(Bucket)
        return {}

    def put_object(self, Bucket: str, Key: str, Body: bytes, ContentType: str) -> dict:
        if self.fail_on_put:
            raise ClientError(
                {"Error": {"Code": "500", "Message": "InternalError"}},
                "PutObject",
            )
        self.objects[Key] = Body
        self.content_types[Key] = ContentType
        return {}

    def get_object(self, Bucket: str, Key: str) -> dict:
        if Key not in self.objects:
            raise ClientError(
                {"Error": {"Code": "NoSuchKey", "Message": "Not Found"}},
                "GetObject",
            )
        return {"Body": FakeBody(self.objects[Key])}

    def list_objects_v2(self, Bucket: str, Prefix: str, MaxKeys: int) -> dict:
        keys = [key for key in self.objects if key.startswith(Prefix)][:MaxKeys]
        return {
            "Contents": [{"Key": key} for key in keys],
            "IsTruncated": False,
        }

    def delete_objects(self, Bucket: str, Delete: dict) -> dict:
        for item in Delete["Objects"]:
            self.objects.pop(item["Key"], None)
        return {}


@pytest.fixture
def s3_client() -> FakeS3Client:
    return FakeS3Client()


@pytest.fixture
def s3_storage(s3_client: FakeS3Client) -> S3ObjectStorage:
    return S3ObjectStorage(
        endpoint_url="http://seaweedfs:8333",
        access_key="test-key",
        secret_key="test-secret",
        bucket="corporate-rag",
        client=s3_client,
    )


def test_ensure_bucket_creates_missing_bucket(
    s3_storage: S3ObjectStorage,
    s3_client: FakeS3Client,
) -> None:
    # Arrange: the bucket does not exist yet.
    assert s3_client.buckets == set()

    # Act
    s3_storage.ensure_bucket()

    # Assert
    assert "corporate-rag" in s3_client.buckets
    assert s3_client.created_buckets == ["corporate-rag"]


def test_ensure_bucket_is_idempotent(
    s3_storage: S3ObjectStorage,
    s3_client: FakeS3Client,
) -> None:
    # Arrange: the bucket already exists.
    s3_client.buckets.add("corporate-rag")

    # Act
    s3_storage.ensure_bucket()

    # Assert
    assert s3_client.created_buckets == []


def test_put_and_get_object_round_trip(
    s3_storage: S3ObjectStorage,
    s3_client: FakeS3Client,
) -> None:
    # Arrange
    content = b"knowledge document"
    key = "external/acme/hash_manual.pdf"

    # Act
    s3_storage.put_object(key, content, "application/pdf")
    loaded = s3_storage.get_object(key)

    # Assert
    assert loaded == content
    assert s3_client.content_types[key] == "application/pdf"


def test_delete_prefix_removes_only_matching_objects(
    s3_storage: S3ObjectStorage,
    s3_client: FakeS3Client,
) -> None:
    # Arrange
    s3_client.objects = {
        "processed/1/mineru.zip": b"one",
        "processed/1/markdown.md": b"two",
        "processed/10/mineru.zip": b"ten",
        "external/acme/a.pdf": b"pdf",
    }

    # Act
    s3_storage.delete_prefix("processed/1/")

    # Assert
    assert set(s3_client.objects) == {
        "processed/10/mineru.zip",
        "external/acme/a.pdf",
    }


@pytest.mark.parametrize("key", ["../secret", "", "/../secret"])
def test_invalid_object_key_is_rejected(s3_storage: S3ObjectStorage, key: str) -> None:
    # Arrange: invalid keys are supplied by the caller.

    # Act
    with pytest.raises(S3StorageError):
        s3_storage.put_object(key, b"data")

    # Assert
    # pytest.raises above is the check: unsafe keys must be rejected.


def test_put_failure_is_wrapped_in_storage_error(
    s3_storage: S3ObjectStorage,
    s3_client: FakeS3Client,
) -> None:
    # Arrange
    s3_client.fail_on_put = True

    # Act
    with pytest.raises(S3StorageError, match="Could not upload object"):
        s3_storage.put_object("external/acme/a.pdf", b"data")

    # Assert
    # pytest.raises above is the check: provider errors are wrapped safely.
