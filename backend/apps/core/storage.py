"""Private object-storage client. Binaries stay out of database columns."""

from __future__ import annotations

import contextlib
import hashlib
import logging
from collections.abc import Iterator
from dataclasses import dataclass
from typing import BinaryIO

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError
from django.conf import settings

logger = logging.getLogger("ilmdas.storage")


class ObjectStorageError(RuntimeError):
    pass


class ObjectStorageConflictError(ObjectStorageError):
    pass


@dataclass(frozen=True)
class StoredObject:
    reference: str
    checksum_sha256: str
    object_key: str


@dataclass(frozen=True)
class StoredFile:
    """A streamed upload: where it went, its SHA-256 and its size in bytes."""

    object_key: str
    checksum_sha256: str
    size: int


CHUNK_SIZE = 64 * 1024


class BodyStream:
    """An S3 body as an iterable of chunks with ``close()``.

    Django calls ``close()`` on streamed content when the response ends, even if it was
    never read (a HEAD request, or a client that went away first), so the pooled S3
    connection is always released. A plain generator would only close once started.
    """

    def __init__(self, body) -> None:
        self._body = body

    def __iter__(self) -> Iterator[bytes]:
        try:
            yield from self._body.iter_chunks(CHUNK_SIZE)
        except Exception as exc:
            logger.error("S3 stream failed: %s", exc)
            raise ObjectStorageError(f"Could not read object: {exc}") from exc
        finally:
            self.close()

    def close(self) -> None:
        self._body.close()


class ObjectStorage:
    def __init__(self, client=None, bucket: str | None = None):
        self.client = client
        self.bucket = settings.S3_BUCKET_NAME if bucket is None else bucket

    def _client(self):
        if self.client is not None:
            return self.client
        if not settings.S3_ENDPOINT_URL or not self.bucket:
            raise ObjectStorageError("Object storage is not configured")
        return boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL,
            aws_access_key_id=settings.S3_ACCESS_KEY_ID,
            aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY,
            region_name=settings.S3_REGION,
            config=Config(signature_version="s3v4"),
        )

    def exists(self, object_key: str) -> bool:
        if not object_key:
            return False
        try:
            client = self._client()
        except ObjectStorageError:
            return False
        if not hasattr(client, "head_object"):
            return False
        try:
            client.head_object(Bucket=self.bucket, Key=object_key)
            return True
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in ("404", "NoSuchKey", "NotFound"):
                return False
            logger.error("S3 head_object failed unexpectedly for key %s: %s", object_key, exc)
            raise ObjectStorageError(f"Storage existence check failed: {exc}") from exc
        except Exception as exc:
            if isinstance(exc, ObjectStorageError):
                raise
            logger.error("Unexpected error checking storage key %s: %s", object_key, exc)
            raise ObjectStorageError(f"Storage existence check failed: {exc}") from exc

    def delete(self, object_key: str) -> None:
        if not object_key:
            return
        try:
            client = self._client()
        except ObjectStorageError as exc:
            logger.warning("Could not obtain S3 client to delete %s: %s", object_key, exc)
            return
        if hasattr(client, "delete_object"):
            try:
                client.delete_object(Bucket=self.bucket, Key=object_key)
            except Exception as exc:
                logger.warning(
                    "Failed to delete storage object '%s' during cleanup: %s",
                    object_key,
                    exc,
                )

    @staticmethod
    def _is_precondition_error(exc: Exception) -> bool:
        if not isinstance(exc, ClientError):
            return False
        response = exc.response or {}
        code = str(response.get("Error", {}).get("Code", ""))
        status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        return code in ("PreconditionFailed", "412", "ConditionalRequestConflict") or status in (
            409,
            412,
        )

    def put_private(
        self, object_key: str, body: bytes, content_type: str = "application/octet-stream"
    ) -> StoredObject:
        """Store a new private object, refusing to overwrite an existing key.

        The conditional write (``IfNoneMatch='*'``) is enforced by object storage, so
        two concurrent uploads cannot both pass an exists-then-write check.
        """
        checksum = hashlib.sha256(body).hexdigest()
        try:
            self._client().put_object(
                Bucket=self.bucket,
                Key=object_key,
                Body=body,
                ContentType=content_type,
                ACL="private",
                IfNoneMatch="*",
            )
        except Exception as exc:
            if self._is_precondition_error(exc):
                raise ObjectStorageConflictError(
                    f"Object with key '{object_key}' already exists in storage."
                ) from exc
            if isinstance(exc, ObjectStorageError):
                raise
            raise ObjectStorageError(f"Could not store object: {exc}") from exc
        return StoredObject(
            reference=f"s3://{self.bucket}/{object_key}",
            checksum_sha256=checksum,
            object_key=object_key,
        )

    def put_private_stream(
        self, object_key: str, fileobj: BinaryIO, content_type: str = "application/octet-stream"
    ) -> StoredFile:
        """Store a file without loading it into memory, with its SHA-256 and size.

        ``fileobj`` must be seekable (Django spools large uploads to a temporary file).
        It is read once for the checksum and once for the (multipart) upload.
        """
        digest = hashlib.sha256()
        size = 0
        fileobj.seek(0)
        for chunk in iter(lambda: fileobj.read(CHUNK_SIZE), b""):
            digest.update(chunk)
            size += len(chunk)
        fileobj.seek(0)
        try:
            self._client().put_object(
                Bucket=self.bucket,
                Key=object_key,
                Body=fileobj,
                ContentLength=size,
                ContentType=content_type,
                ACL="private",
                IfNoneMatch="*",
            )
        except ObjectStorageError:
            raise
        except Exception as exc:
            if self._is_precondition_error(exc):
                raise ObjectStorageConflictError(
                    f"Object with key '{object_key}' already exists in storage."
                ) from exc
            logger.error("S3 upload failed for key %s: %s", object_key, exc)
            raise ObjectStorageError(f"Could not store object: {exc}") from exc
        finally:
            with contextlib.suppress(Exception):
                fileobj.close()
        return StoredFile(object_key=object_key, checksum_sha256=digest.hexdigest(), size=size)

    def open_private_range(
        self, object_key: str, start: int | None = None, end: int | None = None
    ) -> BodyStream:
        """Stream a private object, or the inclusive byte range ``start``..``end`` of it.

        The caller validates the range against the stored size first. Chunks are
        yielded as they arrive, so a large video is never held in memory.
        """
        client = self._client()
        kwargs: dict[str, str] = {"Bucket": self.bucket, "Key": object_key}
        if start is not None:
            kwargs["Range"] = f"bytes={start}-{'' if end is None else end}"
        try:
            body = client.get_object(**kwargs)["Body"]
        except Exception as exc:
            logger.error("S3 get_object failed for key %s: %s", object_key, exc)
            raise ObjectStorageError(f"Could not read object: {exc}") from exc
        return BodyStream(body)

    def checksum_private(self, object_key: str) -> tuple[str, int]:
        """The stored object's SHA-256 and size, read in chunks (fixity checks)."""
        digest = hashlib.sha256()
        size = 0
        for chunk in self.open_private_range(object_key):
            digest.update(chunk)
            size += len(chunk)
        return digest.hexdigest(), size

    def get_private(self, object_key: str) -> bytes:
        """Read a private object's bytes. Any failure is an ``ObjectStorageError``."""
        client = self._client()
        try:
            response = client.get_object(Bucket=self.bucket, Key=object_key)
            return response["Body"].read()
        except Exception as exc:
            logger.error("S3 get_object failed for key %s: %s", object_key, exc)
            raise ObjectStorageError(f"Could not read object: {exc}") from exc

    def generate_presigned_upload(
        self,
        object_key: str,
        content_type: str = "application/octet-stream",
        max_size: int = 10 * 1024 * 1024,
        expires_in: int = 300,
    ) -> dict:
        """Generate presigned upload parameters enforcing content-type and size limits."""
        client = self._client()
        if hasattr(client, "generate_presigned_post"):
            with contextlib.suppress(Exception):
                post = client.generate_presigned_post(
                    Bucket=self.bucket,
                    Key=object_key,
                    Fields={"Content-Type": content_type, "acl": "private"},
                    Conditions=[
                        {"Content-Type": content_type},
                        {"acl": "private"},
                        ["content-length-range", 1, max_size],
                    ],
                    ExpiresIn=expires_in,
                )
                return {
                    "objectKey": object_key,
                    "url": post["url"],
                    "fields": post["fields"],
                    "expiresIn": expires_in,
                }
        endpoint = (
            settings.S3_ENDPOINT_URL.rstrip("/")
            if settings.S3_ENDPOINT_URL
            else "https://s3.amazonaws.com"
        )
        return {
            "objectKey": object_key,
            "url": f"{endpoint}/{self.bucket}/{object_key}",
            "fields": {"Content-Type": content_type, "key": object_key},
            "expiresIn": expires_in,
        }

    def health(self) -> dict:
        if not settings.S3_ENDPOINT_URL or not self.bucket:
            return {"ok": False, "detail": "not configured"}
        try:
            self._client().head_bucket(Bucket=self.bucket)
        except Exception:
            return {"ok": False, "detail": "unreachable"}
        return {"ok": True, "detail": "reachable"}
