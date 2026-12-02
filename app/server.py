"""Neuro MRXCT 서버: 뷰어 정적 파일 + MR 업로드 API. 실행: uvicorn server:app --port 8766 (app 폴더에서)."""
import re
import threading
import time
import traceback
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.staticfiles import StaticFiles

import pipeline

app = FastAPI()
JOBS = {}
LOCK = threading.Lock()                  # GPU 한 장이라 한 번에 한 건만 처리
UP = pipeline.ROOT / "uploads"; UP.mkdir(exist_ok=True)


@app.get("/api/health")
def health():
    return {"ok": True, "steps": pipeline.STEPS}


def _run(job_id, case_id, paths):
    job = JOBS[job_id]
    def progress(i, msg):
        job.update(step=i, message=msg, updated=time.time())
    try:
        if LOCK.locked():
            job["message"] = "다른 분석이 끝나기를 기다리는 중"
        with LOCK:
            job.update(status="running", started=time.time(), message="시작")
            pipeline.process(case_id, paths, progress)
        job.update(status="done", step=len(pipeline.STEPS), seconds=round(time.time() - job["started"], 1))
    except Exception as e:
        job.update(status="error", error=str(e)); traceback.print_exc()


@app.post("/api/upload")
async def upload(patient_id: str = Form(...), t1: UploadFile = File(...), t1gd: UploadFile = File(...),
                 t2: UploadFile = File(...), flair: UploadFile = File(...)):
    pid = re.sub(r"[^A-Za-z0-9_-]", "", patient_id)[:40]
    if not pid:
        raise HTTPException(400, "환자 ID는 영문·숫자·-·_ 만 쓸 수 있습니다.")
    case_id = f"UP-{pid}"
    job_id = uuid.uuid4().hex[:12]; folder = UP / job_id; folder.mkdir()
    paths = {}
    for key, f in [("t1n", t1), ("t1c", t1gd), ("t2w", t2), ("t2f", flair)]:
        name = f.filename or ""
        if not (name.endswith(".nii") or name.endswith(".nii.gz")):
            raise HTTPException(400, f"{name}: NIfTI(.nii, .nii.gz) 파일만 받습니다.")
        p = folder / (key + (".nii.gz" if name.endswith(".gz") else ".nii")); p.write_bytes(await f.read()); paths[key] = p
    JOBS[job_id] = {"status": "queued", "step": 0, "message": "대기", "case_id": case_id, "created": time.time()}
    threading.Thread(target=_run, args=(job_id, case_id, paths), daemon=True).start()
    return {"job_id": job_id, "case_id": case_id}


@app.get("/api/jobs/{job_id}")
def job(job_id: str, response: Response):
    if job_id not in JOBS:
        raise HTTPException(404, "작업이 없습니다.")
    response.headers["Cache-Control"] = "no-store"
    return dict(JOBS[job_id])


app.mount("/", StaticFiles(directory=str(pipeline.WEB), html=True), name="web")
