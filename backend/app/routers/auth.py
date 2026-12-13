import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import get_current_user
from ..models import Invitation, Membership, User, Workspace
from ..schemas import LoginIn, MeUpdate, SignupIn, TokenOut, UserOut, WorkspaceBrief
from ..security import create_access_token, hash_password, random_token, verify_password
from ..services import platform

router = APIRouter(prefix="/api/auth", tags=["auth"])


def unique_slug(db: Session, name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "workspace"
    slug, n = base, 1
    while db.scalar(select(Workspace.id).where(Workspace.slug == slug)):
        n += 1
        slug = f"{base}-{n}"
    return slug


def create_workspace(db: Session, user: User, name: str, tz: str = "Africa/Lagos",
                     currency: str = "NGN") -> Workspace:
    ws = Workspace(name=name.strip() or "My business", slug=unique_slug(db, name), timezone=tz,
                   currency=currency, plan=platform.get(db, "default_plan"))
    db.add(ws)
    db.flush()
    db.add(Membership(user_id=user.id, workspace_id=ws.id, role="owner"))
    db.flush()
    return ws


def workspaces_of(db: Session, user: User) -> list[WorkspaceBrief]:
    rows = db.execute(select(Workspace, Membership.role).join(Membership, Membership.workspace_id == Workspace.id)
                      .where(Membership.user_id == user.id).order_by(Workspace.id)).all()
    return [WorkspaceBrief(id=w.id, name=w.name, slug=w.slug, role=r) for w, r in rows]


def token_response(db: Session, user: User) -> TokenOut:
    return TokenOut(access_token=create_access_token(user.id), user=UserOut.model_validate(user),
                    workspaces=workspaces_of(db, user))


@router.post("/signup", response_model=TokenOut)
def signup(data: SignupIn, db: Session = Depends(get_db)):
    first_user = not db.scalar(select(func.count(User.id)))
    invite = None
    if data.invite_token:
        invite = db.scalar(select(Invitation).where(Invitation.token == data.invite_token,
                                                    Invitation.accepted.is_(False)))
        if not invite:
            raise HTTPException(400, "This invite link is not valid any more")
    email = data.email.lower()
    admins = get_settings().admin_email_list
    rules = platform.get_all(db)
    if not first_user and not invite and email not in admins:
        if not rules["allow_signup"]:
            raise HTTPException(403, "Sign up is closed on this server. Ask an admin for an invite.")
        domains = [d.lower().lstrip("@") for d in rules["signup_domains"] if d]
        if domains and email.rsplit("@", 1)[-1] not in domains:
            raise HTTPException(403, "Sign up on this server is limited to some email addresses.")
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(400, "An account with this email already exists")
    make_admin = email in admins if admins else first_user
    user = User(email=email, name=data.name.strip(), password_hash=hash_password(data.password),
                is_superadmin=make_admin)
    db.add(user)
    db.flush()
    if invite:
        db.add(Membership(user_id=user.id, workspace_id=invite.workspace_id, role=invite.role))
        invite.accepted = True
    else:
        create_workspace(db, user, data.workspace_name)
    db.commit()
    return token_response(db, user)


@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if not user or not verify_password(data.password, user.password_hash) or not user.is_active:
        raise HTTPException(401, "Wrong email or password")
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    return token_response(db, user)


@router.get("/me", response_model=TokenOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return token_response(db, user)


@router.patch("/me", response_model=UserOut)
def update_me(data: MeUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if data.name is not None:
        user.name = data.name.strip()
    if data.new_password:
        if not data.current_password or not verify_password(data.current_password, user.password_hash):
            raise HTTPException(400, "Your current password is not right")
        user.password_hash = hash_password(data.new_password)
    db.commit()
    return user


@router.get("/invite/{token}")
def invite_info(token: str, db: Session = Depends(get_db)):
    inv = db.scalar(select(Invitation).where(Invitation.token == token, Invitation.accepted.is_(False)))
    if not inv:
        raise HTTPException(404, "This invite link is not valid any more")
    ws = db.get(Workspace, inv.workspace_id)
    return {"workspace": ws.name, "email": inv.email, "role": inv.role}


@router.post("/invite/{token}/accept", response_model=TokenOut)
def accept_invite(token: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    inv = db.scalar(select(Invitation).where(Invitation.token == token, Invitation.accepted.is_(False)))
    if not inv:
        raise HTTPException(404, "This invite link is not valid any more")
    exists = db.scalar(select(Membership).where(Membership.user_id == user.id,
                                                Membership.workspace_id == inv.workspace_id))
    if not exists:
        db.add(Membership(user_id=user.id, workspace_id=inv.workspace_id, role=inv.role))
    inv.accepted = True
    db.commit()
    return token_response(db, user)


__all__ = ["router", "create_workspace", "random_token"]
