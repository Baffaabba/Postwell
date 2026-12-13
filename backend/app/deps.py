from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import Membership, User, Workspace
from .security import decode_access_token

bearer = HTTPBearer(auto_error=False)

ROLE_RANK = {"viewer": 0, "editor": 1, "admin": 2, "owner": 3}


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if not creds:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    user_id = decode_access_token(creds.credentials)
    user = db.get(User, user_id) if user_id else None
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please sign in again")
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
    x_workspace_id: int | None = Header(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceContext:
    if x_workspace_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Missing X-Workspace-Id header")
    m = db.scalar(
        select(Membership).where(Membership.user_id == user.id, Membership.workspace_id == x_workspace_id)
    )
    if not m and not user.is_superadmin:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    ws = db.get(Workspace, x_workspace_id)
    if not ws:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    return WorkspaceContext(user=user, workspace=ws, role=m.role if m else "owner", db=db)


def editor(ctx: WorkspaceContext = Depends(get_ws)) -> WorkspaceContext:
    ctx.require("editor")
    return ctx


def admin(ctx: WorkspaceContext = Depends(get_ws)) -> WorkspaceContext:
    ctx.require("admin")
    return ctx
