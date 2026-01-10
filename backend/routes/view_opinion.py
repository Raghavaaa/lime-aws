"""
Simple Opinion Viewer - Direct HTML display
No authentication needed for development
"""
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from db import get_client

router = APIRouter(prefix="/view", tags=["View"])


@router.get("/opinion/{draft_id}", response_class=HTMLResponse)
async def view_opinion_html(draft_id: str):
    """View opinion as simple HTML page"""
    client = get_client()
    db = client.legalindia
    
    opinion = await db.property_opinions.find_one({"draft_id": draft_id})
    
    if not opinion:
        return "<h1>Opinion not found</h1>"
    
    content = opinion.get('content', '')
    source_chars = opinion.get('source_text_chars', 0)
    tokens = opinion.get('tokens_used', 0)
    created = opinion.get('created_at', '')
    
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Property Opinion - {draft_id}</title>
        <style>
            body {{
                font-family: system-ui, -apple-system, sans-serif;
                max-width: 900px;
                margin: 40px auto;
                padding: 20px;
                line-height: 1.6;
                background: #f9fafb;
            }}
            .header {{
                background: white;
                padding: 30px;
                border-radius: 8px;
                box-shadow: 0 1px 3px rgba(0,0,0,0.1);
                margin-bottom: 20px;
            }}
            .header h1 {{
                margin: 0 0 10px 0;
                color: #1a1a1a;
            }}
            .metadata {{
                color: #666;
                font-size: 14px;
            }}
            .content {{
                background: white;
                padding: 40px;
                border-radius: 8px;
                box-shadow: 0 1px 3px rgba(0,0,0,0.1);
                white-space: pre-wrap;
                font-size: 15px;
            }}
            .badge {{
                display: inline-block;
                padding: 4px 12px;
                background: #10b981;
                color: white;
                border-radius: 4px;
                font-size: 12px;
                margin-right: 8px;
            }}
        </style>
    </head>
    <body>
        <div class="header">
            <h1>Property Legal Opinion</h1>
            <div class="metadata">
                <span class="badge">✓ Generated</span>
                <strong>Draft ID:</strong> {draft_id}<br/>
                <strong>Created:</strong> {created}<br/>
                <strong>Source Text:</strong> {source_chars:,} characters analyzed<br/>
                <strong>Tokens Used:</strong> {tokens:,}<br/>
                <strong>Opinion Length:</strong> {len(content):,} characters
            </div>
        </div>
        <div class="content">{content}</div>
    </body>
    </html>
    """
    
    return html


@router.get("/latest", response_class=HTMLResponse)
async def view_latest_opinion():
    """View most recent opinion"""
    client = get_client()
    db = client.legalindia
    
    opinion = await db.property_opinions.find_one(
        sort=[('created_at', -1)]
    )
    
    if not opinion:
        return "<h1>No opinions found</h1>"
    
    draft_id = opinion.get('draft_id')
    
    # Redirect to specific opinion
    return f'<script>window.location.href="/api/view/opinion/{draft_id}"</script>'


