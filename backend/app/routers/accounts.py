import base64
import hashlib
import secrets
from datetime import timedelta
from urllib.parse import urlencode

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import SessionLocal, get_db
from ..deps import WorkspaceContext, admin, get_ws
from ..models import OAuthState, SocialAccount, utcnow
from ..providers import PROVIDERS, AccountInfo, ProviderError, get_provider
from ..schemas import AccountOut, AccountUpdate, ConnectIn
from ..security import encrypt_json
from ..services import automation, platform
from ..services.activity import log
from ..services.sync import sync_account

router = APIRouter(prefix="/api", tags=["channels"])


@router.get("/providers")
def providers():
    return [get_provider(k).describe() for k in PROVIDERS]


@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(ctx: WorkspaceContext = Depends(get_ws)):
    return ctx.db.scalars(select(SocialAccount).where(SocialAccount.workspace_id == ctx.id)
                          .order_by(SocialAccount.provider, SocialAccount.name)).all()


def save_accounts(db: Session, workspace_id: int, provider_key: str, infos: list[AccountInfo]) -> list[SocialAccount]:
    out = []
    for info in infos:
        acc = db.scalar(select(SocialAccount).where(SocialAccount.workspace_id == workspace_id,
                                                    SocialAccount.provider == provider_key,
                                                    SocialAccount.external_id == info.external_id))
        if not acc:
            limit = platform.get(db, "max_channels_per_workspace")
            count = db.scalar(select(func.count(SocialAccount.id)).where(SocialAccount.workspace_id == workspace_id))
            if limit and count >= limit:
                raise HTTPException(403, f"This workspace can connect up to {limit} channels. Ask the platform admin for more.")
            acc = SocialAccount(workspace_id=workspace_id, provider=provider_key, external_id=info.external_id)
            db.add(acc)
        acc.name, acc.handle, acc.avatar_url = info.name, info.handle, info.avatar_url
        acc.credentials_enc = encrypt_json(info.credentials)
        acc.token_expires_at = info.token_expires_at
        acc.is_active, acc.last_error = True, ""
        out.append(acc)
    db.flush()
    return out


@router.post("/accounts/connect/{provider_key}", response_model=list[AccountOut])
def connect(provider_key: str, data: ConnectIn, ctx: WorkspaceContext = Depends(admin)):
    try:
        provider = get_provider(provider_key)
        infos = provider.connect(data.fields)
    except ProviderError as exc:
        raise HTTPException(400, str(exc))
    accounts = save_accounts(ctx.db, ctx.id, provider_key, infos)
    log(ctx.db, ctx.id, ctx.user.id, "channel.connect", f"{provider_key}: {', '.join(a.name for a in accounts)}")
    ctx.db.commit()
    return accounts


def _pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


@router.post("/oauth/{provider_key}/start")
def oauth_start(provider_key: str, ctx: WorkspaceContext = Depends(admin)):
    try:
        provider = get_provider(provider_key)
    except ProviderError as exc:
        raise HTTPException(404, str(exc))
    if provider.auth != "oauth":
        raise HTTPException(400, f"{provider.name} connects with a form, not a sign-in link")
    if not provider.is_configured():
        raise HTTPException(400, f"{provider.name} is not set up on this server yet. Add "
                                 f"{', '.join(f.upper() for f in provider.required_settings)} to the server settings.")
    # Old unused states are cleaned up here.
    for old in ctx.db.scalars(select(OAuthState).where(OAuthState.created_at < utcnow() - timedelta(hours=1))):
        ctx.db.delete(old)
    verifier, challenge = _pkce()
    state = secrets.token_urlsafe(32)
    ctx.db.add(OAuthState(state=state, workspace_id=ctx.id, user_id=ctx.user.id, provider=provider_key,
                          code_verifier=verifier))
    ctx.db.commit()
    return {"url": provider.authorize_url(state, challenge), "redirect_uri": provider.redirect_uri}


@router.get("/oauth/{provider_key}/callback")
def oauth_callback(provider_key: str, code: str = "", state: str = "", error: str = "",
                   error_description: str = "", db: Session = Depends(get_db)):
    back = f"{get_settings().app_url}/channels"
    row = db.scalar(select(OAuthState).where(OAuthState.state == state, OAuthState.provider == provider_key))
    if error or not code or not row:
        msg = error_description or error or "The sign-in link expired. Please try again."
        return RedirectResponse(f"{back}?{urlencode({'error': msg})}")
    if row.created_at < utcnow() - timedelta(hours=1):
        db.delete(row)
        db.commit()
        return RedirectResponse(f"{back}?{urlencode({'error': 'The sign-in link expired. Please try again.'})}")
    try:
        infos = get_provider(provider_key).exchange_code(code, row.code_verifier)
        accounts = save_accounts(db, row.workspace_id, provider_key, infos)
        log(db, row.workspace_id, row.user_id, "channel.connect",
            f"{provider_key}: {', '.join(a.name for a in accounts)}")
        db.delete(row)
        db.commit()
    except ProviderError as exc:
        db.rollback()
        return RedirectResponse(f"{back}?{urlencode({'error': str(exc)})}")
    return RedirectResponse(f"{back}?{urlencode({'connected': len(accounts), 'provider': provider_key})}")


def _account(ctx: WorkspaceContext, account_id: int) -> SocialAccount:
    acc = ctx.db.get(SocialAccount, account_id)
    if not acc or acc.workspace_id != ctx.id:
        raise HTTPException(404, "Channel not found")
    return acc


@router.patch("/accounts/{account_id}", response_model=AccountOut)
def update_account(account_id: int, data: AccountUpdate, ctx: WorkspaceContext = Depends(admin)):
    acc = _account(ctx, account_id)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(acc, k, v)
    ctx.db.commit()
    return acc


@router.delete("/accounts/{account_id}")
def delete_account(account_id: int, ctx: WorkspaceContext = Depends(admin)):
    acc = _account(ctx, account_id)
    log(ctx.db, ctx.id, ctx.user.id, "channel.remove", f"{acc.provider}: {acc.name}")
    ctx.db.delete(acc)
    ctx.db.commit()
    return {"ok": True}


def _sync_job(account_id: int) -> None:
    db = SessionLocal()
    try:
        acc = db.get(SocialAccount, account_id)
        if acc:
            automation.process_new(db, sync_account(db, acc))
    finally:
        db.close()


@router.post("/accounts/{account_id}/sync")
def sync_now(account_id: int, background: BackgroundTasks, ctx: WorkspaceContext = Depends(get_ws)):
    _account(ctx, account_id)
    background.add_task(_sync_job, account_id)
    return {"ok": True, "detail": "Checking for new comments, messages and numbers"}
