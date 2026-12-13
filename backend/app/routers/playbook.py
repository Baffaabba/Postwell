import httpx
from fastapi import APIRouter, Depends, HTTPException

from ..config import get_settings
from ..deps import WorkspaceContext, get_ws
from ..models import Media
from ..playbook import guide, score_hook
from ..schemas import ScoreIn

router = APIRouter(prefix="/api/playbook", tags=["playbook"])


@router.get("")
def get_guide():
    return guide()


@router.post("/score")
def score(data: ScoreIn):
    return score_hook(data.text, data.platform)


@router.get("/neuro/status")
def neuro_status():
    url = get_settings().neuro_scorer_url
    if not url:
        return {"enabled": False}
    try:
        r = httpx.get(f"{url.rstrip('/')}/health", timeout=5)
        return {"enabled": True, "ready": r.status_code == 200, **(r.json() if r.status_code == 200 else {})}
    except httpx.HTTPError:
        return {"enabled": True, "ready": False}


@router.post("/neuro/{media_id}")
def neuro_check(media_id: int, ctx: WorkspaceContext = Depends(get_ws)):
    """Send a video to the optional brain response service and get its attention curve back."""
    url = get_settings().neuro_scorer_url
    if not url:
        raise HTTPException(400, "The brain response check is not set up on this server (NEURO_SCORER_URL).")
    m = ctx.db.get(Media, media_id)
    if not m or m.workspace_id != ctx.id:
        raise HTTPException(404, "File not found")
    if m.kind != "video":
        raise HTTPException(400, "Pick a video")
    from ..services.storage import local_path

    path = local_path(m.storage_key)
    try:
        if path:
            with open(path, "rb") as fh:
                r = httpx.post(f"{url.rstrip('/')}/score-file", files={"file": (m.filename, fh, m.content_type)},
                               timeout=900)
        else:
            r = httpx.post(f"{url.rstrip('/')}/score", json={"video_url": m.url}, timeout=900)
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"The brain response service could not be reached: {exc}")
    if r.status_code >= 400:
        raise HTTPException(502, f"The brain response service said: {r.text[:300]}")
    return r.json()
