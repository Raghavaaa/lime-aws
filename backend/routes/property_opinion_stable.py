"""
Stabilized Property Opinion Routes with Complete OCR Integration
Workflow: Upload → OCR → Extract Text → AI Analysis → Validation → Save
"""
import logging
from typing import Optional, List
from datetime import datetime
from fastapi import APIRouter, HTTPException, status, Depends
from fastapi.responses import Response
from pydantic import BaseModel

from auth.clerk import verify_clerk_token
from database.mongodb import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/property-opinion", tags=["Property Opinion - Stable"])


class GenerateOpinionRequest(BaseModel):
    client_id: str
    files: List[str]  # List of backend file_ids
    specific_concerns: Optional[str] = None


class ValidationRequest(BaseModel):
    checked_title: bool = False
    checked_parties: bool = False
    checked_consideration: bool = False
    checked_encumbrances: bool = False
    checked_compliance: bool = False
    overall_confidence: str = "medium"
    notes: str = ""


@router.post("/generate")
async def generate_property_opinion(
    request: GenerateOpinionRequest,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Generate property opinion using OCR-extracted text from uploaded files
    
    Complete workflow:
    1. Fetch OCR text from MongoDB for all file_ids
    2. Combine all text
    3. Send to DeepSeek AI for analysis
    4. Return structured opinion
    """
    lawyer_id = current_lawyer["lawyer_id"]
    
    try:
        logger.info(f"Generating property opinion for lawyer={lawyer_id}, files={request.files}")
        
        # Get database
        db = await get_db()
        
        # Step 1: Fetch OCR text from all uploaded files
        ocr_texts = []
        total_chars = 0
        
        for file_id in request.files:
            upload_doc = await db.uploads.find_one({"file_id": file_id})
            
            if upload_doc:
                ocr_text = upload_doc.get("ocr_text", "")
                if ocr_text:
                    ocr_texts.append(f"\n\n=== Document: {upload_doc.get('filename', 'Unknown')} ===\n\n{ocr_text}")
                    total_chars += len(ocr_text)
                    logger.info(f"Loaded OCR text for {file_id}: {len(ocr_text)} chars")
                else:
                    logger.warning(f"No OCR text found for {file_id}")
        
        if total_chars == 0:
            raise HTTPException(
                status_code=400,
                detail="No OCR text available. Please wait for OCR processing to complete."
            )
        
        combined_text = "\n\n".join(ocr_texts)
        logger.info(f"Combined OCR text: {total_chars:,} characters from {len(request.files)} files")
        
        # Step 2: Generate AI opinion using DeepSeek directly
        import httpx
        import os
        
        # Build comprehensive query
        query = f"""
You are a property lawyer. Analyze this property document and provide a comprehensive legal opinion.

DOCUMENT TEXT ({total_chars:,} characters extracted from {len(request.files)} document(s)):

{combined_text[:50000]}

{f"SPECIFIC CONCERNS FROM LAWYER: {request.specific_concerns}" if request.specific_concerns else ""}

Provide a DETAILED property legal opinion covering:

1. PROPERTY IDENTIFICATION
   - Exact location, survey numbers, measurements
   - Property type and description

2. PARTIES TO TRANSACTION
   - All vendors (sellers) with details
   - All purchasers (buyers) with details

3. TITLE & OWNERSHIP
   - Current ownership status
   - Chain of title
   - Seller's legal capacity

4. TRANSACTION DETAILS
   - Sale consideration amount
   - Payment terms
   - Agreement date
   - Registration status

5. LEGAL COMPLIANCE
   - Registration Act compliance
   - Stamp duty payment
   - Required approvals (RERA, BDA)
   - Documentation status

6. ENCUMBRANCES & RISKS
   - Mortgages or liens
   - Pending litigation
   - Revenue records
   - Red flags or concerns

7. RECOMMENDATIONS
   - Due diligence checklist
   - Documents to verify
   - Risk mitigation steps
   - Action items

Provide a professional, detailed opinion (minimum 1000 words).
"""
        
        # Call DeepSeek API directly (more reliable than external service)
        deepseek_api_key = os.getenv("DEEPSEEK_API_KEY", "")
        if not deepseek_api_key:
            raise HTTPException(
                status_code=500,
                detail="DEEPSEEK_API_KEY not configured. Please set environment variable."
            )
        
        # Direct DeepSeek API call
        async with httpx.AsyncClient(timeout=180.0) as client:
            deepseek_response = await client.post(
                "https://api.deepseek.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {deepseek_api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": "deepseek-chat",
                    "messages": [
                        {
                            "role": "system",
                            "content": "You are a property lawyer specializing in Indian property law. Provide detailed, professional legal opinions."
                        },
                        {
                            "role": "user",
                            "content": query
                        }
                    ],
                    "temperature": 0.3,
                    "max_tokens": 4000
                }
            )
            
            if deepseek_response.status_code != 200:
                error_text = deepseek_response.text
                logger.error(f"DeepSeek API error: {error_text}")
                raise HTTPException(status_code=500, detail=f"AI service error: {error_text}")
            
            deepseek_data = deepseek_response.json()
            opinion_content = deepseek_data["choices"][0]["message"]["content"]
            tokens_used = deepseek_data.get("usage", {}).get("total_tokens", 0)
            ai_data = {"answer": opinion_content, "tokens": tokens_used, "model": "deepseek-chat"}
        
        # Step 3: Create draft in database
        draft_id = f"draft_{int(datetime.utcnow().timestamp())}"
        opinion_id = f"opinion_{int(datetime.utcnow().timestamp())}"
        
        draft_doc = {
            "draft_id": draft_id,
            "opinion_id": opinion_id,
            "lawyer_id": lawyer_id,
            "client_id": request.client_id,
            "file_ids": request.files,
            "content": opinion_content,
            "opinion": opinion_content,  # Also store as 'opinion' for frontend compatibility
            "source_text_chars": total_chars,
            "tokens_used": ai_data.get("tokens", 0),
            "model": ai_data.get("model", "deepseek-chat"),
            "created_at": datetime.utcnow(),
            "status": "draft",
            "validated": False
        }
        
        await db.property_opinions.insert_one(draft_doc)
        
        logger.info(f"Opinion draft created: {draft_id}, {len(opinion_content)} chars")
        
        return {
            "draft_id": draft_id,
            "opinion_id": opinion_id,  # Frontend expects this
            "opinion": opinion_content,  # Frontend expects 'opinion' field
            "content": opinion_content,
            "source_text_chars": total_chars,
            "files_analyzed": len(request.files),
            "created_at": draft_doc["created_at"].isoformat(),
            "tokens_used": ai_data.get("tokens", 0)
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Opinion generation failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate opinion: {str(e)}"
        )


@router.post("/{draft_id}/validate")
async def validate_opinion(
    draft_id: str,
    validation: ValidationRequest,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """
    Lawyer validates the property opinion
    """
    lawyer_id = current_lawyer["lawyer_id"]
    
    try:
        db = await get_db()
        
        # Update draft with validation
        result = await db.property_opinions.update_one(
            {"draft_id": draft_id, "lawyer_id": lawyer_id},
            {"$set": {
                "validated": True,
                "validation": validation.dict(),
                "validated_at": datetime.utcnow(),
                "status": "validated"
            }}
        )
        
        if result.matched_count == 0:
            raise HTTPException(status_code=404, detail="Draft not found")
        
        logger.info(f"Opinion {draft_id} validated by {lawyer_id}")
        
        return {
            "draft_id": draft_id,
            "validated": True,
            "confidence": validation.overall_confidence
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Validation failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{draft_id}/pdf")
async def download_opinion_pdf(
    draft_id: str,
    current_lawyer: dict = Depends(verify_clerk_token)
):
    """Generate and download PDF of opinion"""
    lawyer_id = current_lawyer["lawyer_id"]
    
    try:
        db = await get_db()
        draft = await db.property_opinions.find_one({
            "draft_id": draft_id,
            "lawyer_id": lawyer_id
        })
        
        if not draft:
            raise HTTPException(status_code=404, detail="Draft not found")
        
        # Generate simple PDF (can enhance with reportlab later)
        from reportlab.lib.pagesizes import letter
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet
        from io import BytesIO
        
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        styles = getSampleStyleSheet()
        story = []
        
        # Title
        title = Paragraph("PROPERTY LEGAL OPINION", styles['Title'])
        story.append(title)
        story.append(Spacer(1, 12))
        
        # Metadata
        meta_text = f"""
        <b>Draft ID:</b> {draft_id}<br/>
        <b>Generated:</b> {draft.get('created_at', datetime.utcnow()).strftime('%Y-%m-%d %H:%M:%S')}<br/>
        <b>Status:</b> {'Lawyer Validated ✓' if draft.get('validated') else 'Draft'}<br/>
        <b>Files Analyzed:</b> {len(draft.get('file_ids', []))}<br/>
        <b>Characters Analyzed:</b> {draft.get('source_text_chars', 0):,}<br/>
        """
        meta = Paragraph(meta_text, styles['Normal'])
        story.append(meta)
        story.append(Spacer(1, 20))
        
        # Opinion content
        content = draft.get('content', 'No content')
        # Convert to paragraphs
        for para in content.split('\n\n'):
            if para.strip():
                p = Paragraph(para.replace('\n', '<br/>'), styles['Normal'])
                story.append(p)
                story.append(Spacer(1, 12))
        
        doc.build(story)
        buffer.seek(0)
        
        return Response(
            content=buffer.getvalue(),
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="property_opinion_{draft_id}.pdf"'
            }
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"PDF generation failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))





