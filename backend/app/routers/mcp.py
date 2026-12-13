"""MCP server, so an AI assistant can help run Postwell.

It speaks the Model Context Protocol (JSON-RPC over HTTP POST). Every tool calls Postwell's own REST API
with the access key that made the request, so an assistant can never do more than that key allows.

Connect with either:
  POST /mcp         with the header  Authorization: Bearer pw_...
  POST /mcp/pw_...  for apps that only take a URL (keep this URL secret, it holds the key)
"""
from __future__ import annotations

import json
from typing import Any

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from .. import __version__
from ..db import SessionLocal
from ..services import platform

router = APIRouter(tags=["mcp"])

PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
INSTRUCTIONS = (
    "Postwell is a social media manager. Most tools need a workspace_id: call list_workspaces first. "
    "Tools starting with admin_ need a platform admin key with the admin scope. "
    "Posting, replying and changing settings act on real accounts, so confirm with the person before doing them. "
    "Use list_endpoints and api_request for anything the named tools don't cover."
)


def _schema(props: dict | None = None, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props or {}, "required": required or []}


WS = {"workspace_id": {"type": "integer", "description": "Workspace id from list_workspaces"}}
INT = {"type": "integer"}
STR = {"type": "string"}

# name: (description, input schema, method, path template, how arguments are sent)
TOOLS: dict[str, tuple[str, dict, str, str, str]] = {
    "whoami": ("Who this key belongs to, and their workspaces.", _schema(), "GET", "/api/auth/me", ""),
    "list_workspaces": ("List the workspaces this key can reach.", _schema(), "GET", "/api/auth/me", ""),
    "list_channels": ("List connected social accounts in a workspace.", _schema(WS, ["workspace_id"]),
                      "GET", "/api/accounts", ""),
    "list_posts": ("List posts. status can be draft, scheduled, pending_approval, published, failed, partial "
                   "(comma separated).", _schema({**WS, "status": STR}, ["workspace_id"]), "GET", "/api/posts", "query"),
    "create_post": ("Create a post. action: draft (save only), schedule (needs scheduled_at in ISO time) or now.",
                    _schema({**WS, "content": STR, "account_ids": {"type": "array", "items": INT},
                             "action": {"type": "string", "enum": ["draft", "schedule", "now"]},
                             "scheduled_at": STR, "first_comment": STR, "campaign": STR},
                            ["workspace_id", "content", "account_ids"]), "POST", "/api/posts", "body"),
    "retry_post": ("Retry a failed post.", _schema({**WS, "post_id": INT}, ["workspace_id", "post_id"]),
                   "POST", "/api/posts/{post_id}/retry", ""),
    "list_inbox": ("List comments and messages. status: open, done or all.",
                   _schema({**WS, "status": STR, "q": STR, "limit": INT}, ["workspace_id"]), "GET", "/api/inbox", "query"),
    "inbox_counts": ("Counts of open items in the inbox.", _schema(WS, ["workspace_id"]), "GET", "/api/inbox/counts", ""),
    "reply_inbox": ("Reply to a comment or message.", _schema({**WS, "item_id": INT, "text": STR},
                                                             ["workspace_id", "item_id", "text"]),
                    "POST", "/api/inbox/{item_id}/reply", "body"),
    "analytics_summary": ("Reach, engagement, followers and clicks for the last N days.",
                          _schema({**WS, "days": INT}, ["workspace_id"]), "GET", "/api/analytics/overview", "query"),
    "list_orders": ("List sales orders. status: pending, paid, shipped, delivered, cancelled, refunded.",
                    _schema({**WS, "status": STR, "q": STR}, ["workspace_id"]), "GET", "/api/orders", "query"),
    "update_order_status": ("Change an order's status.",
                            _schema({**WS, "order_id": INT, "status": {"type": "string", "enum": [
                                "pending", "paid", "shipped", "delivered", "cancelled", "refunded"]}},
                                    ["workspace_id", "order_id", "status"]), "POST", "/api/orders/{order_id}/status", "body"),
    "list_rules": ("List auto reply rules.", _schema(WS, ["workspace_id"]), "GET", "/api/rules", ""),
    "admin_overview": ("Platform totals: users, workspaces, channels, posts, inbox, sales.", _schema(),
                       "GET", "/api/admin/overview", ""),
    "admin_system": ("Platform health: database, storage, scheduler, which platform keys are set.", _schema(),
                     "GET", "/api/admin/system", ""),
    "admin_problems": ("Failed posts, failed replies and channels with errors across the platform.", _schema(),
                       "GET", "/api/admin/problems", ""),
    "admin_list_users": ("Search users. status: active, disabled or admins.",
                         _schema({"q": STR, "status": STR, "page": INT}), "GET", "/api/admin/users", "query"),
    "admin_update_user": ("Change a user: name, email, is_active, is_superadmin.",
                          _schema({"user_id": INT, "name": STR, "email": STR, "is_active": {"type": "boolean"},
                                   "is_superadmin": {"type": "boolean"}}, ["user_id"]),
                          "PATCH", "/api/admin/users/{user_id}", "body"),
    "admin_list_workspaces": ("Search workspaces. status: active or suspended.",
                              _schema({"q": STR, "status": STR, "plan": STR, "page": INT}),
                              "GET", "/api/admin/workspaces", "query"),
    "admin_update_workspace": ("Change a workspace: name, plan, is_suspended, admin_notes, require_approval.",
                               _schema({"workspace_id": INT, "name": STR, "plan": STR,
                                        "is_suspended": {"type": "boolean"}, "admin_notes": STR,
                                        "require_approval": {"type": "boolean"}}, ["workspace_id"]),
                               "PATCH", "/api/admin/workspaces/{workspace_id}", "body"),
    "admin_get_settings": ("Read platform settings (sign-up, limits, maintenance, announcement).", _schema(),
                           "GET", "/api/admin/settings", ""),
    "admin_update_settings": ("Change platform settings. Pass only the keys to change.",
                              _schema({"values": {"type": "object"}}, ["values"]), "PUT", "/api/admin/settings", "values"),
    "admin_audit": ("Recent admin actions.", _schema({"q": STR}), "GET", "/api/admin/audit", "query"),
    "admin_run_jobs": ("Run publishing and syncing now.", _schema(), "POST", "/api/admin/system/run-jobs", ""),
    "list_endpoints": ("List every Postwell API endpoint, optionally filtered by a word.", _schema({"search": STR}),
                       "", "", "local"),
    "api_request": ("Call any Postwell API endpoint. path must start with /api/. Use workspace_id for workspace routes.",
                    _schema({"method": {"type": "string", "enum": ["GET", "POST", "PUT", "PATCH", "DELETE"]},
                             "path": STR, "workspace_id": INT, "query": {"type": "object"}, "body": {}},
                            ["method", "path"]), "", "", "generic"),
}

READ_ONLY = {"GET"}


def _tool_list() -> list[dict]:
    out = []
    for name, (desc, schema, method, _, mode) in TOOLS.items():
        hints = {"readOnlyHint": method in READ_ONLY or name == "list_endpoints"}
        out.append({"name": name, "description": desc, "inputSchema": schema, "annotations": hints})
    return out


def _rpc_result(id_: Any, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "result": result}


def _rpc_error(id_: Any, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


def _text(data: Any, is_error: bool = False) -> dict:
    text = data if isinstance(data, str) else json.dumps(data, default=str, indent=1)
    return {"content": [{"type": "text", "text": text[:100_000]}], "isError": is_error}


async def _call_api(request: Request, raw_key: str, method: str, path: str, workspace_id: int | None,
                    query: dict | None, body: Any) -> dict:
    headers = {"Authorization": f"Bearer {raw_key}", "X-Postwell-Via": "mcp"}
    if workspace_id:
        headers["X-Workspace-Id"] = str(workspace_id)
    transport = httpx.ASGITransport(app=request.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://postwell.internal", timeout=120) as client:
        r = await client.request(method, path, headers=headers, params={k: v for k, v in (query or {}).items()
                                                                        if v is not None},
                                 json=body if method != "GET" and body is not None else None)
    try:
        data = r.json()
    except ValueError:
        data = r.text
    if r.status_code >= 400:
        detail = data.get("detail") if isinstance(data, dict) else data
        return _text(f"Error {r.status_code}: {detail}", is_error=True)
    return _text(data)


async def _run_tool(request: Request, raw_key: str, name: str, args: dict) -> dict:
    if name not in TOOLS:
        return _text(f"Unknown tool: {name}", is_error=True)
    _, _, method, template, mode = TOOLS[name]
    args = dict(args or {})
    if mode == "local":
        word = (args.get("search") or "").lower()
        rows = []
        for path, ops in request.app.openapi().get("paths", {}).items():
            for m, op in ops.items():
                line = f"{m.upper()} {path}  {op.get('summary', '')}"
                if not word or word in line.lower():
                    rows.append(line)
        return _text("\n".join(rows) or "No endpoints match")
    if mode == "generic":
        path = str(args.get("path") or "")
        if not path.startswith("/api/"):
            return _text("path must start with /api/", is_error=True)
        return await _call_api(request, raw_key, str(args.get("method", "GET")).upper(), path,
                               args.get("workspace_id"), args.get("query"), args.get("body"))
    workspace_id = args.pop("workspace_id", None) if "{workspace_id}" not in template else args.get("workspace_id")
    try:
        path = template.format(**args)
    except KeyError as exc:
        return _text(f"Missing argument: {exc.args[0]}", is_error=True)
    for key in [k for k in list(args) if "{" + k + "}" in template]:
        args.pop(key)
    if name == "list_workspaces":
        result = await _call_api(request, raw_key, method, path, None, None, None)
        if not result["isError"]:
            me = json.loads(result["content"][0]["text"])
            return _text(me.get("workspaces", []))
        return result
    query = args if mode == "query" else None
    body = args.get("values") if mode == "values" else (args if mode == "body" else None)
    return await _call_api(request, raw_key, method, path, workspace_id, query, body)


def _key_from(request: Request, path_key: str | None) -> str:
    if path_key:
        return path_key
    auth = request.headers.get("authorization", "")
    return auth[7:].strip() if auth.lower().startswith("bearer ") else ""


async def _handle(request: Request, path_key: str | None) -> Response:
    raw = _key_from(request, path_key)
    db = SessionLocal()
    try:
        key = platform.find_key(db, raw)
        ok = bool(key and key.user and key.user.is_active)
    finally:
        db.close()
    if not ok:
        return JSONResponse(_rpc_error(None, -32001, "A valid Postwell access key is needed"), status_code=401,
                            headers={"WWW-Authenticate": 'Bearer realm="postwell"'})
    try:
        payload = await request.json()
    except ValueError:
        return JSONResponse(_rpc_error(None, -32700, "Parse error"), status_code=400)

    async def one(msg: dict) -> dict | None:
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or "method" not in msg:
            return _rpc_error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid request")
        id_, method, params = msg.get("id"), msg["method"], msg.get("params") or {}
        if id_ is None:  # a notification, nothing to send back
            return None
        if method == "initialize":
            asked = params.get("protocolVersion")
            version = asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
            return _rpc_result(id_, {"protocolVersion": version, "capabilities": {"tools": {"listChanged": False}},
                                     "serverInfo": {"name": "postwell", "version": __version__},
                                     "instructions": INSTRUCTIONS})
        if method == "ping":
            return _rpc_result(id_, {})
        if method == "tools/list":
            return _rpc_result(id_, {"tools": _tool_list()})
        if method == "tools/call":
            return _rpc_result(id_, await _run_tool(request, raw, params.get("name", ""), params.get("arguments") or {}))
        if method in ("resources/list", "prompts/list"):
            return _rpc_result(id_, {method.split("/")[0]: []})
        return _rpc_error(id_, -32601, f"Method not found: {method}")

    if isinstance(payload, list):
        replies = [r for r in [await one(m) for m in payload] if r is not None]
        return JSONResponse(replies) if replies else Response(status_code=202)
    reply = await one(payload)
    return JSONResponse(reply) if reply is not None else Response(status_code=202)


@router.post("/mcp")
async def mcp(request: Request):
    return await _handle(request, None)


@router.post("/mcp/{key}")
async def mcp_with_key(key: str, request: Request):
    return await _handle(request, key)


@router.get("/mcp")
@router.get("/mcp/{key}")
def mcp_get():
    return Response(status_code=405, headers={"Allow": "POST"})


@router.delete("/mcp")
@router.delete("/mcp/{key}")
def mcp_delete():
    return Response(status_code=405, headers={"Allow": "POST"})
