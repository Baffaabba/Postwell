"""Serverless hosting: the timer endpoint, saved job status and direct uploads."""
from app import main
from app.config import get_settings
from app.services import storage


def test_cron_endpoint_needs_the_secret(client, auth, monkeypatch):
    assert client.get("/api/cron/run").status_code == 404  # off until CRON_SECRET is set
    monkeypatch.setattr(get_settings(), "cron_secret", "timer-secret")
    assert main.settings.cron_secret == "timer-secret"
    assert client.get("/api/cron/run").status_code == 401
    assert client.get("/api/cron/run", headers={"Authorization": "Bearer wrong"}).status_code == 401
    r = client.post("/api/cron/run", headers={"Authorization": "Bearer timer-secret"})
    assert r.status_code == 200 and r.json()["ok"] is True and r.json()["error"] == ""

    system = client.get("/api/admin/system", headers=auth).json()
    assert system["scheduler"]["cron"] is True
    assert system["scheduler"]["source"] == "cron" and system["scheduler"]["last_tick"]


def test_run_now_runs_the_jobs(client, auth):
    r = client.post("/api/admin/system/run-jobs", headers=auth)
    assert r.status_code == 200 and "published" in r.json()
    assert client.get("/api/admin/system", headers=auth).json()["scheduler"]["source"] == "admin"


def test_direct_upload(client, auth, monkeypatch):
    assert client.get("/api/config").json()["direct_upload"] is False
    assert client.post("/api/media/upload-url", headers=auth,
                       json={"filename": "a.mp4", "content_type": "video/mp4"}).status_code == 400

    store = {}
    monkeypatch.setattr(storage, "direct_upload_enabled", lambda: True)
    monkeypatch.setattr(storage, "_public_url", lambda key: f"https://cdn.example.com/{key}")
    monkeypatch.setattr(storage, "presign_upload", lambda ws, name, ctype: {
        "key": f"ws{ws}/2026/12/abc.mp4", "upload_url": "https://bucket.example.com/put", "public_url": "x"})
    monkeypatch.setattr(storage, "uploaded_size", lambda key: store.get(key))
    monkeypatch.setattr(storage, "delete", lambda key: store.pop(key, None))
    assert client.get("/api/config").json()["direct_upload"] is True

    bad = client.post("/api/media/upload-url", headers=auth, json={"filename": "a.exe", "content_type": "application/x"})
    assert bad.status_code == 400
    start = client.post("/api/media/upload-url", headers=auth,
                        json={"filename": "clip.mp4", "content_type": "video/mp4", "size": 1000}).json()
    key = start["key"]
    done = {"key": key, "filename": "clip.mp4", "content_type": "video/mp4"}
    assert client.post("/api/media/complete", headers=auth, json=done).status_code == 400  # not uploaded yet
    store[key] = 1000
    m = client.post("/api/media/complete", headers=auth, json=done)
    assert m.status_code == 200, m.text
    assert m.json()["size"] == 1000 and m.json()["url"] == f"https://cdn.example.com/{key}"
    other = dict(done, key="ws999/2026/12/abc.mp4")
    assert client.post("/api/media/complete", headers=auth, json=other).status_code == 403
