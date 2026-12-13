"""Request and response shapes for the API."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ------------------------------------------------------------------ auth
class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=200)
    name: str = ""
    workspace_name: str = "My business"
    invite_token: str | None = None


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserOut(ORM):
    id: int
    email: str
    name: str
    is_superadmin: bool


class WorkspaceBrief(BaseModel):
    id: int
    name: str
    slug: str
    role: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
    workspaces: list[WorkspaceBrief]


class MeUpdate(BaseModel):
    name: str | None = None
    current_password: str | None = None
    new_password: str | None = Field(default=None, min_length=8)


# ------------------------------------------------------------------ workspace
class WorkspaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    timezone: str = "Africa/Lagos"
    currency: str = "NGN"


class WorkspaceOut(ORM):
    id: int
    name: str
    slug: str
    timezone: str
    currency: str
    require_approval: bool
    business_profile: str
    business_hours: dict
    created_at: datetime


class WorkspaceUpdate(BaseModel):
    name: str | None = None
    timezone: str | None = None
    currency: str | None = None
    require_approval: bool | None = None
    business_profile: str | None = None
    business_hours: dict[str, list[str]] | None = None


Role = Literal["owner", "admin", "editor", "viewer"]


class MemberOut(BaseModel):
    user_id: int
    email: str
    name: str
    role: str


class RoleUpdate(BaseModel):
    role: Role


class InviteIn(BaseModel):
    email: EmailStr
    role: Role = "editor"


class InviteOut(ORM):
    id: int
    email: str
    role: str
    token: str
    accepted: bool
    created_at: datetime
    link: str = ""


# ------------------------------------------------------------------ channels
class AccountOut(ORM):
    id: int
    provider: str
    external_id: str
    name: str
    handle: str
    avatar_url: str
    is_active: bool
    last_synced_at: datetime | None
    last_error: str
    token_expires_at: datetime | None
    created_at: datetime


class AccountUpdate(BaseModel):
    is_active: bool | None = None
    name: str | None = None


class ConnectIn(BaseModel):
    fields: dict[str, str] = {}


# ------------------------------------------------------------------ media
class MediaOut(ORM):
    id: int
    filename: str
    content_type: str
    size: int
    url: str
    alt_text: str
    kind: str
    created_at: datetime


# ------------------------------------------------------------------ posts
class TargetOut(ORM):
    id: int
    account_id: int
    custom_content: str | None
    status: str
    external_id: str
    url: str
    error: str
    attempts: int
    published_at: datetime | None
    metrics: dict


class PostOut(ORM):
    id: int
    content: str
    status: str
    scheduled_at: datetime | None
    published_at: datetime | None
    first_comment: str
    tags: list
    media_ids: list
    campaign: str
    track_links: bool
    created_by: int | None
    approved_by: int | None
    created_at: datetime
    targets: list[TargetOut]
    media: list[MediaOut] = []


class PostIn(BaseModel):
    content: str = ""
    account_ids: list[int] = []
    custom: dict[int, str] = {}
    media_ids: list[int] = []
    scheduled_at: datetime | None = None
    first_comment: str = ""
    tags: list[str] = []
    campaign: str = ""
    track_links: bool = True
    # draft: save only. schedule: publish at scheduled_at. now: publish right away.
    action: Literal["draft", "schedule", "now"] = "draft"


class ValidateOut(BaseModel):
    account_id: int
    provider: str
    ok: bool
    problem: str
    chars: int
    max_chars: int | None


# ------------------------------------------------------------------ inbox
class ReplyOut(ORM):
    id: int
    text: str
    source: str
    status: str
    error: str
    user_id: int | None
    rule_id: int | None
    sent_at: datetime | None
    created_at: datetime


class InboxItemOut(ORM):
    id: int
    account_id: int
    kind: str
    external_id: str
    thread_key: str
    target_id: int | None
    contact_id: int | None
    author_name: str
    author_handle: str
    text: str
    received_at: datetime
    status: str
    is_outgoing: bool
    sentiment: str
    intent: str
    assigned_to: int | None
    provider: str = ""
    account_name: str = ""
    pending_replies: list[ReplyOut] = []


class InboxDetail(BaseModel):
    item: InboxItemOut
    thread: list[InboxItemOut]
    replies: list[ReplyOut]
    contact: dict | None
    post: dict | None


class InboxUpdate(BaseModel):
    status: Literal["open", "replied", "closed", "spam"] | None = None
    assigned_to: int | None = None
    intent: str | None = None


class ReplyIn(BaseModel):
    text: str = ""
    saved_reply_id: int | None = None


class ApproveIn(BaseModel):
    text: str | None = None


# ------------------------------------------------------------------ replies and rules
class SavedReplyIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1)
    shortcut: str = ""
    tags: list[str] = []


class SavedReplyOut(ORM):
    id: int
    title: str
    body: str
    shortcut: str
    tags: list
    use_count: int


class RuleIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    enabled: bool = True
    priority: int = 100
    account_ids: list[int] = []
    kinds: list[Literal["comment", "message", "mention"]] = []
    match_type: Literal["any", "keyword_any", "keyword_all", "regex", "first_message"] = "keyword_any"
    keywords: list[str] = []
    pattern: str = ""
    when: Literal["always", "open_hours", "closed_hours"] = "always"
    action: Literal["saved_reply", "text", "ai"] = "text"
    saved_reply_id: int | None = None
    text: str = ""
    ai_mode: Literal["suggest", "auto"] = "suggest"
    cooldown_minutes: int = 60
    also_dm: bool = False
    dm_text: str = ""


class RuleOut(RuleIn, ORM):
    id: int
    hits: int


class RuleTestIn(BaseModel):
    text: str
    kind: Literal["comment", "message", "mention"] = "comment"
    account_id: int | None = None
    author_name: str = "Aisha Bello"


# ------------------------------------------------------------------ AI
class AISettingsIn(BaseModel):
    enabled: bool = False
    base_url: str = ""
    model: str = ""
    api_key: str | None = None  # None keeps the saved key, "" removes it
    tone: str = "friendly, short and clear"
    extra_instructions: str = ""
    max_reply_chars: int = 400
    escalate_intents: list[str] = ["complaint", "refund", "legal", "abuse"]


class AISettingsOut(BaseModel):
    enabled: bool
    base_url: str
    model: str
    has_key: bool
    tone: str
    extra_instructions: str
    max_reply_chars: int
    escalate_intents: list[str]
    server_default: bool


class GenerateIn(BaseModel):
    kind: Literal["hooks", "caption", "script", "hashtags", "ideas", "rewrite"] = "hooks"
    topic: str = Field(min_length=1, max_length=4000)
    platform: str = "general"


class ScoreIn(BaseModel):
    text: str
    platform: str = "general"


# ------------------------------------------------------------------ sales
class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    sku: str = ""
    description: str = ""
    price: float = 0
    currency: str = "NGN"
    stock: int | None = None
    image_url: str = ""
    active: bool = True


class ProductOut(ProductIn, ORM):
    id: int
    created_at: datetime


class ContactIn(BaseModel):
    name: str = ""
    handle: str = ""
    provider: str = ""
    phone: str = ""
    email: str = ""
    notes: str = ""
    tags: list[str] = []
    stage: Literal["lead", "customer", "vip", "blocked"] = "lead"


class ContactOut(ContactIn, ORM):
    id: int
    external_id: str
    last_seen_at: datetime | None
    created_at: datetime


class OrderItemIn(BaseModel):
    product_id: int | None = None
    name: str = ""
    quantity: int = 1
    unit_price: float | None = None


class OrderItemOut(ORM):
    id: int
    product_id: int | None
    name: str
    quantity: int
    unit_price: float


class OrderIn(BaseModel):
    customer_name: str = ""
    customer_phone: str = ""
    contact_id: int | None = None
    status: Literal["pending", "paid", "shipped", "delivered", "cancelled", "refunded"] = "pending"
    currency: str | None = None
    discount: float = 0
    shipping: float = 0
    items: list[OrderItemIn] = []
    source_provider: str = ""
    source_account_id: int | None = None
    source_post_id: int | None = None
    source_link_id: int | None = None
    source_inbox_item_id: int | None = None
    payment_method: str = ""
    payment_ref: str = ""
    notes: str = ""


class OrderOut(ORM):
    id: int
    number: str
    contact_id: int | None
    customer_name: str
    customer_phone: str
    status: str
    currency: str
    subtotal: float
    discount: float
    shipping: float
    total: float
    source_provider: str
    source_account_id: int | None
    source_post_id: int | None
    source_link_id: int | None
    source_inbox_item_id: int | None
    payment_method: str
    payment_ref: str
    notes: str
    paid_at: datetime | None
    created_at: datetime
    items: list[OrderItemOut]


class StatusIn(BaseModel):
    status: Literal["pending", "paid", "shipped", "delivered", "cancelled", "refunded"]


class LinkIn(BaseModel):
    destination: str = Field(min_length=3)
    title: str = ""
    slug: str | None = None
    post_id: int | None = None
    product_id: int | None = None
    utm_source: str = ""
    utm_medium: str = "social"
    utm_campaign: str = ""


class LinkOut(ORM):
    id: int
    slug: str
    destination: str
    title: str
    post_id: int | None
    product_id: int | None
    utm_source: str
    utm_medium: str
    utm_campaign: str
    clicks: int
    created_at: datetime
    short_url: str = ""


class Message(BaseModel):
    ok: bool = True
    detail: Any = None
