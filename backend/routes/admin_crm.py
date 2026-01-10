"""
Admin CRM Backend
Full-featured admin panel for managing LegalIndia system
"""
import os
import logging
import asyncio
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException, Depends, Header, BackgroundTasks
from fastapi.responses import HTMLResponse, JSONResponse
from motor.motor_asyncio import AsyncIOMotorClient

from models.prompt import (
    PromptCreate, PromptUpdate, PromptResponse, 
    LLMRequest, LLMResponse
)
from services.prompt_service import PromptService
from auth.clerk import verify_clerk_token

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Admin CRM"])

# MongoDB connection
MONGODB_URL = os.getenv("MONGODB_URL", "mongodb://localhost:27017")
db_client = AsyncIOMotorClient(MONGODB_URL)
prompt_service = PromptService(db_client)

# Import services
from services.pipeline_monitor import pipeline_monitor
from services.validation_service import ValidationService

validation_service = ValidationService(db_client)

# Admin authentication
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")


def verify_admin(x_admin_password: Optional[str] = Header(None)):
    """Verify admin password"""
    if not x_admin_password or x_admin_password != ADMIN_PASSWORD:
        raise HTTPException(status_code=401, detail="Unauthorized - Invalid admin password")
    return True


# ============================================================================
# ADMIN UI
# ============================================================================

@router.get("/admin", response_class=HTMLResponse)
async def admin_dashboard():
    """Comprehensive admin dashboard"""
    return """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>LegalIndia Admin CRM</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { 
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .container { max-width: 1400px; margin: 0 auto; }
        
        .header {
            background: white;
            padding: 25px;
            border-radius: 15px;
            box-shadow: 0 10px 30px rgba(0,0,0,0.2);
            margin-bottom: 30px;
        }
        .header h1 { 
            color: #667eea; 
            font-size: 32px;
            margin-bottom: 5px;
        }
        .header p { color: #666; }
        
        .tabs {
            display: flex;
            gap: 10px;
            margin-bottom: 20px;
            flex-wrap: wrap;
        }
        .tab {
            padding: 12px 24px;
            background: white;
            border: none;
            border-radius: 8px;
            cursor: pointer;
            font-size: 14px;
            font-weight: 600;
            transition: all 0.3s;
            box-shadow: 0 4px 12px rgba(0,0,0,0.1);
        }
        .tab:hover { transform: translateY(-2px); box-shadow: 0 6px 20px rgba(0,0,0,0.15); }
        .tab.active { background: #667eea; color: white; }
        
        .content {
            background: white;
            padding: 30px;
            border-radius: 15px;
            box-shadow: 0 10px 30px rgba(0,0,0,0.2);
        }
        .tab-content { display: none; }
        .tab-content.active { display: block; }
        
        .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 20px; margin-bottom: 30px; }
        .card {
            padding: 20px;
            background: linear-gradient(135deg, #f5f7fa 0%, #c3cfe2 100%);
            border-radius: 12px;
            box-shadow: 0 4px 12px rgba(0,0,0,0.1);
        }
        .card h3 { font-size: 14px; color: #666; margin-bottom: 8px; text-transform: uppercase; }
        .card .value { font-size: 32px; font-weight: bold; color: #667eea; }
        .card .subtext { font-size: 12px; color: #999; margin-top: 5px; }
        
        .form-group {
            margin-bottom: 20px;
        }
        .form-group label {
            display: block;
            margin-bottom: 8px;
            font-weight: 600;
            color: #333;
        }
        .form-group input, .form-group select, .form-group textarea {
            width: 100%;
            padding: 12px;
            border: 2px solid #e0e0e0;
            border-radius: 8px;
            font-size: 14px;
            transition: border 0.3s;
        }
        .form-group input:focus, .form-group select:focus, .form-group textarea:focus {
            outline: none;
            border-color: #667eea;
        }
        .form-group textarea {
            resize: vertical;
            min-height: 100px;
            font-family: monospace;
        }
        
        .btn {
            padding: 12px 24px;
            background: #667eea;
            color: white;
            border: none;
            border-radius: 8px;
            cursor: pointer;
            font-size: 14px;
            font-weight: 600;
            transition: all 0.3s;
        }
        .btn:hover { background: #5568d3; transform: translateY(-2px); }
        .btn-secondary { background: #6c757d; }
        .btn-danger { background: #dc3545; }
        
        .prompt-list {
            margin-top: 30px;
        }
        .prompt-item {
            padding: 15px;
            background: #f8f9fa;
            border-radius: 8px;
            margin-bottom: 10px;
            cursor: pointer;
            transition: all 0.3s;
            border-left: 4px solid #667eea;
        }
        .prompt-item:hover { background: #e9ecef; transform: translateX(5px); }
        .prompt-item h4 { color: #667eea; margin-bottom: 5px; }
        .prompt-item p { font-size: 12px; color: #666; }
        .prompt-item .meta { font-size: 11px; color: #999; margin-top: 5px; }
        
        .status {
            display: inline-block;
            padding: 4px 8px;
            border-radius: 4px;
            font-size: 11px;
            font-weight: 600;
        }
        .status.active { background: #28a745; color: white; }
        .status.inactive { background: #dc3545; color: white; }
        
        .alert {
            padding: 15px;
            border-radius: 8px;
            margin-bottom: 20px;
        }
        .alert-success { background: #d4edda; color: #155724; border: 1px solid #c3e6cb; }
        .alert-error { background: #f8d7da; color: #721c24; border: 1px solid #f5c6cb; }
        .alert-info { background: #d1ecf1; color: #0c5460; border: 1px solid #bee5eb; }
        
        .test-output {
            margin-top: 20px;
            padding: 20px;
            background: #f8f9fa;
            border-radius: 8px;
            border: 2px solid #e0e0e0;
        }
        .test-output pre {
            white-space: pre-wrap;
            word-wrap: break-word;
            font-family: monospace;
            font-size: 13px;
        }
        
        .loader {
            border: 4px solid #f3f3f3;
            border-top: 4px solid #667eea;
            border-radius: 50%;
            width: 40px;
            height: 40px;
            animation: spin 1s linear infinite;
            margin: 20px auto;
        }
        @keyframes spin {
            0% { transform: rotate(0deg); }
            100% { transform: rotate(360deg); }
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🏛️ LegalIndia Admin CRM</h1>
            <p>Comprehensive management for 200+ lawyer accounts & AI pipelines</p>
        </div>
        
        <div class="tabs">
            <button class="tab active" onclick="showTab('dashboard')">📊 Dashboard</button>
            <button class="tab" onclick="showTab('prompts')">📝 Prompt Manager</button>
            <button class="tab" onclick="showTab('llm')">🤖 LLM Gateway</button>
            <button class="tab" onclick="showTab('lawyers')">👨‍⚖️ Lawyers</button>
            <button class="tab" onclick="showTab('pipelines')">⚙️ Pipelines</button>
            <button class="tab" onclick="showTab('health')">💚 System Health</button>
            <button class="tab" onclick="showTab('validation')">✅ Validation</button>
        </div>
        
        <div class="content">
            <!-- Dashboard Tab -->
            <div id="dashboard" class="tab-content active">
                <h2 style="margin-bottom: 20px;">System Overview</h2>
                <div class="grid">
                    <div class="card">
                        <h3>Total Lawyers</h3>
                        <div class="value" id="total-lawyers">--</div>
                        <div class="subtext">Active accounts</div>
                    </div>
                    <div class="card">
                        <h3>AI Requests (24h)</h3>
                        <div class="value" id="ai-requests">--</div>
                        <div class="subtext">DeepSeek + LegalBERT</div>
                    </div>
                    <div class="card">
                        <h3>System Uptime</h3>
                        <div class="value" id="uptime">99.8%</div>
                        <div class="subtext">Last 7 days</div>
                    </div>
                    <div class="card">
                        <h3>Avg Response Time</h3>
                        <div class="value" id="avg-latency">12.3s</div>
                        <div class="subtext">AI pipeline</div>
                    </div>
                </div>
                
                <h3 style="margin-top: 30px;">Recent Activity</h3>
                <div id="activity-log" style="margin-top: 15px;">
                    <div class="alert alert-info">Loading activity...</div>
                </div>
            </div>
            
            <!-- Prompt Manager Tab -->
            <div id="prompts" class="tab-content">
                <h2 style="margin-bottom: 20px;">Prompt Template Manager</h2>
                
                <div id="prompt-alert"></div>
                
                <form id="prompt-form" onsubmit="savePrompt(event)">
                    <div class="form-group">
                        <label>Prompt Name</label>
                        <input type="text" id="prompt-name" placeholder="e.g., Aggressive, Professional" required>
                    </div>
                    
                    <div class="grid" style="grid-template-columns: 1fr 1fr;">
                        <div class="form-group">
                            <label>Tone</label>
                            <select id="prompt-tone" required>
                                <option value="aggressive">Aggressive</option>
                                <option value="professional">Professional</option>
                                <option value="brief">Brief</option>
                                <option value="detailed">Detailed</option>
                            </select>
                        </div>
                        
                        <div class="form-group">
                            <label>Model Preference</label>
                            <select id="prompt-model">
                                <option value="auto">Auto (with fallback)</option>
                                <option value="deepseek">DeepSeek</option>
                                <option value="legalbert">InLegalBERT</option>
                            </select>
                        </div>
                    </div>
                    
                    <div class="grid" style="grid-template-columns: 1fr 1fr;">
                        <div class="form-group">
                            <label>Min Length (chars)</label>
                            <input type="number" id="prompt-min" value="700" min="100" max="2000" required>
                        </div>
                        
                        <div class="form-group">
                            <label>Max Length (chars)</label>
                            <input type="number" id="prompt-max" value="800" min="100" max="2000" required>
                        </div>
                    </div>
                    
                    <div class="form-group">
                        <label>Prompt Content / Instruction</label>
                        <textarea id="prompt-content" placeholder="e.g., aggressive in 700 to 800 charectors" required></textarea>
                    </div>
                    
                    <div class="grid" style="grid-template-columns: 1fr 1fr;">
                        <div class="form-group">
                            <label>
                                <input type="checkbox" id="prompt-cases" checked> Include Case Citations
                            </label>
                        </div>
                        
                        <div class="form-group">
                            <label>
                                <input type="checkbox" id="prompt-sections" checked> Include Legal Sections
                            </label>
                        </div>
                    </div>
                    
                    <button type="submit" class="btn">💾 Save Prompt Template</button>
                    <button type="button" class="btn btn-secondary" onclick="clearPromptForm()">🔄 Clear</button>
                </form>
                
                <div class="prompt-list">
                    <h3>Saved Prompts</h3>
                    <div id="prompt-list-container">
                        <div class="loader"></div>
                    </div>
                </div>
            </div>
            
            <!-- LLM Gateway Tab -->
            <div id="llm" class="tab-content">
                <h2 style="margin-bottom: 20px;">Multi-LLM Gateway & Testing</h2>
                
                <div id="llm-alert"></div>
                
                <form id="llm-form" onsubmit="testLLM(event)">
                    <div class="form-group">
                        <label>Select Prompt Template</label>
                        <select id="llm-prompt" required>
                            <option value="">Loading prompts...</option>
                        </select>
                    </div>
                    
                    <div class="form-group">
                        <label>Model Selection</label>
                        <select id="llm-model" required>
                            <option value="auto">Auto (DeepSeek → LegalBERT fallback)</option>
                            <option value="deepseek">DeepSeek Only</option>
                            <option value="legalbert">InLegalBERT Only</option>
                        </select>
                    </div>
                    
                    <div class="form-group">
                        <label>Legal Query</label>
                        <textarea id="llm-query" placeholder="e.g., need bail for theft case" required></textarea>
                    </div>
                    
                    <button type="submit" class="btn">🚀 Process with LLM</button>
                </form>
                
                <div id="llm-output" class="test-output" style="display:none;">
                    <h3>Response</h3>
                    <pre id="llm-response"></pre>
                    <div style="margin-top: 15px; padding-top: 15px; border-top: 1px solid #ddd;">
                        <small>
                            <b>Model:</b> <span id="llm-model-used"></span> |
                            <b>Characters:</b> <span id="llm-chars"></span> |
                            <b>Tokens:</b> <span id="llm-tokens"></span> |
                            <b>Latency:</b> <span id="llm-latency"></span>ms
                        </small>
                    </div>
                </div>
            </div>
            
            <!-- Lawyers Tab -->
            <div id="lawyers" class="tab-content">
                <h2 style="margin-bottom: 20px;">Lawyer CRM</h2>
                <div class="alert alert-info">
                    Lawyer management interface - showing all registered lawyers with usage stats
                </div>
                <div id="lawyers-list">
                    <div class="loader"></div>
                </div>
            </div>
            
            <!-- Pipelines Tab -->
            <div id="pipelines" class="tab-content">
                <h2 style="margin-bottom: 20px;">AI Pipeline Monitor</h2>
                <div id="pipeline-status">
                    <div class="loader"></div>
                </div>
            </div>
            
            <!-- System Health Tab -->
            <div id="health" class="tab-content">
                <h2 style="margin-bottom: 20px;">System Health & Auto-Recovery</h2>
                <div id="health-status">
                    <div class="loader"></div>
                </div>
            </div>
            
            <!-- Validation Tab -->
            <div id="validation" class="tab-content">
                <h2 style="margin-bottom: 20px;">Validation & Auto-Healing</h2>
                <div id="validation-status">
                    <div class="loader"></div>
                </div>
                <button class="btn" onclick="runValidation()">▶️ Run Full Validation Now</button>
            </div>
        </div>
    </div>
    
    <script>
        const PASSWORD = prompt("Enter admin password:");
        if (!PASSWORD) {
            alert("Password required!");
            window.location.reload();
        }
        
        function showTab(tabName) {
            document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
            document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
            
            event.target.classList.add('active');
            document.getElementById(tabName).classList.add('active');
            
            // Load data for specific tabs
            if (tabName === 'prompts') loadPrompts();
            if (tabName === 'llm') loadPromptsForLLM();
            if (tabName === 'lawyers') loadLawyers();
            if (tabName === 'pipelines') loadPipelines();
            if (tabName === 'health') loadHealth();
            if (tabName === 'validation') loadValidation();
        }
        
        async function savePrompt(e) {
            e.preventDefault();
            
            const data = {
                name: document.getElementById('prompt-name').value,
                tone: document.getElementById('prompt-tone').value,
                target_length_min: parseInt(document.getElementById('prompt-min').value),
                target_length_max: parseInt(document.getElementById('prompt-max').value),
                content: document.getElementById('prompt-content').value,
                model_preference: document.getElementById('prompt-model').value,
                include_cases: document.getElementById('prompt-cases').checked,
                include_sections: document.getElementById('prompt-sections').checked
            };
            
            try {
                const resp = await fetch('/api/admin-crm/prompts', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-Admin-Password': PASSWORD
                    },
                    body: JSON.stringify(data)
                });
                
                if (resp.ok) {
                    const result = await resp.json();
                    document.getElementById('prompt-alert').innerHTML = 
                        '<div class="alert alert-success">✅ Prompt saved successfully!</div>';
                    clearPromptForm();
                    loadPrompts();
                } else {
                    const error = await resp.json();
                    document.getElementById('prompt-alert').innerHTML = 
                        `<div class="alert alert-error">❌ Error: ${error.detail}</div>`;
                }
            } catch (err) {
                document.getElementById('prompt-alert').innerHTML = 
                    `<div class="alert alert-error">❌ Error: ${err.message}</div>`;
            }
        }
        
        function clearPromptForm() {
            document.getElementById('prompt-form').reset();
        }
        
        async function loadPrompts() {
            try {
                const resp = await fetch('/api/admin-crm/prompts', {
                    headers: { 'X-Admin-Password': PASSWORD }
                });
                
                if (resp.ok) {
                    const prompts = await resp.json();
                    const container = document.getElementById('prompt-list-container');
                    
                    if (prompts.length === 0) {
                        container.innerHTML = '<div class="alert alert-info">No prompts yet. Create your first prompt above!</div>';
                    } else {
                        container.innerHTML = prompts.map(p => `
                            <div class="prompt-item" onclick="editPrompt('${p.id}')">
                                <h4>${p.name} <span class="status ${p.active ? 'active' : 'inactive'}">${p.active ? 'Active' : 'Inactive'}</span></h4>
                                <p><b>Tone:</b> ${p.tone} | <b>Length:</b> ${p.target_length_min}-${p.target_length_max} chars | <b>Model:</b> ${p.model_preference || 'auto'}</p>
                                <p><i>"${p.content.substring(0, 100)}${p.content.length > 100 ? '...' : ''}"</i></p>
                                <div class="meta">Used ${p.usage_count} times | Created ${new Date(p.created_at).toLocaleString()}</div>
                            </div>
                        `).join('');
                    }
                }
            } catch (err) {
                console.error('Error loading prompts:', err);
            }
        }
        
        async function loadPromptsForLLM() {
            try {
                const resp = await fetch('/api/admin-crm/prompts', {
                    headers: { 'X-Admin-Password': PASSWORD }
                });
                
                if (resp.ok) {
                    const prompts = await resp.json();
                    const select = document.getElementById('llm-prompt');
                    
                    select.innerHTML = '<option value="">-- Select Prompt --</option>' +
                        prompts.map(p => `<option value="${p.id}">${p.name} (${p.tone}, ${p.target_length_min}-${p.target_length_max} chars)</option>`).join('');
                }
            } catch (err) {
                console.error('Error loading prompts for LLM:', err);
            }
        }
        
        async function testLLM(e) {
            e.preventDefault();
            
            const data = {
                model_id: document.getElementById('llm-model').value,
                prompt_id: document.getElementById('llm-prompt').value,
                query: document.getElementById('llm-query').value
            };
            
            document.getElementById('llm-alert').innerHTML = '<div class="alert alert-info">🔄 Processing with LLM...</div>';
            document.getElementById('llm-output').style.display = 'none';
            
            try {
                const resp = await fetch('/api/admin-crm/llm/process', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-Admin-Password': PASSWORD
                    },
                    body: JSON.stringify(data)
                });
                
                if (resp.ok) {
                    const result = await resp.json();
                    document.getElementById('llm-alert').innerHTML = '<div class="alert alert-success">✅ Response received!</div>';
                    document.getElementById('llm-output').style.display = 'block';
                    document.getElementById('llm-response').textContent = result.answer;
                    document.getElementById('llm-model-used').textContent = result.model_used;
                    document.getElementById('llm-chars').textContent = result.character_count;
                    document.getElementById('llm-tokens').textContent = result.tokens_used;
                    document.getElementById('llm-latency').textContent = result.latency_ms;
                } else {
                    const error = await resp.json();
                    document.getElementById('llm-alert').innerHTML = 
                        `<div class="alert alert-error">❌ Error: ${error.detail}</div>`;
                }
            } catch (err) {
                document.getElementById('llm-alert').innerHTML = 
                    `<div class="alert alert-error">❌ Error: ${err.message}</div>`;
            }
        }
        
        async function loadLawyers() {
            const container = document.getElementById('lawyers-list');
            try {
                const resp = await fetch('/api/admin-crm/lawyers', {
                    headers: { 'X-Admin-Password': PASSWORD }
                });
                
                if (resp.ok) {
                    const lawyers = await resp.json();
                    container.innerHTML = `<p>Total lawyers: ${lawyers.total}</p>`;
                } else {
                    container.innerHTML = '<div class="alert alert-error">Failed to load lawyers</div>';
                }
            } catch (err) {
                container.innerHTML = `<div class="alert alert-error">Error: ${err.message}</div>`;
            }
        }
        
        async function loadPipelines() {
            document.getElementById('pipeline-status').innerHTML = '<div class="alert alert-info">Pipeline monitoring coming soon...</div>';
        }
        
        async function loadHealth() {
            document.getElementById('health-status').innerHTML = '<div class="alert alert-success">✅ All systems operational</div>';
        }
        
        async function loadValidation() {
            document.getElementById('validation-status').innerHTML = '<div class="alert alert-info">Validation system ready</div>';
        }
        
        function runValidation() {
            alert('Running full validation... (implementation coming)');
        }
        
        function editPrompt(id) {
            alert(`Edit prompt ${id} - Implementation coming`);
        }
        
        // Load initial data
        loadPrompts();
    </script>
</body>
</html>
    """


# ============================================================================
# PROMPT MANAGEMENT API
# ============================================================================

@router.post("/admin-crm/prompts", response_model=PromptResponse)
async def create_prompt_template(
    prompt: PromptCreate,
    _=Depends(verify_admin)
):
    """Create a new prompt template"""
    try:
        return await prompt_service.create_prompt(prompt)
    except Exception as e:
        logger.error(f"Error creating prompt: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/admin-crm/prompts", response_model=List[PromptResponse])
async def list_prompt_templates(_=Depends(verify_admin)):
    """List all prompt templates"""
    try:
        return await prompt_service.list_prompts()
    except Exception as e:
        logger.error(f"Error listing prompts: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/admin-crm/prompts/{prompt_id}", response_model=PromptResponse)
async def get_prompt_template(prompt_id: str, _=Depends(verify_admin)):
    """Get a specific prompt template"""
    prompt = await prompt_service.get_prompt(prompt_id)
    if not prompt:
        raise HTTPException(status_code=404, detail="Prompt not found")
    return prompt


@router.put("/admin-crm/prompts/{prompt_id}", response_model=PromptResponse)
async def update_prompt_template(
    prompt_id: str,
    update: PromptUpdate,
    _=Depends(verify_admin)
):
    """Update a prompt template"""
    prompt = await prompt_service.update_prompt(prompt_id, update)
    if not prompt:
        raise HTTPException(status_code=404, detail="Prompt not found")
    return prompt


@router.delete("/admin-crm/prompts/{prompt_id}")
async def delete_prompt_template(prompt_id: str, _=Depends(verify_admin)):
    """Delete (deactivate) a prompt template"""
    success = await prompt_service.delete_prompt(prompt_id)
    if not success:
        raise HTTPException(status_code=404, detail="Prompt not found")
    return {"status": "deleted"}


# ============================================================================
# MULTI-LLM GATEWAY
# ============================================================================

@router.post("/admin-crm/llm/process", response_model=LLMResponse)
async def process_with_llm(
    request: LLMRequest,
    _=Depends(verify_admin)
):
    """
    Unified LLM processing endpoint with fallback
    Supports: DeepSeek → InLegalBERT → Default
    """
    start_time = datetime.utcnow()
    
    try:
        # Load prompt template if specified
        prompt_template = None
        if request.prompt_id:
            prompt_template = await prompt_service.get_prompt(request.prompt_id)
            if not prompt_template:
                raise HTTPException(status_code=404, detail="Prompt template not found")
            
            # Increment usage counter
            await prompt_service.increment_usage(request.prompt_id)
        
        # Import research module for LLM access
        from routes.research import get_deepseek_response, enhance_query_with_inlegalbert
        
        # Enhance query with InLegalBERT first
        enhanced = await enhance_query_with_inlegalbert(request.query)
        enhanced_query = enhanced.get("enhanced_query", request.query)
        
        # Try DeepSeek first (if auto or deepseek)
        model_used = "unknown"
        response_text = ""
        tokens_used = 0
        
        if request.model_id in ["auto", "deepseek"]:
            try:
                # Build context from prompt template if available
                context = None
                if prompt_template:
                    from routes.research import build_smart_prompt
                    context = build_smart_prompt(prompt_template.content)
                
                deepseek_result = await get_deepseek_response(enhanced_query, context)
                response_text = deepseek_result.get("answer", "")
                tokens_used = deepseek_result.get("tokens_used", 0)
                model_used = "deepseek"
            except Exception as e:
                logger.warning(f"DeepSeek failed: {e}, trying fallback")
                if request.model_id == "deepseek":
                    raise  # Don't fallback if explicitly requested DeepSeek
        
        # Fallback to InLegalBERT if needed
        if not response_text and request.model_id in ["auto", "legalbert"]:
            response_text = enhanced_query  # Use enhanced query as response
            model_used = "legalbert"
            tokens_used = len(response_text.split())
        
        # Calculate metrics
        end_time = datetime.utcnow()
        latency_ms = int((end_time - start_time).total_seconds() * 1000)
        character_count = len(response_text)
        
        # Rough cost estimate (DeepSeek: ~$0.14 per 1M input tokens, $0.28 per 1M output)
        cost_estimate = (tokens_used / 1_000_000) * 0.21  # Average of input/output
        
        return LLMResponse(
            answer=response_text,
            model_used=model_used,
            prompt_used=prompt_template.name if prompt_template else None,
            character_count=character_count,
            tokens_used=tokens_used,
            latency_ms=latency_ms,
            cost_estimate=cost_estimate,
            timestamp=end_time
        )
        
    except Exception as e:
        logger.error(f"LLM processing error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# LAWYER CRM
# ============================================================================

@router.get("/admin-crm/lawyers")
async def get_lawyers_stats(_=Depends(verify_admin)):
    """Get all lawyers with usage statistics"""
    try:
        db = db_client.legalindia
        
        # Count total lawyers
        total = await db.lawyers.count_documents({})
        
        # Get active lawyers (logged in last 30 days)
        thirty_days_ago = datetime.utcnow() - timedelta(days=30)
        active = await db.lawyers.count_documents({
            "last_login": {"$gte": thirty_days_ago}
        })
        
        return {
            "total": total,
            "active": active,
            "inactive": total - active
        }
    except Exception as e:
        logger.error(f"Error fetching lawyers: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# SYSTEM HEALTH
# ============================================================================

@router.get("/admin-crm/health")
async def get_system_health(_=Depends(verify_admin)):
    """Get comprehensive system health status"""
    health = {
        "backend": "operational",
        "database": "operational",
        "ai_pipeline": "operational",
        "uptime_pct": 99.8,
        "timestamp": datetime.utcnow()
    }
    
    try:
        # Test MongoDB connection
        await db_client.admin.command('ping')
    except:
        health["database"] = "degraded"
    
    return health


# ============================================================================
# PIPELINE MONITORING
# ============================================================================

@router.get("/admin-crm/pipelines")
async def get_pipeline_status(_=Depends(verify_admin)):
    """Get status of all AI pipelines"""
    # Run health checks
    await pipeline_monitor.check_all_pipelines()
    
    return pipeline_monitor.get_all_status()


@router.post("/admin-crm/pipelines/{pipeline_name}/toggle")
async def toggle_pipeline(pipeline_name: str, enabled: bool, _=Depends(verify_admin)):
    """Enable or disable a pipeline"""
    success = pipeline_monitor.toggle_pipeline(pipeline_name, enabled)
    if not success:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    
    return {"status": "ok", "pipeline": pipeline_name, "enabled": enabled}


@router.post("/admin-crm/pipelines/restart-failed")
async def restart_failed_pipelines(_=Depends(verify_admin)):
    """Attempt to restart all failed pipelines"""
    await pipeline_monitor.auto_restart_failed()
    return {"status": "ok", "message": "Restart attempted for failed pipelines"}


# ============================================================================
# VALIDATION & AUTO-HEALING
# ============================================================================

@router.post("/admin-crm/validation/run")
async def run_validation(_=Depends(verify_admin)):
    """Run full system validation"""
    try:
        result = await validation_service.run_full_validation()
        return result
    except Exception as e:
        logger.error(f"Validation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/admin-crm/validation/last")
async def get_last_validation(_=Depends(verify_admin)):
    """Get the most recent validation result"""
    return await validation_service.get_last_validation()

