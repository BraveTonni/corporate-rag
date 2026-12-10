"""S3-compatible object storage used as durable knowledge artifact storage."""

# boto3 is untyped; dynamic client payloads are validated at the boundaries.
# pyright: reportUnknownArgumentType=false, reportUnknownMemberType=false, reportUnknownVariableType=false

from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import get_settings

BUCKET_NOT_FOUND_CODES = frozenset({"404", "NoSuchBucket", "NotFound"})


class S3StorageError(Exception):
    """Raised when object storage cannot complete an operation."""


class S3ObjectStorage:
    """Thin synchronous wrapper around boto3 with SeaweedFS-friendly defaults."""

    def __init__(
        self,
        endpoint_url: str,
        access_key: str,
        secret_key: str,
        bucket: str,
        region: str = "us-east-1",
        client: Any | None = None,
    ) -> None:
        self._endpoint_url = endpoint_url.rstrip("/")
        self._access_key = access_key
        self._secret_key = secret_key
        self._bucket = bucket
        self._region = region
        self._client = client

    @property
    def bucket(self) -> str:
        """Bucket used for knowledge artifacts."""
        return self._bucket

    def _get_client(self) -> Any:
        if self._client is None:
            self._client = boto3.client(
                "s3",
                endpoint_url=self._endpoint_url,
                aws_access_key_id=self._access_key,
                aws_secret_access_key=self._secret_key,
                region_name=self._region,
                config=Config(
                    signature_version="s3v4",
                    s3={"addressing_style": "path"},
                    retries={"max_attempts": 3, "mode": "standard"},
                ),
            )
        return self._client

    def ensure_bucket(self) -> None:
        """Create the bucket if it does not exist yet."""
        client = self._get_client()
        try:
            client.head_bucket(Bucket=self._bucket)
            return
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code not in BUCKET_NOT_FOUND_CODES:
                raise S3StorageError("Object storage bucket is unavailable") from exc
        except BotoCoreError as exc:
            raise S3StorageError("Object storage is unavailable") from exc

        try:
            client.create_bucket(Bucket=self._bucket)
        except (BotoCoreError, ClientError) as exc:
            raise S3StorageError("Could not create object storage bucket") from exc

    def put_object(
        self,
        key: str,
        body: bytes,
        content_type: str = "application/octet-stream",
    ) -> None:
        """Upload bytes under a safe object key."""
        safe_key = _safe_key(key)
        try:
            self._get_client().put_object(
                Bucket=self._bucket,
                Key=safe_key,
                Body=body,
                ContentType=content_type,
            )
        except (BotoCoreError, ClientError) as exc:
            raise S3StorageError("Could not upload object") from exc

    def get_object(self, key: str) -> bytes:
        """Download one object by key."""
        safe_key = _safe_key(key)
        try:
            response = self._get_client().get_object(Bucket=self._bucket, Key=safe_key)
            body = response["Body"]
            try:
                return body.read()
            finally:
                body.close()
        except (BotoCoreError, ClientError, KeyError) as exc:
            raise S3StorageError("Could not download object") from exc

    def delete_prefix(self, prefix: str) -> None:
        """Delete all objects under a prefix (best effort for a document)."""
        safe_prefix = _safe_key(prefix)
        client = self._get_client()
        continuation_token: str | None = None
        try:
            while True:
                kwargs: dict[str, Any] = {
                    "Bucket": self._bucket,
                    "Prefix": safe_prefix,
                    "MaxKeys": 1000,
                }
                if continuation_token:
                    kwargs["ContinuationToken"] = continuation_token
                response = client.list_objects_v2(**kwargs)
                objects = [{"Key": item["Key"]} for item in response.get("Contents", [])]
                if objects:
                    client.delete_objects(
                        Bucket=self._bucket,
                        Delete={"Objects": objects, "Quiet": True},
                    )
                if not response.get("IsTruncated"):
                    break
                continuation_token = response.get("NextContinuationToken")
        except (BotoCoreError, ClientError, KeyError) as exc:
            raise S3StorageError("Could not delete objects") from exc


def _safe_key(key: str) -> str:
    value = str(key or "").strip().lstrip("/")
    if not value or ".." in value.split("/"):
        raise S3StorageError("Object key is invalid")
    return value


@lru_cache(maxsize=1)
def get_configured_s3_storage() -> S3ObjectStorage | None:
    """Build the configured S3 storage once, or return None when disabled."""
    settings = get_settings()
    if not settings.s3_enabled:
        return None
    return S3ObjectStorage(
        endpoint_url=settings.s3_endpoint_url or "",
        access_key=settings.s3_access_key or "",
        secret_key=settings.s3_secret_key or "",
        bucket=settings.s3_bucket,
        region=settings.s3_region,
    )
