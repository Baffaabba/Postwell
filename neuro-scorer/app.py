"""Optional video attention check for Postwell.

Runs a video through TRIBE v2 (Meta research, CC BY-NC 4.0) and turns the predicted brain
response into a simple attention curve from 0 to 100. This is a rough research signal, not a
promise of views. It needs a GPU and the model license allows non-commercial use only.
"""
from __future__ import annotations

import os
import shutil
import tempfile
import threading
from pathlib import Path

import httpx
import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel

MODEL_ID = os.getenv("TRIBE_MODEL", "facebook/tribev2")
CACHE = os.getenv("TRIBE_CACHE", "./cache")
MAX_MB = int(os.getenv("MAX_VIDEO_MB", "200"))
# Brain responses lag what you see by a few seconds.
LAG_SECONDS = float(os.getenv("LAG_SECONDS", "5"))

app = FastAPI(title="Postwell neuro scorer")
_model = None
_lock = threading.Lock()


def model():
    global _model
    with _lock:
        if _model is None:
            from tribev2 import TribeModel

            _model = TribeModel.from_pretrained(MODEL_ID, cache_folder=CACHE)
        return _model


def curve_from(preds: np.ndarray, segments: list) -> dict:
    """One number per time step: how strongly the cortex responds overall, scaled 0 to 100."""
    if preds.size == 0:
        raise HTTPException(422, "The model found nothing to score in this video")
    strength = np.abs(preds).mean(axis=1)
    lo, hi = np.percentile(strength, 5), np.percentile(strength, 95)
    scaled = np.clip((strength - lo) / max(hi - lo, 1e-9), 0, 1) * 100
    tr = float(getattr(segments[0], "duration", 1.0) or 1.0) if segments else 1.0
    points = []
    for i, (seg, value) in enumerate(zip(segments, scaled)):
        start = float(getattr(seg, "start", i * tr) or 0.0)
        points.append({"t": round(max(0.0, start - LAG_SECONDS), 1), "score": round(float(value), 1)})
    points.sort(key=lambda p: p["t"])
    diffs = [(points[i]["score"] - points[i - 1]["score"], points[i]["t"]) for i in range(1, len(points))]
    drops = [{"t": t, "change": round(d, 1)} for d, t in sorted(diffs)[:3] if d < -10]
    peaks = sorted(points, key=lambda p: p["score"], reverse=True)[:3]
    first = [p["score"] for p in points if p["t"] <= 3] or [points[0]["score"]]
    opening = float(np.mean(first))
    avg = float(np.mean([p["score"] for p in points]))
    if opening >= avg + 5:
        summary = "Strong opening: the first seconds score above the rest of the video."
    elif opening <= avg - 10:
        summary = "Weak opening: the first seconds score below the rest. Try starting with your best moment."
    else:
        summary = "The opening is about as strong as the rest of the video."
    return {"curve": points, "peaks": peaks, "drops": drops, "opening": round(opening, 1),
            "average": round(avg, 1), "summary": summary, "model": MODEL_ID,
            "note": "Research signal from TRIBE v2, non-commercial license. Not a prediction of views."}


def score_path(path: Path) -> dict:
    m = model()
    events = m.get_events_dataframe(video_path=str(path))
    preds, segments = m.predict(events=events, verbose=False)
    return curve_from(np.asarray(preds), list(segments))


class UrlIn(BaseModel):
    video_url: str


@app.get("/health")
def health():
    return {"ok": True, "loaded": _model is not None, "model": MODEL_ID}


@app.post("/score")
def score_url(data: UrlIn):
    if not data.video_url.startswith(("http://", "https://")):
        raise HTTPException(400, "Give an http or https link")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "video.mp4"
        size = 0
        with httpx.stream("GET", data.video_url, timeout=120, follow_redirects=True) as r:
            r.raise_for_status()
            with open(path, "wb") as fh:
                for chunk in r.iter_bytes():
                    size += len(chunk)
                    if size > MAX_MB * 1024 * 1024:
                        raise HTTPException(413, f"Video is larger than {MAX_MB} MB")
                    fh.write(chunk)
        return score_path(path)


@app.post("/score-file")
def score_file(file: UploadFile = File(...)):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / (Path(file.filename or "video.mp4").name or "video.mp4")
        with open(path, "wb") as fh:
            shutil.copyfileobj(file.file, fh)
        if path.stat().st_size > MAX_MB * 1024 * 1024:
            raise HTTPException(413, f"Video is larger than {MAX_MB} MB")
        return score_path(path)
