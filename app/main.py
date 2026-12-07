import os
import shutil
import uuid
from pathlib import Path
from typing import List

from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File, Form, BackgroundTasks, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.pdf_processor import render_pdf_pages, render_high_res_pages
from app.ai_evaluator import run_pass1_indexing, run_pass2_audit
from app.rule_engine import load_rubric, evaluate_rules, rank_submissions
from app.storage import init_db, upsert_submission, list_submissions, get_submission

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = ROOT_DIR / "data" / "uploads"
RENDER_DIR = ROOT_DIR / "data" / "rendered"
STATIC_DIR = ROOT_DIR / "static"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
RENDER_DIR.mkdir(parents=True, exist_ok=True)
init_db()

app = FastAPI(title="BMC & Pitch Deck Evaluator Prototype")
app.mount("/evidence", StaticFiles(directory=str(RENDER_DIR)), name="evidence")


def process_pdf_pipeline(sub_id: str, team_name: str, filename: str, pdf_path: Path) -> None:
    dpi_std = int(os.getenv("RENDER_DPI_STANDARD", "150"))
    dpi_high = int(os.getenv("RENDER_DPI_HIGH", "300"))
    sub_render_dir = RENDER_DIR / sub_id
    rubric = load_rubric()

    try:
        # Tahap 1: Render & Profiling
        pdf_profile = render_pdf_pages(pdf_path, sub_render_dir, dpi=dpi_std)
        if pdf_profile["is_corrupt"]:
            eval_out = evaluate_rules(pdf_profile, None, None, rubric)
            upsert_submission(sub_id, team_name, filename, "DONE", eval_out["status"], eval_out["final_score"], {
                **eval_out,
                "page_count": 0,
                "evidence_images": {},
            })
            return

        # Tahap 2: Pass 1 Indexing + Pass 2 High-Res untuk BMC & Prototype
        pass1 = run_pass1_indexing(pdf_profile)
        critical_pages = list(set(pass1.get("bmc_pages", []) + pass1.get("prototype_pages", [])))
        high_res_map = render_high_res_pages(pdf_path, sub_render_dir, critical_pages, dpi=dpi_high)

        # Tahap 3A: Audit Substansi oleh AI
        pass2 = run_pass2_audit(pdf_profile, pass1, high_res_map, rubric)

        # Tahap 3B: Perhitungan Skor oleh Kode Deterministik
        eval_out = evaluate_rules(pdf_profile, pass1, pass2, rubric)

        evidence_images = {}
        for p in pdf_profile.get("pages", []):
            pnum = p["page_num"]
            if pnum in high_res_map:
                evidence_images[str(pnum)] = f"/evidence/{sub_id}/{Path(high_res_map[pnum]).name}"
            else:
                evidence_images[str(pnum)] = f"/evidence/{sub_id}/{p['image_name']}"

        upsert_submission(sub_id, team_name, filename, "DONE", eval_out["status"], eval_out["final_score"], {
            **eval_out,
            "page_count": pdf_profile["page_count"],
            "is_flattened": pdf_profile["is_flattened"],
            "pass1": pass1,
            "evidence_images": evidence_images,
        })
    except Exception as exc:
        upsert_submission(sub_id, team_name, filename, "ERROR", "PERLU_CEK_MANUAL", 0.0, {
            "flags": [f"ERROR PIPELINE: {exc}"],
            "weaknesses": [f"Terjadi kesalahan saat memproses file: {exc}"],
            "strengths": [],
            "logic_gaps": [],
            "scorecard": {},
            "evidence_images": {},
        })


@app.get("/", response_class=HTMLResponse)
def serve_dashboard():
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/upload")
async def upload_pdfs(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    team_name: str = Form(default=""),
):
    created = []
    for f in files:
        if not f.filename.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail=f"File {f.filename} bukan PDF.")
        sub_id = uuid.uuid4().hex[:10]
        label = team_name.strip() if team_name.strip() and len(files) == 1 else Path(f.filename).stem
        saved_path = UPLOAD_DIR / f"{sub_id}_{f.filename}"
        with open(saved_path, "wb") as buf:
            shutil.copyfileobj(f.file, buf)

        upsert_submission(sub_id, label, f.filename, "PROCESSING", "MEMPROSES", 0.0, {
            "flags": [],
            "scorecard": {},
            "strengths": [],
            "weaknesses": [],
            "logic_gaps": [],
        })
        background_tasks.add_task(process_pdf_pipeline, sub_id, label, f.filename, saved_path)
        created.append({"id": sub_id, "team_name": label, "filename": f.filename})

    return {"queued": len(created), "items": created}


@app.get("/api/submissions")
def api_list_submissions():
    items = list_submissions()
    ranked = rank_submissions(items)
    return {"total": len(ranked), "items": ranked}


@app.get("/api/submissions/{sub_id}")
def api_get_submission(sub_id: str):
    item = get_submission(sub_id)
    if not item:
        raise HTTPException(status_code=404, detail="Proposal tidak ditemukan.")
    return item
