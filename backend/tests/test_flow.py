import time

from app.db import SessionLocal
from app.models import InboxItem, InboxReply, SocialAccount
from app.services import automation
from app.services.sync import sync_account


def test_signup_and_me(client, auth):
    me = client.get("/api/auth/me", headers=auth).json()
    assert me["user"]["is_superadmin"] is True
    assert me["workspaces"][0]["role"] == "owner"
    assert client.post("/api/auth/login", json={"email": "baffa@example.com", "password": "nope"}).status_code == 401


def test_providers_list(client):
    keys = {p["key"] for p in client.get("/api/providers").json()}
    assert {"facebook", "instagram", "x", "linkedin", "tiktok", "youtube", "telegram", "bluesky", "demo"} <= keys


def test_post_now_with_tracked_link(client, auth, demo_account):
    r = client.post("/api/posts", headers=auth, json={
        "content": "New stock is in! Order here https://shop.example.com/bag", "account_ids": [demo_account["id"]],
        "first_comment": "Price in DM", "campaign": "december", "action": "now"})
    assert r.status_code == 200, r.text
    post = client.get(f"/api/posts/{r.json()['id']}", headers=auth).json()
    assert post["status"] == "published"
    t = post["targets"][0]
    assert t["external_id"].startswith("demo_")
    links = client.get("/api/links", headers=auth).json()
    assert links and links[0]["utm_source"] == "demo" and links[0]["utm_campaign"] == "december"
    r = client.get(f"/l/{links[0]['slug']}", follow_redirects=False,
                   headers={"user-agent": "Mozilla/5.0 (iPhone)", "referer": "https://www.instagram.com/"})
    assert r.status_code == 302
    assert "utm_source=demo" in r.headers["location"]
    assert client.get("/api/links", headers=auth).json()[0]["clicks"] == 1


def test_failed_post_and_validation(client, auth, demo_account):
    r = client.post("/api/posts", headers=auth, json={"content": "oops #fail", "account_ids": [demo_account["id"]],
                                                       "action": "now"})
    post = client.get(f"/api/posts/{r.json()['id']}", headers=auth).json()
    assert post["status"] == "failed"
    assert "fail" in post["targets"][0]["error"]
    v = client.post("/api/posts/validate", headers=auth, json={"content": "x" * 3000,
                                                                "account_ids": [demo_account["id"]]}).json()
    assert v[0]["ok"] is False


def test_schedule_and_approval(client, auth, demo_account):
    client.patch("/api/workspace", headers=auth, json={"require_approval": True})
    r = client.post("/api/posts", headers=auth, json={"content": "Later", "account_ids": [demo_account["id"]],
                                                       "scheduled_at": "2099-01-01T10:00:00Z",
                                                       "action": "schedule"})
    # Owners skip approval.
    assert r.json()["status"] == "scheduled"


def _sync(account_id: int) -> list[int]:
    db = SessionLocal()
    try:
        acc = db.get(SocialAccount, account_id)
        acc.sync_state = {"bucket": int(time.time() // 180) - 4}
        db.commit()
        return sync_account(db, acc)
    finally:
        db.close()


def test_inbox_and_auto_reply(client, auth, demo_account):
    saved = client.post("/api/saved-replies", headers=auth,
                        json={"title": "Price", "body": "Hi {{first_name}}, we sent the price to your inbox."}).json()
    rule = client.post("/api/rules", headers=auth, json={
        "name": "Everything", "match_type": "any", "action": "saved_reply", "saved_reply_id": saved["id"],
        "cooldown_minutes": 0}).json()
    test = client.post("/api/rules/test", headers=auth, json={"text": "how much?", "author_name": "Aisha Bello"})
    assert test.json()["matched"] and test.json()["reply"].startswith("Hi Aisha,")
    new_ids = _sync(demo_account["id"])
    assert new_ids
    db = SessionLocal()
    try:
        assert automation.process_new(db, new_ids) == len(new_ids)
        sent = db.query(InboxReply).filter(InboxReply.status == "sent").count()
        assert sent == len(new_ids)
    finally:
        db.close()
    items = client.get("/api/inbox?status=replied", headers=auth).json()
    assert len(items) == len(new_ids)
    detail = client.get(f"/api/inbox/{items[0]['id']}", headers=auth).json()
    assert detail["replies"][0]["rule_id"] == rule["id"]
    # Our own reply shows in the thread.
    assert any(t["is_outgoing"] for t in detail["thread"])


def test_manual_reply_and_suggest_without_ai(client, auth, demo_account):
    client.post("/api/saved-replies/starters", headers=auth)
    new_ids = _sync(demo_account["id"])
    item_id = new_ids[0]
    s = client.post(f"/api/inbox/{item_id}/suggest", headers=auth).json()
    assert s["source"] == "saved" and s["suggestions"]
    r = client.post(f"/api/inbox/{item_id}/reply", headers=auth, json={"text": "Thanks!"})
    assert r.status_code == 200 and r.json()["status"] == "sent"


def test_ai_reply_suggest_mode(client, auth, demo_account, monkeypatch):
    from app.services import ai

    def fake_chat(cfg, system, user, temperature=0.6, max_tokens=800):
        return '{"reply": "It is 5,000 naira.", "intent": "price", "sentiment": "neutral", "confident": true}'

    monkeypatch.setattr(ai, "chat", fake_chat)
    client.put("/api/ai/settings", headers=auth, json={"enabled": True, "base_url": "http://ai.local/v1",
                                                       "model": "test-model", "api_key": "k"})
    client.post("/api/rules", headers=auth, json={"name": "AI", "match_type": "any", "action": "ai",
                                                  "ai_mode": "suggest", "cooldown_minutes": 0})
    new_ids = _sync(demo_account["id"])
    db = SessionLocal()
    try:
        automation.process_new(db, new_ids)
        pending = db.query(InboxReply).filter(InboxReply.status == "pending_approval").all()
        assert len(pending) == len(new_ids)
        pid = pending[0].id
    finally:
        db.close()
    r = client.post(f"/api/inbox/replies/{pid}/approve", headers=auth, json={})
    assert r.json()["status"] == "sent"
    gen = client.post("/api/ai/generate", headers=auth, json={"kind": "hooks", "topic": "ankara bags"})
    assert gen.status_code == 200


def test_orders_and_analytics(client, auth, demo_account):
    p = client.post("/api/products", headers=auth, json={"name": "Ankara bag", "price": 15000, "stock": 10}).json()
    new_ids = _sync(demo_account["id"])
    o = client.post("/api/orders", headers=auth, json={
        "items": [{"product_id": p["id"], "quantity": 2}], "shipping": 2000, "status": "paid",
        "source_inbox_item_id": new_ids[0]}).json()
    assert o["total"] == 32000 and o["source_provider"] == "demo" and o["number"] == "SH-00001"
    assert client.get("/api/products", headers=auth).json()[0]["stock"] == 8
    ov = client.get("/api/analytics/overview", headers=auth).json()
    assert ov["sales"]["revenue"] == 32000
    assert client.get("/api/analytics/channels", headers=auth).json()[0]["revenue"] == 32000
    assert client.get("/api/analytics/best-times", headers=auth).json()["top"]
    assert client.get("/api/orders/export.csv", headers=auth).text.startswith("number,")


def test_playbook(client):
    weak = client.post("/api/playbook/score", json={"text": "Hello guys, in this video I will show my products",
                                                    "platform": "instagram"}).json()
    strong = client.post("/api/playbook/score", json={"text": "Stop paying ₦5,000 for delivery. Do this instead?",
                                                      "platform": "instagram"}).json()
    assert strong["score"] > weak["score"]
    assert client.get("/api/playbook").json()["hook_styles"]


def test_tenants_are_separate(client, auth, demo_account):
    r = client.post("/api/auth/signup", json={"email": "other@example.com", "password": "password123"})
    other = {"Authorization": f"Bearer {r.json()['access_token']}", "X-Workspace-Id": auth["X-Workspace-Id"]}
    assert client.get("/api/accounts", headers=other).status_code == 404


def test_invite_flow(client, auth):
    inv = client.post("/api/workspace/invites", headers=auth, json={"email": "team@example.com",
                                                                     "role": "editor"}).json()
    r = client.post("/api/auth/signup", json={"email": "team@example.com", "password": "password123",
                                              "invite_token": inv["token"]})
    assert r.json()["workspaces"][0]["role"] == "editor"
    assert len(client.get("/api/workspace/members", headers=auth).json()) == 2


def test_meta_webhook(client, auth):
    from app.models import SocialAccount as SA
    from app.security import encrypt_json
    db = SessionLocal()
    ws_id = int(auth["X-Workspace-Id"])
    db.add(SA(workspace_id=ws_id, provider="whatsapp", external_id="12345", name="WA",
              credentials_enc=encrypt_json({"access_token": "t"})))
    db.commit()
    db.close()
    body = {"object": "whatsapp_business_account", "entry": [{"id": "x", "changes": [{"field": "messages", "value": {
        "metadata": {"phone_number_id": "12345"}, "contacts": [{"wa_id": "2348000", "profile": {"name": "Musa"}}],
        "messages": [{"id": "wamid.1", "from": "2348000", "timestamp": "1765600000", "type": "text",
                      "text": {"body": "Nawa ne farashin?"}}]}}]}]}
    r = client.post("/api/webhooks/meta", json=body)
    assert r.json()["new"] == 1
    db = SessionLocal()
    item = db.query(InboxItem).filter_by(external_id="wamid.1").one()
    assert item.intent == "price" and item.author_name == "Musa"
    db.close()
