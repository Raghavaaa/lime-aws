"""
Property Opinion Workflow - State Machine Implementation
Handles: Upload → Opinion → Decision (Approve/Reject/Request More) → Letterhead
"""

import logging
import uuid
import os
import httpx
from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form
from fastapi.responses import FileResponse
from pydantic import BaseModel
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.units import inch

from auth.clerk import verify_clerk_token
from db import get_client

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/property-opinion", tags=["Property Opinion Workflow"])

# DeepSeek API config
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")


# ─────────────────────────────────────────────────────────────
# MODELS
# ─────────────────────────────────────────────────────────────

class ApproveRequest(BaseModel):
    session_id: str
    lawyer_name: Optional[str] = None
    designation: Optional[str] = "Advocate"
    enrollment_no: Optional[str] = None
    address: Optional[str] = None
    contact: Optional[str] = None


class RejectRequest(BaseModel):
    session_id: str
    reason: str
    modification_prompt: str


class RequestMoreDocsRequest(BaseModel):
    session_id: str
    requested_docs: List[str]
    additional_notes: Optional[str] = None


# ─────────────────────────────────────────────────────────────
# DATABASE HELPERS
# ─────────────────────────────────────────────────────────────

async def get_db():
    client = get_client()
    return client.legalindia


async def get_session(session_id: str, tenant_id: str):
    db = await get_db()
    session = await db.property_opinions.find_one({
        "session_id": session_id,
        "tenant_id": tenant_id
    })
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


# ─────────────────────────────────────────────────────────────
# OCR & LLM HELPERS
# ─────────────────────────────────────────────────────────────

async def run_ocr(file_path: str) -> str:
    """Run OCR on document using pdfplumber or pymupdf"""
    try:
        # Try pdfplumber first (better for text PDFs)
        import pdfplumber
        text_parts = []
        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)

        if text_parts:
            return "\n\n".join(text_parts)

        # Fallback to pymupdf
        import fitz
        doc = fitz.open(file_path)
        text_parts = []
        for page in doc:
            text_parts.append(page.get_text())
        doc.close()
        return "\n\n".join(text_parts)

    except Exception as e:
        logger.error(f"OCR failed for {file_path}: {e}")
        return ""


async def generate_opinion_llm(context: str, prompt_type: str = "initial", **kwargs) -> dict:
    """Generate opinion using DeepSeek API"""
    if not DEEPSEEK_API_KEY:
        raise HTTPException(status_code=500, detail="DEEPSEEK_API_KEY not configured")

    # Build prompt based on type
    if prompt_type == "initial":
        system_prompt = "You are a property lawyer specializing in Indian property law. Provide detailed, professional legal opinions."
        user_prompt = f"""Analyze this property document and provide a comprehensive legal opinion.

DOCUMENT TEXT:
{context[:50000]}

Provide a DETAILED property legal opinion covering:

1. PROPERTY IDENTIFICATION - Location, survey numbers, measurements
2. PARTIES TO TRANSACTION - Vendors and purchasers
3. TITLE & OWNERSHIP - Current status, chain of title
4. TRANSACTION DETAILS - Consideration, payment terms, registration
5. LEGAL COMPLIANCE - Registration Act, stamp duty, approvals
6. ENCUMBRANCES & RISKS - Mortgages, litigation, red flags
7. RECOMMENDATIONS - Due diligence, documents to verify

At the end, provide a VERDICT (choose one):
- SAFE_TO_BUY: No significant issues found
- PROCEED_WITH_CAUTION: Minor issues that can be resolved
- HIGH_RISK: Significant concerns requiring attention
- DO_NOT_BUY: Critical issues, transaction not recommended

Provide a professional opinion (minimum 800 words)."""

    elif prompt_type == "rejection":
        previous = kwargs.get("previous_opinion", "")
        reason = kwargs.get("rejection_reason", "")
        modification = kwargs.get("modification_prompt", "")
        system_prompt = "You are a property lawyer. Revise the opinion based on feedback."
        user_prompt = f"""Previous opinion needs revision.

PREVIOUS OPINION:
{previous[:20000]}

FEEDBACK/CHANGES REQUESTED:
{reason}
{modification}

ORIGINAL DOCUMENTS:
{context[:30000]}

Please provide a REVISED opinion addressing the feedback. Include updated VERDICT at the end."""

    elif prompt_type == "additional_docs":
        previous = kwargs.get("previous_opinion", "")
        new_docs = kwargs.get("new_documents_context", "")
        notes = kwargs.get("additional_notes", "")
        system_prompt = "You are a property lawyer. Update opinion with new documents."
        user_prompt = f"""Update the property opinion with newly provided documents.

PREVIOUS OPINION:
{previous[:20000]}

NEW DOCUMENTS PROVIDED:
{new_docs[:20000]}

{f"NOTES: {notes}" if notes else ""}

ALL DOCUMENTS:
{context[:30000]}

Provide an UPDATED opinion incorporating the new documents. Include VERDICT at the end."""

    else:
        system_prompt = "You are a property lawyer."
        user_prompt = context[:50000]

    try:
        async with httpx.AsyncClient(timeout=180.0) as client:
            response = await client.post(
                "https://api.deepseek.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": "deepseek-chat",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    "temperature": 0.3,
                    "max_tokens": 4000
                }
            )

            if response.status_code != 200:
                logger.error(f"DeepSeek API error: {response.text}")
                raise HTTPException(status_code=500, detail="AI service error")

            data = response.json()
            opinion_text = data["choices"][0]["message"]["content"]
            verdict = extract_verdict(opinion_text)

            return {
                "opinion": opinion_text,
                "verdict": verdict,
                "tokens": data.get("usage", {}).get("total_tokens", 0)
            }

    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="AI service timeout")
    except Exception as e:
        logger.error(f"LLM generation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


def extract_verdict(opinion: str) -> str:
    """Extract verdict from opinion text"""
    opinion_upper = opinion.upper()
    if "DO_NOT_BUY" in opinion_upper or "DO NOT BUY" in opinion_upper:
        return "DO_NOT_BUY"
    if "HIGH_RISK" in opinion_upper or "HIGH RISK" in opinion_upper:
        return "HIGH_RISK"
    if "PROCEED_WITH_CAUTION" in opinion_upper or "PROCEED WITH CAUTION" in opinion_upper:
        return "PROCEED_WITH_CAUTION"
    if "SAFE_TO_BUY" in opinion_upper or "SAFE TO BUY" in opinion_upper:
        return "SAFE_TO_BUY"
    return "PENDING"


def generate_pdf(content: str, pdf_path: str, config: dict) -> str:
    """Generate letterhead PDF from opinion content"""
    os.makedirs(os.path.dirname(pdf_path), exist_ok=True)

    doc = SimpleDocTemplate(pdf_path, pagesize=A4,
                           leftMargin=0.75*inch, rightMargin=0.75*inch,
                           topMargin=0.75*inch, bottomMargin=0.75*inch)

    styles = getSampleStyleSheet()

    # Custom styles
    header_style = ParagraphStyle('Header', parent=styles['Heading1'],
                                   fontSize=14, alignment=1, spaceAfter=6)
    subheader_style = ParagraphStyle('SubHeader', parent=styles['Normal'],
                                      fontSize=10, alignment=1, spaceAfter=12)
    body_style = ParagraphStyle('Body', parent=styles['Normal'],
                                 fontSize=10, leading=14, spaceAfter=8)

    story = []

    # Letterhead
    lawyer_name = config.get('lawyer_name', 'Advocate')
    designation = config.get('designation', 'Advocate')
    enrollment = config.get('enrollment_no', '')

    story.append(Paragraph(f"<b>{lawyer_name}</b>", header_style))
    story.append(Paragraph(f"{designation}", subheader_style))
    if enrollment:
        story.append(Paragraph(f"Enrollment No: {enrollment}", subheader_style))
    story.append(Spacer(1, 0.3*inch))

    # Title
    story.append(Paragraph("<b>PROPERTY LEGAL OPINION</b>", header_style))
    story.append(Paragraph(f"Date: {datetime.utcnow().strftime('%d %B %Y')}", subheader_style))
    story.append(Spacer(1, 0.2*inch))

    # Content - split by paragraphs
    paragraphs = content.split('\n\n')
    for para in paragraphs:
        if para.strip():
            # Handle headers (lines starting with ** or #)
            clean_para = para.replace('**', '').replace('##', '').replace('#', '').strip()
            if para.strip().startswith('**') or para.strip().startswith('#'):
                story.append(Paragraph(f"<b>{clean_para}</b>", body_style))
            else:
                # Replace single newlines with <br/>
                clean_para = clean_para.replace('\n', '<br/>')
                story.append(Paragraph(clean_para, body_style))

    story.append(Spacer(1, 0.5*inch))
    story.append(Paragraph(f"<b>{lawyer_name}</b>", body_style))
    story.append(Paragraph(designation, body_style))

    doc.build(story)
    return pdf_path


# ─────────────────────────────────────────────────────────────
# INITIAL UPLOAD & GENERATE
# ─────────────────────────────────────────────────────────────

@router.post("/upload")
async def upload_documents(
    files: List[UploadFile] = File(...),
    current_user: dict = Depends(verify_clerk_token)
):
    """
    Upload documents and create new session.
    Returns session_id for subsequent operations.
    """
    tenant_id = current_user["clerk_user_id"]
    session_id = str(uuid.uuid4())

    try:
        db = await get_db()

        # Create upload directory
        upload_dir = f"uploads/property_opinions/{tenant_id}/{session_id}"
        os.makedirs(upload_dir, exist_ok=True)

        # Process uploaded files
        documents = []
        for file in files:
            file_path = f"{upload_dir}/{file.filename}"
            with open(file_path, "wb") as f:
                content = await file.read()
                f.write(content)

            documents.append({
                "filename": file.filename,
                "doc_type": "unknown",  # Will be classified by OCR
                "upload_path": file_path,
                "ocr_text": "",  # Will be filled after OCR
                "uploaded_at": datetime.utcnow()
            })

        # Create session document
        session_doc = {
            "session_id": session_id,
            "tenant_id": tenant_id,
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow(),
            "documents": {
                "initial": documents,
                "additional": []
            },
            "opinions": [],
            "approved_opinion": None,
            "status": "draft",
            "current_iteration": 0
        }

        await db.property_opinions.insert_one(session_doc)

        return {
            "success": True,
            "session_id": session_id,
            "files_uploaded": len(documents),
            "filenames": [d["filename"] for d in documents]
        }

    except Exception as e:
        logger.error(f"Upload failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/ocr/{session_id}")
async def process_ocr(
    session_id: str,
    current_user: dict = Depends(verify_clerk_token)
):
    """
    Run OCR on uploaded documents.
    """
    tenant_id = current_user["clerk_user_id"]

    try:
        db = await get_db()
        session = await get_session(session_id, tenant_id)

        # Run OCR on initial documents
        for i, doc in enumerate(session["documents"]["initial"]):
            if not doc.get("ocr_text"):
                ocr_text = await run_ocr(doc["upload_path"])
                await db.property_opinions.update_one(
                    {"session_id": session_id},
                    {"$set": {f"documents.initial.{i}.ocr_text": ocr_text}}
                )

        return {"success": True, "message": "OCR processing complete"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"OCR failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/generate/{session_id}")
async def generate_opinion(
    session_id: str,
    current_user: dict = Depends(verify_clerk_token)
):
    """
    Generate initial opinion from uploaded documents.
    """
    tenant_id = current_user["clerk_user_id"]

    try:
        db = await get_db()
        session = await get_session(session_id, tenant_id)

        # Build context from all documents
        context_parts = []
        for doc in session["documents"]["initial"]:
            if doc.get("ocr_text"):
                context_parts.append(f"=== {doc['filename']} ===\n{doc['ocr_text']}")

        full_context = "\n\n".join(context_parts)

        # Generate opinion
        result = await generate_opinion_llm(full_context, prompt_type="initial")

        # Create opinion record
        opinion_record = {
            "iteration": 1,
            "generated_at": datetime.utcnow(),
            "prompt_used": "initial",
            "llm_context": full_context[:5000],  # Store truncated for reference
            "raw_opinion": result["opinion"],
            "verdict": result.get("verdict", extract_verdict(result["opinion"])),
            "decision": {"action": "pending"}
        }

        # Update session
        await db.property_opinions.update_one(
            {"session_id": session_id},
            {
                "$push": {"opinions": opinion_record},
                "$set": {
                    "current_iteration": 1,
                    "status": "pending_decision",
                    "updated_at": datetime.utcnow()
                }
            }
        )

        return {
            "success": True,
            "session_id": session_id,
            "iteration": 1,
            "opinion_text": result["opinion"],
            "verdict": opinion_record["verdict"]
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Opinion generation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─────────────────────────────────────────────────────────────
# DECISION ENDPOINTS
# ─────────────────────────────────────────────────────────────

@router.post("/approve")
async def approve_opinion(
    request: ApproveRequest,
    current_user: dict = Depends(verify_clerk_token)
):
    """
    Approve current opinion and generate letterhead PDF.
    """
    tenant_id = current_user["clerk_user_id"]

    try:
        db = await get_db()
        session = await get_session(request.session_id, tenant_id)

        if session["status"] == "approved":
            return {
                "success": True,
                "message": "Already approved",
                "download_url": f"/api/property-opinion/download/{request.session_id}"
            }

        current_iteration = session["current_iteration"]
        current_opinion = session["opinions"][current_iteration - 1]["raw_opinion"]

        # Generate letterhead PDF
        pdf_path = f"uploads/property_opinions/{tenant_id}/{request.session_id}/Property_Opinion.pdf"
        config = {
            "lawyer_name": request.lawyer_name or "Advocate",
            "designation": request.designation or "Advocate",
            "enrollment_no": request.enrollment_no or ""
        }
        generate_pdf(current_opinion, pdf_path, config)
        logger.info(f"Generated PDF: {pdf_path}")

        # Update session
        await db.property_opinions.update_one(
            {"session_id": request.session_id},
            {
                "$set": {
                    f"opinions.{current_iteration - 1}.decision": {
                        "action": "approved",
                        "decided_at": datetime.utcnow()
                    },
                    "approved_opinion": {
                        "iteration": current_iteration,
                        "approved_at": datetime.utcnow(),
                        "letterhead_path": pdf_path,
                        "final_text": current_opinion,
                        "config": config
                    },
                    "status": "approved",
                    "updated_at": datetime.utcnow()
                }
            }
        )

        return {
            "success": True,
            "message": "Opinion approved",
            "download_url": f"/api/property-opinion/download/{request.session_id}",
            "pdf_path": pdf_path
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Approval failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/reject")
async def reject_opinion(
    request: RejectRequest,
    current_user: dict = Depends(verify_clerk_token)
):
    """
    Reject current opinion and regenerate with feedback.
    """
    tenant_id = current_user["clerk_user_id"]

    try:
        db = await get_db()
        session = await get_session(request.session_id, tenant_id)

        current_iteration = session["current_iteration"]
        previous_opinion = session["opinions"][current_iteration - 1]["raw_opinion"]

        # Build context
        context_parts = []
        for doc in session["documents"]["initial"] + session["documents"]["additional"]:
            if doc.get("ocr_text"):
                context_parts.append(f"=== {doc['filename']} ===\n{doc['ocr_text']}")
        full_context = "\n\n".join(context_parts)

        # Generate new opinion with rejection feedback
        result = await generate_opinion_llm(
            full_context,
            prompt_type="rejection",
            previous_opinion=previous_opinion,
            rejection_reason=request.reason,
            modification_prompt=request.modification_prompt
        )

        # Update previous iteration's decision
        await db.property_opinions.update_one(
            {"session_id": request.session_id},
            {
                "$set": {
                    f"opinions.{current_iteration - 1}.decision": {
                        "action": "rejected",
                        "decided_at": datetime.utcnow(),
                        "rejection_reason": request.reason,
                        "modification_prompt": request.modification_prompt
                    }
                }
            }
        )

        # Add new iteration
        new_iteration = {
            "iteration": current_iteration + 1,
            "generated_at": datetime.utcnow(),
            "prompt_used": "rejection",
            "llm_context": full_context[:5000],
            "raw_opinion": result["opinion"],
            "verdict": result.get("verdict", extract_verdict(result["opinion"])),
            "decision": {"action": "pending"}
        }

        await db.property_opinions.update_one(
            {"session_id": request.session_id},
            {
                "$push": {"opinions": new_iteration},
                "$set": {
                    "current_iteration": current_iteration + 1,
                    "updated_at": datetime.utcnow()
                }
            }
        )

        return {
            "success": True,
            "session_id": request.session_id,
            "iteration": current_iteration + 1,
            "opinion_text": result["opinion"],
            "verdict": new_iteration["verdict"]
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Rejection failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/request-more-docs")
async def request_more_docs(
    request: RequestMoreDocsRequest,
    current_user: dict = Depends(verify_clerk_token)
):
    """
    Mark session as waiting for additional documents.
    """
    tenant_id = current_user["clerk_user_id"]

    try:
        db = await get_db()
        session = await get_session(request.session_id, tenant_id)

        current_iteration = session["current_iteration"]

        # Update decision
        await db.property_opinions.update_one(
            {"session_id": request.session_id},
            {
                "$set": {
                    f"opinions.{current_iteration - 1}.decision": {
                        "action": "request_more",
                        "decided_at": datetime.utcnow(),
                        "requested_docs": request.requested_docs,
                        "additional_notes": request.additional_notes
                    },
                    "status": "awaiting_docs",
                    "updated_at": datetime.utcnow()
                }
            }
        )

        return {
            "success": True,
            "session_id": request.session_id,
            "status": "awaiting_docs",
            "requested_docs": request.requested_docs
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Request more docs failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/add-documents/{session_id}")
async def add_documents(
    session_id: str,
    files: List[UploadFile] = File(...),
    regenerate: bool = Form(True),
    current_user: dict = Depends(verify_clerk_token)
):
    """
    Add additional documents and optionally regenerate opinion.
    """
    tenant_id = current_user["clerk_user_id"]

    try:
        db = await get_db()
        session = await get_session(session_id, tenant_id)

        current_iteration = session["current_iteration"]
        upload_dir = f"uploads/property_opinions/{tenant_id}/{session_id}"

        # Process new files
        new_docs = []
        for file in files:
            file_path = f"{upload_dir}/{file.filename}"
            with open(file_path, "wb") as f:
                content = await file.read()
                f.write(content)

            # Run OCR
            ocr_text = await run_ocr(file_path)

            new_docs.append({
                "filename": file.filename,
                "doc_type": "additional",
                "upload_path": file_path,
                "ocr_text": ocr_text,
                "uploaded_at": datetime.utcnow(),
                "added_in_iteration": current_iteration + 1
            })

        # Add to session
        await db.property_opinions.update_one(
            {"session_id": session_id},
            {"$push": {"documents.additional": {"$each": new_docs}}}
        )

        if not regenerate:
            return {
                "success": True,
                "session_id": session_id,
                "documents_added": len(new_docs)
            }

        # Regenerate opinion with all documents
        session = await get_session(session_id, tenant_id)  # Refresh
        previous_opinion = session["opinions"][current_iteration - 1]["raw_opinion"]

        # Build contexts
        context_parts = []
        for doc in session["documents"]["initial"] + session["documents"]["additional"]:
            if doc.get("ocr_text"):
                context_parts.append(f"=== {doc['filename']} ===\n{doc['ocr_text']}")
        full_context = "\n\n".join(context_parts)

        new_docs_context = "\n\n".join([
            f"=== {doc['filename']} ===\n{doc['ocr_text']}"
            for doc in new_docs if doc.get("ocr_text")
        ])

        # Get additional notes from previous decision
        additional_notes = session["opinions"][current_iteration - 1].get("decision", {}).get("additional_notes", "")

        # Generate new opinion
        result = await generate_opinion_llm(
            full_context,
            prompt_type="additional_docs",
            previous_opinion=previous_opinion,
            new_documents_context=new_docs_context,
            additional_notes=additional_notes
        )

        # Add new iteration
        new_iteration = {
            "iteration": current_iteration + 1,
            "generated_at": datetime.utcnow(),
            "prompt_used": "additional_docs",
            "llm_context": full_context[:5000],
            "raw_opinion": result["opinion"],
            "verdict": result.get("verdict", extract_verdict(result["opinion"])),
            "decision": {"action": "pending"}
        }

        await db.property_opinions.update_one(
            {"session_id": session_id},
            {
                "$push": {"opinions": new_iteration},
                "$set": {
                    "current_iteration": current_iteration + 1,
                    "status": "pending_decision",
                    "updated_at": datetime.utcnow()
                }
            }
        )

        return {
            "success": True,
            "session_id": session_id,
            "iteration": current_iteration + 1,
            "opinion_text": result["opinion"],
            "verdict": new_iteration["verdict"],
            "documents_added": len(new_docs)
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Add documents failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─────────────────────────────────────────────────────────────
# UTILITY ENDPOINTS
# ─────────────────────────────────────────────────────────────

@router.get("/session/{session_id}")
async def get_session_state(
    session_id: str,
    current_user: dict = Depends(verify_clerk_token)
):
    """
    Get full session state including all iterations.
    """
    tenant_id = current_user["clerk_user_id"]

    try:
        session = await get_session(session_id, tenant_id)

        # Get current opinion
        current_opinion = None
        current_verdict = None
        if session["opinions"]:
            latest = session["opinions"][-1]
            current_opinion = latest["raw_opinion"]
            current_verdict = latest.get("verdict")

        # Get requested docs if awaiting
        requested_docs = []
        if session["status"] == "awaiting_docs" and session["opinions"]:
            decision = session["opinions"][-1].get("decision", {})
            requested_docs = decision.get("requested_docs", [])

        return {
            "session_id": session_id,
            "status": session["status"],
            "current_iteration": session["current_iteration"],
            "current_opinion": current_opinion,
            "current_verdict": current_verdict,
            "requested_docs": requested_docs,
            "documents": {
                "initial": [{"filename": d["filename"]} for d in session["documents"]["initial"]],
                "additional": [{"filename": d["filename"]} for d in session["documents"]["additional"]]
            },
            "history": [
                {
                    "iteration": op["iteration"],
                    "generated_at": op["generated_at"].isoformat() if isinstance(op["generated_at"], datetime) else op["generated_at"],
                    "verdict": op.get("verdict"),
                    "decision": op.get("decision", {}).get("action", "pending")
                }
                for op in session["opinions"]
            ],
            "approved": session.get("approved_opinion") is not None
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get session failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/download/{session_id}")
async def download_letterhead(
    session_id: str,
    current_user: dict = Depends(verify_clerk_token)
):
    """
    Download approved opinion as letterhead PDF.
    """
    tenant_id = current_user["clerk_user_id"]

    try:
        session = await get_session(session_id, tenant_id)

        if not session.get("approved_opinion"):
            raise HTTPException(status_code=400, detail="Opinion not yet approved")

        pdf_path = session["approved_opinion"].get("letterhead_path")

        if not pdf_path or not os.path.exists(pdf_path):
            # Return the text content as fallback
            return {
                "success": True,
                "content": session["approved_opinion"]["final_text"],
                "message": "PDF not available, returning text content"
            }

        return FileResponse(
            pdf_path,
            media_type="application/pdf",
            filename=f"property_opinion_{session_id[:8]}.pdf"
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Download failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/list")
async def list_sessions(
    status: Optional[str] = None,
    limit: int = 20,
    current_user: dict = Depends(verify_clerk_token)
):
    """
    List all property opinion sessions for the user.
    """
    tenant_id = current_user["clerk_user_id"]

    try:
        db = await get_db()

        query = {"tenant_id": tenant_id}
        if status:
            query["status"] = status

        sessions = await db.property_opinions.find(query).sort("updated_at", -1).limit(limit).to_list(length=limit)

        return {
            "sessions": [
                {
                    "session_id": s["session_id"],
                    "status": s["status"],
                    "current_iteration": s["current_iteration"],
                    "created_at": s["created_at"].isoformat() if isinstance(s["created_at"], datetime) else s["created_at"],
                    "updated_at": s["updated_at"].isoformat() if isinstance(s["updated_at"], datetime) else s["updated_at"],
                    "files": [d["filename"] for d in s["documents"]["initial"]]
                }
                for s in sessions
            ]
        }

    except Exception as e:
        logger.error(f"List sessions failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
