from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import ApiKey, Membership, User, Workspace
from .security import decode_access_token
from .services import platform

bearer = HTTPBearer(auto_error=False)

ROLE_RANK = {"viewer": 0, "editor": 1, "admin": 2, "owner": 3}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if not creds:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    token = creds.credentials
    key: ApiKey | None = None
    if token.startswith(platform.KEY_PREFIX):
        key = platform.find_key(db, token)
        if not key:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "This access key is not valid, expired or revoked")
        user = key.user
        if request.method not in SAFE_METHODS and "write" not in key.scopes:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This access key can only read")
        if request.headers.get("x-postwell-via") == "mcp":
            request.state.via = "mcp"
        key.last_used_at = datetime.now(timezone.utc)
        key.last_used_via = getattr(request.state, "via", "") or "api_key"
        db.commit()
    else:
        user_id = decode_access_token(token)
        user = db.get(User, user_id) if user_id else None
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please sign in again")
    request.state.api_key = key
    request.state.user = user
    if request.method not in SAFE_METHODS and not user.is_superadmin and platform.get(db, "maintenance_mode"):
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, platform.get(db, "maintenance_message"))
    return user


def via_of(request: Request) -> str:
    if getattr(request.state, "via", ""):
        return request.state.via
    return "api_key" if getattr(request.state, "api_key", None) else "web"


def superadmin(request: Request, user: User = Depends(get_current_user)) -> User:
    if not user.is_superadmin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only platform admins can do this")
    key = getattr(request.state, "api_key", None)
    if key is not None and "admin" not in key.scopes:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This access key has no admin scope")
    return user


@dataclass
class WorkspaceContext:
    user: User
    workspace: Workspace
    role: str
    db: Session

    @property
    def id(self) -> int:
        return self.workspace.id

    def require(self, role: str) -> None:
        if ROLE_RANK.get(self.role, -1) < ROLE_RANK[role]:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"This needs the {role} role or higher")


def get_ws(
    request: Request,
    x_workspace_id: int | None = Header(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceContext:
    if x_workspace_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Missing X-Workspace-Id header")
    key = getattr(request.state, "api_key", None)
    if key is not None and key.workspace_id and key.workspace_id != x_workspace_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This access key is limited to another workspace")
    m = db.scalar(
        select(Membership).where(Membership.user_id == user.id, Membership.workspace_id == x_workspace_id)
    )
    if not m and not user.is_superadmin:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    ws = db.get(Workspace, x_workspace_id)
    if not ws:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    if ws.is_suspended and not user.is_superadmin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This workspace is suspended. Contact the platform admin.")
    return WorkspaceContext(user=user, workspace=ws, role=m.role if m else "owner", db=db)


def editor(ctx: WorkspaceContext = Depends(get_ws)) -> WorkspaceContext:
    ctx.require("editor")
    return ctx


def admin(ctx: WorkspaceContext = Depends(get_ws)) -> WorkspaceContext:
    ctx.require("admin")
    return ctx
