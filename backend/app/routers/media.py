from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select

from ..config import get_settings
from ..deps import WorkspaceContext, editor, get_ws
from ..models import Media
from ..schemas import MediaOut
from ..services import storage

router = APIRouter(prefix="/api/media", tags=["media"])


@router.get("", response_model=list[MediaOut])
def list_media(limit: int = 100, ctx: WorkspaceContext = Depends(get_ws)):
    return ctx.db.scalars(select(Media).where(Media.workspace_id == ctx.id).order_by(Media.id.desc())
                          .limit(min(limit, 500))).all()


@router.post("", response_model=MediaOut)
async def upload(file: UploadFile = File(...), alt_text: str = Form(""), ctx: WorkspaceContext = Depends(editor)):
    ctype = file.content_type or "application/octet-stream"
    if not ctype.startswith(storage.ALLOWED_PREFIXES):
        raise HTTPException(400, "Only photos and videos can be uploaded")
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(400, f"File is larger than {get_settings().max_upload_mb} MB")
    key, url = storage.save(ctx.id, file.filename or "upload", ctype, data)
    m = Media(workspace_id=ctx.id, filename=(file.filename or "upload")[:255], content_type=ctype, size=len(data),
              storage_key=key, url=url, alt_text=alt_text)
    ctx.db.add(m)
    ctx.db.commit()
    return m


class UploadStart(BaseModel):
    filename: str
    content_type: str
    size: int = 0


class UploadDone(BaseModel):
    key: str
    filename: str
    content_type: str
    alt_text: str = ""


def _check_type_and_size(ctype: str, size: int) -> None:
    if not ctype.startswith(storage.ALLOWED_PREFIXES):
        raise HTTPException(400, "Only photos and videos can be uploaded")
    if size > get_settings().max_upload_mb * 1024 * 1024:
        raise HTTPException(400, f"File is larger than {get_settings().max_upload_mb} MB")


@router.post("/upload-url")
def upload_url(body: UploadStart, ctx: WorkspaceContext = Depends(editor)):
    """Step 1 of a direct upload: get a link to send the file straight to storage."""
    if not storage.direct_upload_enabled():
        raise HTTPException(400, "Direct upload needs S3 storage")
    _check_type_and_size(body.content_type, body.size)
    return storage.presign_upload(ctx.id, body.filename or "upload", body.content_type)


@router.post("/complete", response_model=MediaOut)
def complete_upload(body: UploadDone, ctx: WorkspaceContext = Depends(editor)):
    """Step 2 of a direct upload: save the file in the library once it is in storage."""
    if not storage.direct_upload_enabled():
        raise HTTPException(400, "Direct upload needs S3 storage")
    if not body.key.startswith(f"ws{ctx.id}/"):
        raise HTTPException(403, "That file belongs to another workspace")
    _check_type_and_size(body.content_type, 0)
    size = storage.uploaded_size(body.key)
    if size is None:
        raise HTTPException(400, "The file did not reach storage. Try again.")
    try:
        _check_type_and_size(body.content_type, size)
    except HTTPException:
        storage.delete(body.key)
        raise
    m = Media(workspace_id=ctx.id, filename=(body.filename or "upload")[:255], content_type=body.content_type,
              size=size, storage_key=body.key, url=storage._public_url(body.key), alt_text=body.alt_text)
    ctx.db.add(m)
    ctx.db.commit()
    return m


@router.patch("/{media_id}", response_model=MediaOut)
def update_media(media_id: int, alt_text: str = Form(""), ctx: WorkspaceContext = Depends(editor)):
    m = ctx.db.get(Media, media_id)
    if not m or m.workspace_id != ctx.id:
        raise HTTPException(404, "File not found")
    m.alt_text = alt_text
    ctx.db.commit()
    return m


@router.delete("/{media_id}")
def delete_media(media_id: int, ctx: WorkspaceContext = Depends(editor)):
    m = ctx.db.get(Media, media_id)
    if not m or m.workspace_id != ctx.id:
        raise HTTPException(404, "File not found")
    storage.delete(m.storage_key)
    ctx.db.delete(m)
    ctx.db.commit()
    return {"ok": True}
