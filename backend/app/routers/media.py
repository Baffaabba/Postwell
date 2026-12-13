from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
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
