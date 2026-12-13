from fastapi import APIRouter, Depends, HTTPException

from ..config import get_settings
from ..deps import WorkspaceContext, admin, get_ws
from ..schemas import AISettingsIn, AISettingsOut, GenerateIn
from ..security import decrypt_str, encrypt_str
from ..services import ai

router = APIRouter(prefix="/api/ai", tags=["ai"])


def _out(row) -> AISettingsOut:
    s = get_settings()
    return AISettingsOut(enabled=row.enabled, base_url=row.base_url, model=row.model,
                         has_key=bool(decrypt_str(row.api_key_enc)), tone=row.tone,
                         extra_instructions=row.extra_instructions, max_reply_chars=row.max_reply_chars,
                         escalate_intents=list(row.escalate_intents or []),
                         server_default=bool(s.ai_base_url and s.ai_model))


@router.get("/settings", response_model=AISettingsOut)
def get_ai(ctx: WorkspaceContext = Depends(get_ws)):
    row = ai.get_ai_settings(ctx.db, ctx.id)
    ctx.db.commit()
    return _out(row)


@router.put("/settings", response_model=AISettingsOut)
def put_ai(data: AISettingsIn, ctx: WorkspaceContext = Depends(admin)):
    row = ai.get_ai_settings(ctx.db, ctx.id)
    values = data.model_dump()
    key = values.pop("api_key")
    for k, v in values.items():
        setattr(row, k, v)
    if key is not None:
        row.api_key_enc = encrypt_str(key) if key else ""
    row.base_url = row.base_url.strip().rstrip("/")
    ctx.db.commit()
    return _out(row)


@router.post("/test")
def test_ai(ctx: WorkspaceContext = Depends(get_ws)):
    cfg = ai.config_for(ctx.db, ctx.id)
    try:
        answer = ai.test_connection(cfg)
    except ai.AIError as exc:
        raise HTTPException(400, str(exc))
    return {"ok": True, "answer": answer, "model": cfg.model}


@router.post("/generate")
def generate(data: GenerateIn, ctx: WorkspaceContext = Depends(get_ws)):
    try:
        return ai.generate(ctx.db, ctx.workspace, data.kind, data.topic, data.platform)
    except ai.AIError as exc:
        raise HTTPException(400, str(exc))
