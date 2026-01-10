"""
Regenerate Opinion - Use existing OCR text to generate new opinion
Useful for testing template changes without re-running OCR
"""
import logging
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from datetime import datetime
from db import get_client
import httpx
import os

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/regenerate", tags=["Regenerate"])


class RegenerateRequest(BaseModel):
    draft_id: str  # Existing draft ID to use OCR from


@router.post("/opinion")
async def regenerate_opinion(request: RegenerateRequest):
    """Regenerate opinion using existing OCR text"""
    
    client = get_client()
    db = client.legalindia
    
    # Get existing opinion to extract OCR text
    existing = await db.property_opinions.find_one({"draft_id": request.draft_id})
    
    if not existing:
        raise HTTPException(status_code=404, detail=f"Opinion {request.draft_id} not found")
    
    # Get the file IDs and fetch OCR text
    file_ids = existing.get("file_ids", existing.get("files", []))
    
    if not file_ids:
        raise HTTPException(status_code=400, detail="No files associated with this opinion")
    
    # Collect OCR text from uploads collection (where it's actually stored)
    ocr_texts = []
    for file_id in file_ids:
        # Try uploads collection first
        file_doc = await db.uploads.find_one({"file_id": file_id})
        if file_doc and file_doc.get("ocr_text"):
            ocr_texts.append(file_doc["ocr_text"])
        else:
            # Fallback to storage collection
            file_doc = await db.storage.find_one({"file_id": file_id})
            if file_doc and file_doc.get("ocr_text"):
                ocr_texts.append(file_doc["ocr_text"])
    
    if not ocr_texts:
        raise HTTPException(status_code=400, detail="No OCR text found for these files")
    
    combined_text = "\n\n".join(ocr_texts)
    total_chars = len(combined_text)
    
    logger.info(f"Regenerating opinion for {request.draft_id} with {total_chars} chars")
    
    # Use NEW template
    from services.secret_prompts import secret_prompts, PromptModule
    
    system_prompt = secret_prompts.get_prompt(PromptModule.PROPERTY_OPINION)
    if not system_prompt:
        system_prompt = "You are a senior property lawyer in India."
    
    # STRICT TEMPLATE REQUIREMENT
    template_instruction = """
Legal Opinion – Property Document Verification

START with a good greeting welcome note.

Analyze the following documents carefully and prepare a professional legal opinion. Some may be in Kannada; translate them accurately into English before analysis. The opinion must be clear, formal, and between 700 and 1000 words. Avoid special characters or bullet points.

Documents for Review (check in this sequence):
1. Sale Deed
2. Encumbrance Certificate (EC)
3. Khata Certificate and Extract
4. Tax Paid Receipts
5. Record of Rights (RTC)
6. Betterment Charges Receipt
7. DC Conversion Order
8. Legal Heirship Certificate
9. CTS Extract

Instructions:

PARAGRAPH 1 - PROPERTY OWNERS (with header):
Begin by listing the names of the current owner or owners as shown in the Sale Deed and supporting records. List each name VERTICALLY (one per line).

PARAGRAPH 2 - PROPERTY SCHEDULE (with header):
List the schedule of the property (survey number, location, extent, boundaries).

PARAGRAPH 3 - CHRONOLOGY OF EVENTS (with header):
Mention all important years and dates that appear in the documents, such as registration, tax payments, khata transfer, and DC conversion. Get as many dates and events as possible and list the events ONE BY ONE VERTICALLY.

SUBSEQUENT PARAGRAPHS (each with header):
- Examine each document and verify the chain of ownership, accuracy, and completeness. Note any missing or inconsistent documents.
- Check whether the property has been legally converted for non-agricultural use and whether all statutory dues and betterment charges are paid.
- Where inheritance applies, confirm the validity of the Legal Heirship Certificate and whether all heirs have transferred their rights.
- Verify the Encumbrance Certificate to ensure there are no pending loans, claims, or encumbrances.

SCORING SYSTEM:
- If proper Sale Deed is present: 50% confidence level
- If EC or Tax Paid receipts present: 75% confidence level
- Request any documents not furnished

CONCLUSION (with header):
Provide a clear summary stating whether the ownership and title appear valid and whether the property is suitable for sale, mortgage, or investment. Mention any missing documents or risks briefly.

IMPORTANT:
- Each paragraph MUST have a header
- Use professional, factual, and neutral tone
- The opinion should read like a formal legal report
- Balanced, complete, and suitable for institutional use
- NO special characters or bullet points
"""
    
    query = f"""
You are a property lawyer. Analyze this document.

{template_instruction}

DOCUMENT TEXT:
{combined_text[:55000]}

CRITICAL RULES - DO NOT VIOLATE:
1. NO asterisks ** or * anywhere
2. NO bullet points • or -
3. NO markdown formatting
4. Plain text ONLY with paragraph headers
5. 700-1000 words
6. Follow the structure EXACTLY as instructed above
"""
    
    # Call DeepSeek
    deepseek_api_key = os.getenv("DEEPSEEK_API_KEY", "")
    if not deepseek_api_key:
        raise HTTPException(status_code=500, detail="DEEPSEEK_API_KEY not configured")
    
    async with httpx.AsyncClient(timeout=120.0) as http_client:
        deepseek_response = await http_client.post(
            "https://api.deepseek.com/chat/completions",
            headers={
                "Authorization": f"Bearer {deepseek_api_key}",
                "Content-Type": "application/json"
            },
            json={
                "model": "deepseek-chat",
                "messages": [
                    {
                        "role": "system",
                        "content": system_prompt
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
            raise HTTPException(status_code=500, detail=f"AI error: {error_text}")
        
        deepseek_data = deepseek_response.json()
        opinion_content = deepseek_data["choices"][0]["message"]["content"]
        tokens = deepseek_data.get("usage", {}).get("total_tokens", 0)
    
    # Create new draft
    new_draft_id = f"draft_{int(datetime.utcnow().timestamp())}"
    
    draft_doc = {
        "draft_id": new_draft_id,
        "lawyer_id": existing.get("lawyer_id"),
        "client_id": existing.get("client_id"),
        "files": file_ids,
        "content": opinion_content,
        "source_text_chars": total_chars,
        "tokens_used": tokens,
        "model": "deepseek",
        "created_at": datetime.utcnow(),
        "status": "draft",
        "validated": False,
        "regenerated_from": request.draft_id
    }
    
    await db.property_opinions.insert_one(draft_doc)
    
    logger.info(f"Regenerated opinion: {new_draft_id}, {len(opinion_content)} chars")
    
    return {
        "success": True,
        "draft_id": new_draft_id,
        "old_draft_id": request.draft_id,
        "content": opinion_content,
        "length": len(opinion_content),
        "word_count": len(opinion_content.split()),
        "tokens_used": tokens,
        "message": "Opinion regenerated with new template"
    }

