"""Admin console, access keys and the MCP connector."""


def _second_user(client):
    r = client.post("/api/auth/signup", json={"email": "amina@example.com", "password": "password123",
                                              "name": "Amina", "workspace_name": "Zaria Store"})
    assert r.status_code == 200, r.text
    d = r.json()
    return {"Authorization": f"Bearer {d['access_token']}", "X-Workspace-Id": str(d["workspaces"][0]["id"])}, d


def test_first_user_is_admin_and_sees_everything(client, auth, demo_account):
    other, _ = _second_user(client)
    assert client.get("/api/admin/overview", headers=other).status_code == 403
    o = client.get("/api/admin/overview", headers=auth).json()
    assert o["users"]["total"] == 2 and o["workspaces"]["total"] == 2 and o["channels"]["total"] == 1
    assert len(o["signups_30d"]) == 31
    users = client.get("/api/admin/users", headers=auth, params={"q": "amina"}).json()
    assert users["total"] == 1 and users["items"][0]["workspaces"] == 1
    assert client.get("/api/admin/system", headers=auth).json()["database"]["ok"] is True
    assert client.get("/api/admin/channels", headers=auth).json()["total"] == 1
    r = client.get("/api/admin/export/users.csv", headers=auth)
    assert r.status_code == 200 and "amina@example.com" in r.text


def test_suspend_disable_and_reset(client, auth):
    other, d = _second_user(client)
    ws_id = d["workspaces"][0]["id"]
    uid = d["user"]["id"]
    r = client.patch(f"/api/admin/workspaces/{ws_id}", headers=auth, json={"is_suspended": True, "plan": "pro"})
    assert r.json()["is_suspended"] is True and r.json()["plan"] == "pro"
    assert client.get("/api/posts", headers=other).status_code == 403
    client.patch(f"/api/admin/workspaces/{ws_id}", headers=auth, json={"is_suspended": False})
    assert client.get("/api/posts", headers=other).status_code == 200

    temp = client.post(f"/api/admin/users/{uid}/reset-password", headers=auth).json()["temporary_password"]
    assert client.post("/api/auth/login", json={"email": "amina@example.com", "password": temp}).status_code == 200
    client.patch(f"/api/admin/users/{uid}", headers=auth, json={"is_active": False})
    assert client.get("/api/posts", headers=other).status_code == 401
    me = client.get("/api/auth/me", headers=auth).json()["user"]["id"]
    assert client.patch(f"/api/admin/users/{me}", headers=auth, json={"is_superadmin": False}).status_code == 400
    actions = [a["action"] for a in client.get("/api/admin/audit", headers=auth).json()]
    assert "workspace.update" in actions and "user.reset_password" in actions


def test_settings_signup_limits_and_maintenance(client, auth):
    other, _ = _second_user(client)
    client.put("/api/admin/settings", headers=auth, json={"allow_signup": False, "announcement": "Hello all",
                                                          "max_workspaces_per_user": 1})
    cfg = client.get("/api/config").json()
    assert cfg["allow_signup"] is False and cfg["announcement"] == "Hello all"
    r = client.post("/api/auth/signup", json={"email": "x@example.com", "password": "password123", "name": "X"})
    assert r.status_code == 403
    assert client.post("/api/workspaces", headers=other, json={"name": "Second"}).status_code == 403
    assert client.post("/api/workspaces", headers=auth, json={"name": "Second"}).status_code == 200

    client.put("/api/admin/settings", headers=auth, json={"maintenance_mode": True})
    assert client.post("/api/posts", headers=other, json={"content": "hi"}).status_code == 503
    assert client.get("/api/posts", headers=other).status_code == 200


def test_access_keys_and_scopes(client, auth, demo_account):
    r = client.post("/api/keys", headers=auth, json={"name": "reader", "scopes": ["read"]}).json()
    reader = {"Authorization": f"Bearer {r['key']}", "X-Workspace-Id": auth["X-Workspace-Id"]}
    assert r["key"].startswith("pw_") and r["mcp_url"].endswith(r["key"])
    assert client.get("/api/posts", headers=reader).status_code == 200
    assert client.post("/api/posts", headers=reader, json={"content": "x"}).status_code == 403
    assert client.get("/api/admin/overview", headers=reader).status_code == 403  # no admin scope
    assert client.post("/api/keys", headers=reader, json={"name": "again"}).status_code in (403, 401)

    w = client.post("/api/keys", headers=auth, json={"name": "writer", "scopes": ["write"]}).json()
    assert w["scopes"] == ["read", "write"]
    writer = {**reader, "Authorization": f"Bearer {w['key']}"}
    assert client.post("/api/posts", headers=writer, json={"content": "from a key"}).status_code == 200

    keys = client.get("/api/keys", headers=auth).json()
    assert {k["name"] for k in keys} == {"reader", "writer"} and all("key" not in k for k in keys)
    client.delete(f"/api/keys/{r['id']}", headers=auth)
    assert client.get("/api/posts", headers=reader).status_code == 401


def test_non_admin_cannot_make_admin_key(client, auth):
    other, _ = _second_user(client)
    assert client.post("/api/keys", headers=other, json={"name": "a", "scopes": ["admin"]}).status_code == 403


def _rpc(client, url, method, params=None, headers=None, id_=1):
    r = client.post(url, json={"jsonrpc": "2.0", "id": id_, "method": method, "params": params or {}},
                    headers=headers or {})
    assert r.status_code == 200, r.text
    return r.json()


def test_mcp_connector(client, auth, demo_account):
    assert client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}).status_code == 401
    key = client.post("/api/keys", headers=auth, json={"name": "assistant", "scopes": ["admin"]}).json()["key"]
    url = f"/mcp/{key}"
    init = _rpc(client, url, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                            "clientInfo": {"name": "test", "version": "1"}})
    assert init["result"]["protocolVersion"] == "2025-06-18"
    assert client.post(url, json={"jsonrpc": "2.0", "method": "notifications/initialized"}).status_code == 202
    names = {t["name"] for t in _rpc(client, url, "tools/list")["result"]["tools"]}
    assert {"list_workspaces", "create_post", "admin_overview", "api_request"} <= names

    ws = _rpc(client, url, "tools/call", {"name": "list_workspaces", "arguments": {}})["result"]
    ws_id = __import__("json").loads(ws["content"][0]["text"])[0]["id"]
    made = _rpc(client, "/mcp", "tools/call", {"name": "create_post", "arguments": {
        "workspace_id": ws_id, "content": "Drafted by an assistant", "account_ids": [demo_account["id"]]}},
        headers={"Authorization": f"Bearer {key}"})["result"]
    assert made["isError"] is False and "Drafted by an assistant" in made["content"][0]["text"]
    over = _rpc(client, url, "tools/call", {"name": "admin_overview", "arguments": {}})["result"]
    assert '"total": 1' in over["content"][0]["text"]
    bad = _rpc(client, url, "tools/call", {"name": "api_request", "arguments": {"method": "GET", "path": "/etc"}})
    assert bad["result"]["isError"] is True
    generic = _rpc(client, url, "tools/call", {"name": "api_request", "arguments": {
        "method": "GET", "path": "/api/posts", "workspace_id": ws_id}})["result"]
    assert "Drafted by an assistant" in generic["content"][0]["text"]
    audit = client.get("/api/admin/audit", headers=auth).json()
    assert any(a["action"] == "key.create" for a in audit)
    used = [k for k in client.get("/api/keys", headers=auth).json() if k["name"] == "assistant"][0]
    assert used["last_used_via"] == "mcp"
