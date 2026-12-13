"""Save uploaded files on local disk or in an S3 compatible bucket."""
from __future__ import annotations

import mimetypes
import uuid
from datetime import datetime
from pathlib import Path

from ..config import get_settings

ALLOWED_PREFIXES = ("image/", "video/")


def _key(workspace_id: int, filename: str) -> str:
    ext = Path(filename).suffix.lower()[:10] or mimetypes.guess_extension("application/octet-stream") or ""
    return f"ws{workspace_id}/{datetime.utcnow():%Y/%m}/{uuid.uuid4().hex}{ext}"


def save(workspace_id: int, filename: str, content_type: str, data: bytes) -> tuple[str, str]:
    """Store bytes and return (storage_key, public_url)."""
    s = get_settings()
    key = _key(workspace_id, filename)
    if s.storage_backend == "s3":
        import boto3

        client = boto3.client("s3", endpoint_url=s.s3_endpoint_url or None, aws_access_key_id=s.s3_access_key,
                              aws_secret_access_key=s.s3_secret_key, region_name=s.s3_region)
        client.put_object(Bucket=s.s3_bucket, Key=key, Body=data, ContentType=content_type)
        base = s.s3_public_base_url.rstrip("/") or f"{s.s3_endpoint_url.rstrip('/')}/{s.s3_bucket}"
        return key, f"{base}/{key}"
    path = s.media_path / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return key, f"{s.base_url}/media/{key}"


def local_path(storage_key: str) -> str | None:
    s = get_settings()
    if s.storage_backend == "s3":
        return None
    p = s.media_path / storage_key
    return str(p) if p.exists() else None


def delete(storage_key: str) -> None:
    s = get_settings()
    if s.storage_backend == "s3":
        import boto3

        boto3.client("s3", endpoint_url=s.s3_endpoint_url or None, aws_access_key_id=s.s3_access_key,
                     aws_secret_access_key=s.s3_secret_key, region_name=s.s3_region
                     ).delete_object(Bucket=s.s3_bucket, Key=storage_key)
        return
    p = s.media_path / storage_key
    if p.exists():
        p.unlink()
