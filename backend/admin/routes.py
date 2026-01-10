"""
Admin Routes - Add unified control panel
"""
from pathlib import Path
from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get("/unified", response_class=HTMLResponse)
async def unified_control_panel():
    """
    Unified control panel - ONE window for everything
    Access at: http://localhost:1001/api/admin/unified
    """
    html_path = Path(__file__).parent / "static" / "unified_control.html"
    
    if not html_path.exists():
        return HTMLResponse(content="<h1>Panel not found</h1>", status_code=404)
    
    with open(html_path, "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())
