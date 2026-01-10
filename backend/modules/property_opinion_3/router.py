"""PO3 Router - 4-Stage Property Opinion Pipeline"""
import os
import json
import time
import logging
from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, HTTPException, UploadFile, File, Form

from .stages import SplitPagesStage, GeminiOCRStage, FilterStage, DeepSeekStage

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/property-opinion-3", tags=["PO3"])

PO3_BASE = Path(os.getenv("PO3_STORAGE_PATH", "./data/property_opinion"))
PO3_BASE.mkdir(parents=True, exist_ok=True)


def create_session_id(filename: str) -> str:
    return f"{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}_{Path(filename).stem[:20]}"


@router.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files accepted")

    pdf_bytes = await file.read()
    session_id = create_session_id(file.filename)
    session_path = PO3_BASE / session_id
    session_path.mkdir(parents=True, exist_ok=True)

    stage1 = SplitPagesStage(session_path)
    result = stage1.run(pdf_bytes, file.filename)

    (session_path / "session.json").write_text(json.dumps({
        "session_id": session_id,
        "created_at": datetime.now().isoformat(),
        "filename": file.filename,
        "total_pages": result["output"]["total_pages"]
    }, indent=2))

    return {
        "session_id": session_id,
        "created_at": result["created_at"],
        "total_pages": result["output"]["total_pages"],
        "processing_time_seconds": result["processing_time_seconds"]
    }


@router.post("/process")
async def process_pipeline(session_id: str = Form(...), language: str = Form("english")):
    session_path = PO3_BASE / session_id
    if not session_path.exists():
        raise HTTPException(404, "Session not found")

    stage1_file = session_path / "01_split_pages" / "stage_output.json"
    if not stage1_file.exists():
        raise HTTPException(400, "Upload not complete")

    stage1_result = json.loads(stage1_file.read_text())
    image_paths = stage1_result["output"]["image_paths"]

    start = time.time()
    stages = {}

    # Stage 2: OCR
    stage2 = GeminiOCRStage(session_path)
    s2 = await stage2.run(image_paths)
    stages["02_gemini_ocr"] = {"processing_time_seconds": s2["processing_time_seconds"]}

    # Stage 3: Filter
    stage3 = FilterStage(session_path)
    s3 = stage3.run(s2)
    stages["03_filter"] = {
        "processing_time_seconds": s3["processing_time_seconds"],
        "pages_with_data": s3["output"]["pages_with_data"]
    }

    # Stage 4: DeepSeek
    stage4 = DeepSeekStage(session_path)
    s4 = await stage4.run(s3, language)
    stages["04_deepseek"] = {
        "processing_time_seconds": s4["processing_time_seconds"],
        "verdict": s4["output"]["verdict"]
    }

    return {
        "session_id": session_id,
        "created_at": datetime.now().isoformat(),
        "language": language,
        "stages": stages,
        "opinion": s4["output"]["opinion"],
        "verdict": s4["output"]["verdict"],
        "total_processing_time_seconds": round(time.time() - start, 2)
    }


@router.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "Property Opinion 3 (PO3)",
        "stages": ["split", "gemini_ocr", "filter", "deepseek"],
        "gemini": bool(os.getenv("GEMINI_API_KEY")),
        "deepseek": bool(os.getenv("DEEPSEEK_API_KEY"))
    }
