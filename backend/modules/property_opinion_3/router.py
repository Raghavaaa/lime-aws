"""PO3 Router - Property Opinion Pipeline with Decision Flow"""
import os
import json
import time
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional, List
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from pydantic import BaseModel

from .stages import SplitPagesStage, GeminiOCRStage, FilterStage, DeepSeekStage
from .stages.stage_05_decision import DecisionStage

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/property-opinion-3", tags=["PO3"])

PO3_BASE = Path(os.getenv("PO3_STORAGE_PATH", "./data/property_opinion"))
PO3_BASE.mkdir(parents=True, exist_ok=True)


# ═══════════════════════════════════════════════════════════════════
# REQUEST MODELS
# ═══════════════════════════════════════════════════════════════════

class DecisionRequest(BaseModel):
    session_id: str
    action: str  # "approve" | "reject" | "add_docs"
    prompt: Optional[str] = None  # User's additional instructions

    # For approve - letterhead config
    lawyer_name: Optional[str] = None
    designation: Optional[str] = None
    enrollment_no: Optional[str] = None
    address: Optional[str] = None
    contact: Optional[str] = None


# ═══════════════════════════════════════════════════════════════════
# HELPER FUNCTIONS
# ═══════════════════════════════════════════════════════════════════

def create_session_id(filename: str) -> str:
    return f"{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}_{Path(filename).stem[:20]}"


def load_session(session_id: str) -> dict:
    session_path = PO3_BASE / session_id
    session_file = session_path / "session.json"
    if not session_file.exists():
        raise HTTPException(404, "Session not found")
    return json.loads(session_file.read_text())


def save_session(session_id: str, data: dict):
    session_path = PO3_BASE / session_id
    session_file = session_path / "session.json"
    data["updated_at"] = datetime.now().isoformat()
    session_file.write_text(json.dumps(data, indent=2, ensure_ascii=False))


def get_current_context(session_id: str) -> str:
    """Get combined LLM context from all documents (initial + additional)"""
    session_path = PO3_BASE / session_id

    # Initial context
    filter_file = session_path / "03_filter" / "llm_context.txt"
    context = filter_file.read_text() if filter_file.exists() else ""

    # Additional documents context
    additional_dir = session_path / "additional_docs"
    if additional_dir.exists():
        for add_filter in sorted(additional_dir.glob("*/03_filter/llm_context.txt")):
            context += f"\n\n=== ADDITIONAL DOCUMENTS ({add_filter.parent.parent.name}) ===\n"
            context += add_filter.read_text()

    return context


def get_current_opinion(session_id: str) -> tuple:
    """Get latest opinion and iteration number"""
    session_path = PO3_BASE / session_id
    session = load_session(session_id)
    iteration = session.get("current_iteration", 1)

    # Check for regenerated opinions first
    regen_file = session_path / "opinions" / f"iteration_{iteration}" / "opinion.md"
    if regen_file.exists():
        return regen_file.read_text(), iteration

    # Fall back to initial opinion
    initial_file = session_path / "04_deepseek" / "opinion.md"
    if initial_file.exists():
        return initial_file.read_text(), 1

    return None, 0


# ═══════════════════════════════════════════════════════════════════
# INITIAL UPLOAD & PROCESS
# ═══════════════════════════════════════════════════════════════════

@router.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    """Upload PDF and split into pages"""
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files accepted")

    pdf_bytes = await file.read()
    session_id = create_session_id(file.filename)
    session_path = PO3_BASE / session_id
    session_path.mkdir(parents=True, exist_ok=True)

    stage1 = SplitPagesStage(session_path)
    result = stage1.run(pdf_bytes, file.filename)

    session_data = {
        "session_id": session_id,
        "created_at": datetime.now().isoformat(),
        "filename": file.filename,
        "total_pages": result["output"]["total_pages"],
        "status": "uploaded",
        "current_iteration": 1,
        "decisions": []
    }
    save_session(session_id, session_data)

    return {
        "session_id": session_id,
        "total_pages": result["output"]["total_pages"],
        "status": "uploaded"
    }


@router.post("/process")
async def process_pipeline(session_id: str = Form(...), language: str = Form("english")):
    """Run OCR and generate initial opinion"""
    session_path = PO3_BASE / session_id
    session = load_session(session_id)

    stage1_file = session_path / "01_split_pages" / "stage_output.json"
    if not stage1_file.exists():
        raise HTTPException(400, "Upload not complete")

    stage1_result = json.loads(stage1_file.read_text())
    image_paths = stage1_result["output"]["image_paths"]

    start = time.time()

    # Stage 2: OCR
    stage2 = GeminiOCRStage(session_path)
    s2 = await stage2.run(image_paths)

    # Stage 3: Filter
    stage3 = FilterStage(session_path)
    s3 = stage3.run(s2)

    # Stage 4: Generate Opinion
    stage4 = DeepSeekStage(session_path)
    s4 = await stage4.run(s3, language)

    # Update session
    session["status"] = "pending_decision"
    session["language"] = language
    save_session(session_id, session)

    return {
        "session_id": session_id,
        "status": "pending_decision",
        "opinion": s4["output"]["opinion"],
        "verdict": s4["output"]["verdict"],
        "iteration": 1,
        "processing_time_seconds": round(time.time() - start, 2)
    }


# ═══════════════════════════════════════════════════════════════════
# DECISION ENDPOINT - THE THREE BUTTONS
# ═══════════════════════════════════════════════════════════════════

@router.post("/decide")
async def make_decision(request: DecisionRequest):
    """
    Handle user decision after viewing opinion.

    Three actions:
    - approve: Generate letterhead PDF for download
    - reject: Regenerate with user's feedback/prompt
    - add_docs: Mark as waiting for additional documents
    """
    session_path = PO3_BASE / request.session_id
    session = load_session(request.session_id)

    if session["status"] not in ["pending_decision", "awaiting_docs"]:
        raise HTTPException(400, f"Cannot decide in status: {session['status']}")

    current_opinion, iteration = get_current_opinion(request.session_id)
    if not current_opinion:
        raise HTTPException(400, "No opinion generated yet")

    decision_stage = DecisionStage(session_path)

    # Record this decision
    decision_record = {
        "iteration": iteration,
        "action": request.action,
        "prompt": request.prompt,
        "timestamp": datetime.now().isoformat()
    }

    # ─────────────────────────────────────────────────────────────
    # ACTION: APPROVE
    # ─────────────────────────────────────────────────────────────
    if request.action == "approve":
        letterhead_config = {
            "lawyer_name": request.lawyer_name or "",
            "designation": request.designation or "Advocate",
            "enrollment_no": request.enrollment_no or "",
            "address": request.address or "",
            "contact": request.contact or ""
        }

        result = await decision_stage.approve(
            opinion=current_opinion,
            config=letterhead_config,
            user_prompt=request.prompt
        )

        session["status"] = "approved"
        session["approved_iteration"] = iteration
        session["letterhead_path"] = result["letterhead_path"]
        decision_record["letterhead_path"] = result["letterhead_path"]
        session["decisions"].append(decision_record)
        save_session(request.session_id, session)

        return {
            "session_id": request.session_id,
            "status": "approved",
            "iteration": iteration,
            "download_url": f"/property-opinion-3/download/{request.session_id}",
            "letterhead_content": result["letterhead_content"]
        }

    # ─────────────────────────────────────────────────────────────
    # ACTION: REJECT (Regenerate with feedback)
    # ─────────────────────────────────────────────────────────────
    elif request.action == "reject":
        if not request.prompt:
            raise HTTPException(400, "Prompt required for rejection - tell us what to change")

        context = get_current_context(request.session_id)

        result = await decision_stage.reject_and_regenerate(
            previous_opinion=current_opinion,
            user_prompt=request.prompt,
            context=context,
            iteration=iteration + 1
        )

        session["status"] = "pending_decision"
        session["current_iteration"] = iteration + 1
        decision_record["new_iteration"] = iteration + 1
        session["decisions"].append(decision_record)
        save_session(request.session_id, session)

        return {
            "session_id": request.session_id,
            "status": "pending_decision",
            "opinion": result["opinion"],
            "verdict": result["verdict"],
            "iteration": iteration + 1,
            "message": "Opinion regenerated based on your feedback"
        }

    # ─────────────────────────────────────────────────────────────
    # ACTION: ADD_DOCS (Request additional documents)
    # ─────────────────────────────────────────────────────────────
    elif request.action == "add_docs":
        session["status"] = "awaiting_docs"
        session["awaiting_docs_prompt"] = request.prompt  # What they want to add/why
        session["decisions"].append(decision_record)
        save_session(request.session_id, session)

        return {
            "session_id": request.session_id,
            "status": "awaiting_docs",
            "iteration": iteration,
            "message": "Ready to receive additional documents",
            "instructions": request.prompt
        }

    else:
        raise HTTPException(400, f"Invalid action: {request.action}")


# ═══════════════════════════════════════════════════════════════════
# ADD ADDITIONAL DOCUMENTS
# ═══════════════════════════════════════════════════════════════════

@router.post("/add-documents")
async def add_documents(
    session_id: str = Form(...),
    files: List[UploadFile] = File(...),
    regenerate: bool = Form(True),
    prompt: Optional[str] = Form(None)
):
    """
    Add additional documents to existing session.
    Processes through OCR pipeline and optionally regenerates opinion.
    """
    session_path = PO3_BASE / session_id
    session = load_session(session_id)

    # Create additional docs folder with timestamp
    add_id = datetime.now().strftime('%Y%m%d_%H%M%S')
    add_path = session_path / "additional_docs" / add_id
    add_path.mkdir(parents=True, exist_ok=True)

    all_image_paths = []

    for file in files:
        if not file.filename.lower().endswith(".pdf"):
            continue

        pdf_bytes = await file.read()

        # Split pages
        stage1 = SplitPagesStage(add_path)
        s1 = stage1.run(pdf_bytes, file.filename)
        all_image_paths.extend(s1["output"]["image_paths"])

    if not all_image_paths:
        raise HTTPException(400, "No valid PDF files provided")

    # OCR
    stage2 = GeminiOCRStage(add_path)
    s2 = await stage2.run(all_image_paths)

    # Filter
    stage3 = FilterStage(add_path)
    s3 = stage3.run(s2)

    # Record addition
    if "additional_docs" not in session:
        session["additional_docs"] = []
    session["additional_docs"].append({
        "id": add_id,
        "files": [f.filename for f in files],
        "pages": len(all_image_paths),
        "added_at": datetime.now().isoformat()
    })

    # Regenerate if requested
    if regenerate:
        current_opinion, iteration = get_current_opinion(session_id)
        full_context = get_current_context(session_id)

        # Get just the new docs context
        new_context = s3["output"]["llm_context"]

        decision_stage = DecisionStage(session_path)
        result = await decision_stage.regenerate_with_new_docs(
            previous_opinion=current_opinion,
            new_docs_context=new_context,
            full_context=full_context,
            user_prompt=prompt or session.get("awaiting_docs_prompt", ""),
            iteration=iteration + 1
        )

        session["status"] = "pending_decision"
        session["current_iteration"] = iteration + 1
        session["decisions"].append({
            "iteration": iteration,
            "action": "added_docs",
            "docs_id": add_id,
            "prompt": prompt,
            "new_iteration": iteration + 1,
            "timestamp": datetime.now().isoformat()
        })
        save_session(session_id, session)

        return {
            "session_id": session_id,
            "status": "pending_decision",
            "docs_added": len(files),
            "pages_added": len(all_image_paths),
            "opinion": result["opinion"],
            "verdict": result["verdict"],
            "iteration": iteration + 1
        }
    else:
        session["status"] = "docs_added"
        save_session(session_id, session)

        return {
            "session_id": session_id,
            "status": "docs_added",
            "docs_added": len(files),
            "pages_added": len(all_image_paths),
            "message": "Documents added. Call /decide to regenerate."
        }


# ═══════════════════════════════════════════════════════════════════
# DOWNLOAD APPROVED LETTERHEAD
# ═══════════════════════════════════════════════════════════════════

@router.get("/download/{session_id}")
async def download_letterhead(session_id: str):
    """Download approved opinion as letterhead PDF"""
    from fastapi.responses import FileResponse

    session = load_session(session_id)

    if session["status"] != "approved":
        raise HTTPException(400, "Opinion not yet approved")

    letterhead_path = session.get("letterhead_path")
    if not letterhead_path or not Path(letterhead_path).exists():
        raise HTTPException(404, "Letterhead file not found")

    return FileResponse(
        path=letterhead_path,
        filename=f"Legal_Opinion_{session_id}.pdf",
        media_type="application/pdf"
    )


# ═══════════════════════════════════════════════════════════════════
# SESSION STATUS & HISTORY
# ═══════════════════════════════════════════════════════════════════

@router.get("/session/{session_id}")
async def get_session_status(session_id: str):
    """Get full session state including all iterations"""
    session = load_session(session_id)
    opinion, iteration = get_current_opinion(session_id)

    return {
        "session_id": session_id,
        "status": session["status"],
        "current_iteration": iteration,
        "filename": session.get("filename"),
        "total_pages": session.get("total_pages"),
        "additional_docs": session.get("additional_docs", []),
        "decisions": session.get("decisions", []),
        "current_opinion": opinion
    }


@router.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "Property Opinion 3 (PO3) with Decision Flow",
        "stages": ["split", "gemini_ocr", "filter", "deepseek", "decision"],
        "actions": ["approve", "reject", "add_docs"]
    }
