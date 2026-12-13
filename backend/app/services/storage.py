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


def _s3_client():
    import boto3
    from botocore.config import Config

    s = get_settings()
    return boto3.client("s3", endpoint_url=s.s3_endpoint_url or None, aws_access_key_id=s.s3_access_key,
                        aws_secret_access_key=s.s3_secret_key, region_name=s.s3_region,
                        config=Config(s3={"addressing_style": s.s3_addressing_style or "auto"}))


def save(workspace_id: int, filename: str, content_type: str, data: bytes) -> tuple[str, str]:
    """Store bytes and return (storage_key, public_url)."""
    s = get_settings()
    key = _key(workspace_id, filename)
    if s.storage_backend == "s3":
        client = _s3_client()
        client.put_object(Bucket=s.s3_bucket, Key=key, Body=data, ContentType=content_type)
        return key, _public_url(key)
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
        _s3_client().delete_object(Bucket=s.s3_bucket, Key=storage_key)
        return
    p = s.media_path / storage_key
    if p.exists():
        p.unlink()


def direct_upload_enabled() -> bool:
    s = get_settings()
    return s.storage_backend == "s3" and bool(s.s3_bucket)


def _public_url(key: str) -> str:
    s = get_settings()
    base = s.s3_public_base_url.rstrip("/") or f"{s.s3_endpoint_url.rstrip('/')}/{s.s3_bucket}"
    return f"{base}/{key}"


def presign_upload(workspace_id: int, filename: str, content_type: str, expires: int = 900) -> dict:
    """A short-lived link the browser can PUT a file to, so big videos skip the server."""
    s = get_settings()
    key = _key(workspace_id, filename)
    url = _s3_client().generate_presigned_url(
        "put_object", Params={"Bucket": s.s3_bucket, "Key": key, "ContentType": content_type}, ExpiresIn=expires)
    return {"key": key, "upload_url": url, "public_url": _public_url(key), "content_type": content_type}


def uploaded_size(storage_key: str) -> int | None:
    """Size of a file the browser uploaded, or None if it is not there."""
    s = get_settings()
    try:
        head = _s3_client().head_object(Bucket=s.s3_bucket, Key=storage_key)
    except Exception:
        return None
    return int(head.get("ContentLength") or 0)
