"""
Drafting Routes - Document Generation API

Connects the 4-gene drafting architecture to FastAPI endpoints.
- GENE 1: Court Persistence
- GENE 2: Form Fill
- GENE 3: Template Fusion
- GENE 4: Output Render
"""

from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Query, Depends
from fastapi.responses import Response, StreamingResponse
from typing import Optional, List, Dict, Any
from pydantic import BaseModel
import logging
import io
import os

# Import drafting modules
from modules.drafting import (
    CourtManager,
    FormManager,
    TemplateFusion,
    DocumentRenderer,
    get_court_database,
    DocumentType,
    FormData,
    Court,
    CourtType,
    ContextType,
    LawyerLetterhead
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/drafting", tags=["drafting"])

# Initialize module instances
court_manager = CourtManager()
form_manager = FormManager()
template_fusion = TemplateFusion()
document_renderer = DocumentRenderer()
court_database = get_court_database()


# ============================================================================
# PYDANTIC MODELS
# ============================================================================

class CourtCreate(BaseModel):
    """Request model for creating a court."""
    type: str
    hierarchy: List[str]
    display_name: str
    format_profile: str = "generic"


class ContextUpload(BaseModel):
    """Request model for context upload."""
    slot: int
    type: str = "text"
    content: str
    source_file: Optional[str] = None


class GenerateRequest(BaseModel):
    """Request model for document generation."""
    document_type: str
    form_data: Dict[str, Any]
    court_id: Optional[str] = None
    format: str = "docx"
    use_llm: bool = False


class PreviewRequest(BaseModel):
    """Request model for document preview."""
    document_type: str
    form_data: Dict[str, Any]
    court_id: Optional[str] = None


# ============================================================================
# DOCUMENT TYPES
# ============================================================================

@router.get("/documents/types")
async def get_document_types():
    """Get all available document types."""
    try:
        types = form_manager.get_all_document_types()
        return {
            "success": True,
            "types": types
        }
    except Exception as e:
        logger.error(f"Error getting document types: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/documents/{doc_type}/fields")
async def get_document_fields(doc_type: str):
    """Get form fields for a specific document type."""
    try:
        # Convert string to DocumentType enum
        try:
            document_type = DocumentType(doc_type)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid document type: {doc_type}")

        fields = form_manager.get_form_fields(document_type)
        return {
            "success": True,
            "document_type": doc_type,
            "fields": fields
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting fields for {doc_type}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# COURTS
# ============================================================================

@router.get("/courts")
async def get_saved_courts(lawyer_id: str = Query(default="default")):
    """Get saved courts for a lawyer."""
    try:
        courts = court_manager.get_courts(lawyer_id)
        return {
            "success": True,
            "courts": [c.to_dict() for c in courts]
        }
    except Exception as e:
        logger.error(f"Error getting courts: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/courts")
async def save_court(court_data: CourtCreate, lawyer_id: str = Query(default="default")):
    """Save a new court for a lawyer."""
    try:
        # Create court object
        court = court_manager.create_court(
            court_type=CourtType(court_data.type),
            hierarchy=court_data.hierarchy,
            display_name=court_data.display_name,
            format_profile=court_data.format_profile
        )

        # Save to profile
        saved_court = court_manager.save_court(lawyer_id, court)

        return {
            "success": True,
            "court": saved_court.to_dict()
        }
    except Exception as e:
        logger.error(f"Error saving court: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/courts/{court_id}")
async def delete_court(court_id: str, lawyer_id: str = Query(default="default")):
    """Delete a saved court."""
    try:
        success = court_manager.delete_court(lawyer_id, court_id)
        return {"success": success}
    except Exception as e:
        logger.error(f"Error deleting court: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/courts/db/search")
async def search_courts(
    query: str = Query(default=""),
    category: Optional[str] = None,
    state: Optional[str] = None,
    limit: int = Query(default=20, le=100)
):
    """Search the court database."""
    try:
        from modules.drafting.court_database import CourtCategory

        # Convert category string to enum if provided
        cat_enum = None
        if category:
            try:
                cat_enum = CourtCategory(category)
            except ValueError:
                pass

        results = court_database.search(
            query=query,
            category=cat_enum,
            state=state,
            limit=limit
        )

        return {
            "success": True,
            "query": query,
            "count": len(results),
            "courts": [c.to_dict() for c in results]
        }
    except Exception as e:
        logger.error(f"Error searching courts: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/courts/db/categories")
async def get_court_categories():
    """Get all court categories."""
    try:
        categories = court_database.get_categories()
        return {
            "success": True,
            "categories": categories
        }
    except Exception as e:
        logger.error(f"Error getting categories: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/courts/db/states")
async def get_states(category: Optional[str] = None):
    """Get states, optionally filtered by court category."""
    try:
        from modules.drafting.court_database import CourtCategory

        cat_enum = None
        if category:
            try:
                cat_enum = CourtCategory(category)
            except ValueError:
                pass

        states = court_database.get_states(cat_enum)
        return {
            "success": True,
            "states": states
        }
    except Exception as e:
        logger.error(f"Error getting states: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/courts/db/stats")
async def get_court_stats():
    """Get court database statistics."""
    try:
        stats = court_database.get_stats()
        return {
            "success": True,
            "stats": stats
        }
    except Exception as e:
        logger.error(f"Error getting stats: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# CONTEXT MANAGEMENT (5-slot panel)
# ============================================================================

@router.get("/context")
async def get_all_contexts():
    """Get all context slots."""
    try:
        contexts = form_manager.get_all_contexts()
        return {
            "success": True,
            "slots": [
                ctx.to_dict() if ctx else None
                for ctx in contexts
            ]
        }
    except Exception as e:
        logger.error(f"Error getting contexts: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/context/{slot}")
async def get_context_slot(slot: int):
    """Get a specific context slot (1-5)."""
    try:
        if slot < 1 or slot > 5:
            raise HTTPException(status_code=400, detail="Slot must be between 1 and 5")

        context = form_manager.get_context(slot)
        return {
            "success": True,
            "slot": slot,
            "context": context.to_dict() if context else None
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting context slot {slot}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/context/upload")
async def upload_context(
    slot: int = Form(...),
    content_type: str = Form(default="text"),
    content: str = Form(default=""),
    file: Optional[UploadFile] = File(None)
):
    """Upload context to a slot."""
    try:
        if slot < 1 or slot > 5:
            raise HTTPException(status_code=400, detail="Slot must be between 1 and 5")

        source_file = None
        final_content = content

        # Handle file upload
        if file:
            source_file = file.filename
            file_content = await file.read()

            # Extract text based on file type
            if file.filename.endswith('.txt'):
                final_content = file_content.decode('utf-8')
            elif file.filename.endswith('.pdf'):
                # Try to extract text from PDF
                try:
                    import pdfplumber
                    pdf_bytes = io.BytesIO(file_content)
                    with pdfplumber.open(pdf_bytes) as pdf:
                        pages_text = []
                        for page in pdf.pages:
                            text = page.extract_text()
                            if text:
                                pages_text.append(text)
                        final_content = "\n\n".join(pages_text)
                except Exception as pdf_err:
                    logger.warning(f"PDF extraction failed: {pdf_err}")
                    final_content = f"[PDF file: {file.filename}]"
            else:
                final_content = f"[File: {file.filename}]"

        # Add context to slot
        context_item = form_manager.add_context(
            slot=slot,
            context_type=ContextType(content_type),
            content=final_content,
            source_file=source_file
        )

        # Extract variables from content
        extracted = form_manager.extract_variables_from_context(context_item)

        return {
            "success": True,
            "slot": slot,
            "context": context_item.to_dict(),
            "extracted_variables": extracted
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading context: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/context/{slot}")
async def clear_context_slot(slot: int):
    """Clear a context slot."""
    try:
        if slot < 1 or slot > 5:
            raise HTTPException(status_code=400, detail="Slot must be between 1 and 5")

        success = form_manager.clear_context(slot)
        return {"success": success, "slot": slot}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error clearing context slot {slot}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/context")
async def clear_all_contexts():
    """Clear all context slots."""
    try:
        form_manager.clear_all_contexts()
        return {"success": True}
    except Exception as e:
        logger.error(f"Error clearing all contexts: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# DOCUMENT GENERATION
# ============================================================================

@router.post("/preview")
async def preview_document(request: PreviewRequest):
    """Generate document preview (text only)."""
    try:
        # Convert document type
        try:
            document_type = DocumentType(request.document_type)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid document type: {request.document_type}")

        # Process form data
        form_data = form_manager.process_form_data(document_type, request.form_data)

        # Merge extracted variables from context
        form_data = form_manager.merge_extracted_variables(form_data)

        # Get court if specified
        court = None
        if request.court_id:
            court_entry = court_database.get_by_id(request.court_id)
            if court_entry:
                court = Court(
                    id=court_entry.id,
                    display_name=court_entry.display_name,
                    format_profile="generic"
                )

        # Get context content
        context_content = []
        for ctx in form_manager.get_all_contexts():
            if ctx:
                context_content.append(ctx.content)

        # Fuse template
        content = template_fusion.fuse_template(
            document_type=document_type,
            form_data=form_data,
            court=court,
            context_content=context_content
        )

        # Generate preview
        preview = document_renderer.render_preview(content)

        return {
            "success": True,
            "preview": preview,
            "content": content
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating preview: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/generate")
async def generate_document(request: GenerateRequest):
    """Generate and download document."""
    try:
        # Convert document type
        try:
            document_type = DocumentType(request.document_type)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid document type: {request.document_type}")

        # Process form data
        form_data = form_manager.process_form_data(document_type, request.form_data)

        # Merge extracted variables from context
        form_data = form_manager.merge_extracted_variables(form_data)

        # Get court and format profile
        court = None
        format_profile = None
        if request.court_id:
            court_entry = court_database.get_by_id(request.court_id)
            if court_entry:
                court = Court(
                    id=court_entry.id,
                    display_name=court_entry.display_name,
                    format_profile="generic"
                )
                format_profile = court_manager.get_format_profile(court.format_profile)

        # Get context content
        context_content = []
        for ctx in form_manager.get_all_contexts():
            if ctx:
                context_content.append(ctx.content)

        # LLM enhancement (optional)
        enhanced_fields = {}
        if request.use_llm:
            try:
                enhanced_fields = await template_fusion.enhance_with_llm(
                    document_type=document_type,
                    form_data=form_data,
                    context_content=context_content,
                    court=court
                )
            except Exception as llm_err:
                logger.warning(f"LLM enhancement failed: {llm_err}")

        # Fuse template
        if enhanced_fields:
            content = template_fusion.fuse_template_with_llm(
                document_type=document_type,
                form_data=form_data,
                court=court,
                context_content=context_content,
                enhanced_fields=enhanced_fields
            )
        else:
            content = template_fusion.fuse_template(
                document_type=document_type,
                form_data=form_data,
                court=court,
                context_content=context_content
            )

        # Generate filename
        filename = f"{document_type.value}_{form_data.date or 'draft'}"

        # Render document
        file_bytes, output_filename = document_renderer.render(
            content=content,
            format=request.format,
            filename=filename,
            format_profile=format_profile
        )

        # Determine content type
        content_type_map = {
            "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "pdf": "application/pdf",
            "txt": "text/plain"
        }
        content_type = content_type_map.get(request.format, "application/octet-stream")

        # Return file as streaming response
        return StreamingResponse(
            io.BytesIO(file_bytes),
            media_type=content_type,
            headers={
                "Content-Disposition": f"attachment; filename={output_filename}"
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating document: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/formats")
async def get_available_formats():
    """Get available output formats."""
    try:
        formats = document_renderer.get_available_formats()
        return {
            "success": True,
            "formats": formats
        }
    except Exception as e:
        logger.error(f"Error getting formats: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# HEALTH CHECK
# ============================================================================

@router.get("/health")
async def drafting_health():
    """Check drafting module health."""
    try:
        stats = court_database.get_stats()
        formats = document_renderer.get_available_formats()
        doc_types = form_manager.get_all_document_types()

        return {
            "status": "healthy",
            "version": "1.0.0",
            "court_database": stats,
            "available_formats": formats,
            "document_types": len(doc_types),
            "genes": {
                "gene1_court_persistence": "active",
                "gene2_form_fill": "active",
                "gene3_template_fusion": "active",
                "gene4_output_render": "active"
            }
        }
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return {
            "status": "unhealthy",
            "error": str(e)
        }
