"""
Admin Panel Routes - Backend Management Interface
Manage prompts, test integration, view stats
Simple password-based auth (no token system)
"""
import os
import logging
from datetime import datetime
from typing import Dict, List, Optional
from pathlib import Path
from fastapi import APIRouter, HTTPException, Depends, Header
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

try:
    from db import get_client
    MONGO_AVAILABLE = True
except ImportError:
    MONGO_AVAILABLE = False
    get_client = None

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin Panel"])

PROMPTS_DIR = Path(__file__).parent.parent / "prompts"
PROMPTS_DIR.mkdir(exist_ok=True)

# Simple password-based auth for admin panel
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")  # Change in .env for security

def verify_admin_password(x_admin_password: str = Header(None)):
    """Simple password check - no token system."""
    if x_admin_password != ADMIN_PASSWORD:
        raise HTTPException(
            status_code=401, 
            detail="Invalid admin password"
        )
    return True

# ============================================================================
# Models
# ============================================================================

class PromptUpdate(BaseModel):
    name: str
    content: str
    description: Optional[str] = None
    max_chars: Optional[int] = 500

class PromptTest(BaseModel):
    prompt_name: str
    test_query: str

# ============================================================================
# Prompt Management
# ============================================================================

@router.get("/prompts/list")
async def list_prompts(_: bool = Depends(verify_admin_password)):
    """List all available prompts."""
    prompts = []
    
    for prompt_file in PROMPTS_DIR.glob("*.txt"):
        if ".backup" in prompt_file.name or ".deleted" in prompt_file.name:
            continue
            
        name = prompt_file.stem
        content = prompt_file.read_text()
        
        prompts.append({
            "name": name,
            "content": content,
            "length": len(content),
            "last_modified": datetime.fromtimestamp(prompt_file.stat().st_mtime).isoformat(),
        })
    
    return {
        "prompts": prompts,
        "total": len(prompts),
    }


@router.get("/prompts/{prompt_name}")
async def get_prompt(prompt_name: str, _: bool = Depends(verify_admin_password)):
    """Get a specific prompt."""
    prompt_file = PROMPTS_DIR / f"{prompt_name}.txt"
    
    if not prompt_file.exists():
        raise HTTPException(status_code=404, detail="Prompt not found")
    
    return {
        "name": prompt_name,
        "content": prompt_file.read_text(),
        "last_modified": datetime.fromtimestamp(prompt_file.stat().st_mtime).isoformat(),
    }


@router.post("/prompts/save")
async def save_prompt(prompt: PromptUpdate, _: bool = Depends(verify_admin_password)):
    """Save a prompt."""
    safe_name = "".join(c for c in prompt.name if c.isalnum() or c in ('_', '-'))
    prompt_file = PROMPTS_DIR / f"{safe_name}.txt"
    
    # Backup existing
    if prompt_file.exists():
        backup_file = PROMPTS_DIR / f"{safe_name}.txt.backup"
        backup_file.write_text(prompt_file.read_text())
    
    # Save new
    prompt_file.write_text(prompt.content)
    logger.info(f"Saved prompt: {safe_name} ({len(prompt.content)} chars)")
    
    return {
        "success": True,
        "name": safe_name,
        "size": len(prompt.content),
        "message": "Prompt saved! Backend will auto-reload.",
    }


@router.post("/prompts/test")
async def test_prompt(test: PromptTest, _: bool = Depends(verify_admin_password)):
    """Test if a prompt is actually being used."""
    import httpx
    
    # Make a research request to test the prompt
    try:
        # Get token for internal request
        from crm.routes import create_lawyer_token
        test_token = create_lawyer_token(current_lawyer["lawyer_id"], current_lawyer["email"])
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                "http://localhost:1001/api/v1/research/",
                headers={"Authorization": f"Bearer {test_token}"},
                json={"query": test.test_query}
            )
            
            if response.status_code == 200:
                data = response.json()
                answer = data.get("answer", "")
                
                return {
                    "success": True,
                    "query": test.test_query,
                    "response": answer,
                    "char_count": len(answer),
                    "tokens_used": data.get("tokens_used", 0),
                    "prompt_loaded": test.prompt_name,
                    "in_range": 500 <= len(answer) <= 700,
                }
            else:
                return {
                    "success": False,
                    "error": f"Research failed: {response.status_code}",
                }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


@router.get("/stats")
async def get_system_stats(_: bool = Depends(verify_admin_password)):
    """Get system statistics."""
    stats = {
        "total_lawyers": 0,
        "total_clients": 0,
        "total_research_queries": 0,
        "total_documents": 0,
    }
    
    if MONGO_AVAILABLE and get_client:
        try:
            mongo_client = get_client()
            db = mongo_client.get_database("legalindia")
            
            stats["total_lawyers"] = await db.get_collection("lawyers").count_documents({})
            stats["total_clients"] = await db.get_collection("clients").count_documents({})
            stats["total_research_queries"] = await db.get_collection("research").count_documents({})
            stats["total_documents"] = await db.get_collection("uploads").count_documents({})
        except Exception as e:
            logger.error(f"Error fetching stats: {e}")
    
    return stats


# ============================================================================
# Admin Panel UI
# ============================================================================

@router.get("/", response_class=HTMLResponse)
async def admin_panel_ui():
    """Proper backend management panel."""
    html_content = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>LegalIndia.ai - Backend Management</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .container { max-width: 1400px; margin: 0 auto; }
        .header {
            background: white;
            padding: 25px;
            border-radius: 12px;
            margin-bottom: 20px;
            box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        }
        .header h1 { color: #333; margin-bottom: 8px; font-size: 28px; }
        .header p { color: #666; font-size: 14px; }
        
        .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; margin-bottom: 20px; }
        
        .card {
            background: white;
            padding: 25px;
            border-radius: 12px;
            box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        }
        .card h2 { color: #333; margin-bottom: 18px; font-size: 20px; }
        
        .stat-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 15px; }
        .stat-item {
            padding: 15px;
            background: #f8f9fa;
            border-radius: 8px;
            text-align: center;
        }
        .stat-value { font-size: 32px; font-weight: bold; color: #667eea; display: block; }
        .stat-label { font-size: 13px; color: #666; margin-top: 5px; display: block; }
        
        .prompt-editor {
            background: white;
            padding: 25px;
            border-radius: 12px;
            box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        }
        
        .form-group { margin-bottom: 20px; }
        label {
            display: block;
            margin-bottom: 8px;
            color: #333;
            font-weight: 600;
            font-size: 14px;
        }
        input, select, textarea {
            width: 100%;
            padding: 12px;
            border: 2px solid #e0e0e0;
            border-radius: 8px;
            font-size: 14px;
            transition: border 0.2s;
        }
        input:focus, select:focus, textarea:focus {
            outline: none;
            border-color: #667eea;
        }
        textarea {
            min-height: 250px;
            font-family: 'Monaco', 'Courier New', monospace;
            font-size: 13px;
            line-height: 1.6;
        }
        
        button {
            background: #667eea;
            color: white;
            padding: 12px 28px;
            border: none;
            border-radius: 8px;
            cursor: pointer;
            font-size: 14px;
            font-weight: 600;
            transition: all 0.2s;
        }
        button:hover { background: #5568d3; transform: translateY(-1px); }
        .btn-secondary { background: #6c757d; }
        .btn-secondary:hover { background: #5a6268; }
        .btn-test { background: #28a745; }
        .btn-test:hover { background: #218838; }
        
        .alert {
            padding: 15px 20px;
            border-radius: 8px;
            margin-bottom: 20px;
            font-size: 14px;
        }
        .alert-success { background: #d4edda; color: #155724; border-left: 4px solid #28a745; }
        .alert-error { background: #f8d7da; color: #721c24; border-left: 4px solid #dc3545; }
        .alert-info { background: #d1ecf1; color: #0c5460; border-left: 4px solid #17a2b8; }
        
        .prompt-list { list-style: none; max-height: 400px; overflow-y: auto; }
        .prompt-item {
            padding: 15px;
            background: #f8f9fa;
            margin-bottom: 12px;
            border-radius: 8px;
            cursor: pointer;
            transition: all 0.2s;
            border: 2px solid transparent;
        }
        .prompt-item:hover {
            background: #e9ecef;
            border-color: #667eea;
            transform: translateX(4px);
        }
        .prompt-item-name { font-weight: 700; color: #333; font-size: 15px; }
        .prompt-item-meta { color: #666; font-size: 12px; margin-top: 6px; }
        
        .char-counter {
            text-align: right;
            font-size: 13px;
            margin-top: 8px;
            font-weight: 600;
        }
        .char-counter.good { color: #28a745; }
        .char-counter.warn { color: #ffc107; }
        .char-counter.bad { color: #dc3545; }
        
        .test-result {
            margin-top: 20px;
            padding: 20px;
            background: #f8f9fa;
            border-radius: 8px;
            border-left: 4px solid #667eea;
        }
        .test-result h3 { margin-bottom: 12px; color: #333; }
        .test-result pre {
            background: white;
            padding: 15px;
            border-radius: 6px;
            overflow-x: auto;
            font-size: 13px;
            line-height: 1.6;
        }
        
        .hidden { display: none; }
        .loading { opacity: 0.6; pointer-events: none; }
        
        .btn-group {
            display: flex;
            gap: 10px;
            margin-top: 20px;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🎯 LegalIndia.ai - Backend Management Panel</h1>
            <p>Manage prompts, test integration, and monitor your legal AI system</p>
        </div>

        <div id="alert" class="alert hidden"></div>

        <div class="grid">
            <div class="card">
                <h2>📊 System Statistics</h2>
                <div id="stats" class="stat-grid">
                    <div class="stat-item">
                        <span class="stat-value">-</span>
                        <span class="stat-label">Lawyers</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-value">-</span>
                        <span class="stat-label">Clients</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-value">-</span>
                        <span class="stat-label">Research Queries</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-value">-</span>
                        <span class="stat-label">Documents</span>
                    </div>
                </div>
                <button onclick="loadStats()" style="margin-top: 15px; width: 100%;" class="btn-secondary">Refresh Stats</button>
            </div>

            <div class="card">
                <h2>📝 Available Prompts</h2>
                <ul id="prompt-list" class="prompt-list"></ul>
                <button onclick="showNewPromptForm()" style="margin-top: 15px; width: 100%;">+ Create New Prompt</button>
            </div>
        </div>

        <div class="prompt-editor">
            <h2>✏️ Prompt Editor</h2>
            
            <form id="prompt-form" onsubmit="savePrompt(event)">
                <div class="form-group">
                    <label>Prompt Name</label>
                    <input type="text" id="prompt-name" placeholder="e.g., legal_research_prompt" required readonly>
                    <small style="color: #666;">Use 'legal_research_prompt' for main research queries</small>
                </div>

                <div class="form-group">
                    <label>Maximum Character Limit</label>
                    <select id="max-chars" onchange="updateCharLimit()">
                        <option value="300">300 characters (2-3 sentences, ~4s)</option>
                        <option value="500" selected>500 characters (4-5 sentences, ~6s)</option>
                        <option value="700">700 characters (5-6 sentences, ~8s)</option>
                        <option value="1000">1000 characters (detailed, ~12s)</option>
                    </select>
                </div>

                <div class="form-group">
                    <label>Prompt Content</label>
                    <textarea id="prompt-content" placeholder="Enter your prompt here..." required oninput="updateCharCount()"></textarea>
                    <div id="char-counter" class="char-counter">0 characters</div>
                </div>

                <div class="btn-group">
                    <button type="submit">💾 Save Prompt</button>
                    <button type="button" onclick="testPrompt()" class="btn-test">🧪 Test Integration</button>
                    <button type="button" onclick="loadPrompts()" class="btn-secondary">↻ Refresh</button>
                </div>
            </form>

            <div id="test-result" class="test-result hidden">
                <h3>🧪 Test Results</h3>
                <div id="test-output"></div>
            </div>
        </div>
    </div>

    <script>
        const API_BASE = window.location.origin;

        // Simple password-based auth (no token needed!)
        let ADMIN_PASSWORD = localStorage.getItem('admin_password');
        
        function getAdminPassword() {
            if (!ADMIN_PASSWORD) {
                ADMIN_PASSWORD = prompt('Enter admin password (default: admin123):') || 'admin123';
                localStorage.setItem('admin_password', ADMIN_PASSWORD);
            }
            return ADMIN_PASSWORD;
        }
        
        function logout() {
            localStorage.removeItem('admin_password');
            ADMIN_PASSWORD = null;
            location.reload();
        }

        function showAlert(message, type = 'success') {
            const alert = document.getElementById('alert');
            alert.className = `alert alert-${type}`;
            alert.textContent = message;
            alert.classList.remove('hidden');
            setTimeout(() => alert.classList.add('hidden'), 5000);
        }

        function updateCharCount() {
            const content = document.getElementById('prompt-content').value;
            const counter = document.getElementById('char-counter');
            const count = content.length;
            
            counter.textContent = `${count} characters`;
            
            if (count <= 500) {
                counter.className = 'char-counter good';
            } else if (count <= 700) {
                counter.className = 'char-counter warn';
            } else {
                counter.className = 'char-counter bad';
            }
        }

        function updateCharLimit() {
            const maxChars = document.getElementById('max-chars').value;
            const content = document.getElementById('prompt-content').value;
            
            // Update prompt content to include character limit
            const lines = content.split('\\n');
            const criticalLine = lines.findIndex(l => l.includes('CRITICAL:') || l.includes('Maximum'));
            
            if (criticalLine >= 0) {
                lines[criticalLine] = `CRITICAL: Maximum ${maxChars} characters.`;
            } else {
                lines.splice(2, 0, `CRITICAL: Maximum ${maxChars} characters.`);
            }
            
            document.getElementById('prompt-content').value = lines.join('\\n');
            updateCharCount();
        }

        async function loadStats() {
            try {
                const password = getAdminPassword();
                if (!password) return;
                
                const response = await fetch(`${API_BASE}/admin/stats`, {
                    headers: { 'X-Admin-Password': password }
                });
                
                if (!response.ok) throw new Error(`HTTP ${response.status}`);
                
                const data = await response.json();
                
                document.getElementById('stats').innerHTML = `
                    <div class="stat-item">
                        <span class="stat-value">${data.total_lawyers || 0}</span>
                        <span class="stat-label">Lawyers</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-value">${data.total_clients || 0}</span>
                        <span class="stat-label">Clients</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-value">${data.total_research_queries || 0}</span>
                        <span class="stat-label">Research Queries</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-value">${data.total_documents || 0}</span>
                        <span class="stat-label">Documents</span>
                    </div>
                `;
                
                showAlert('Stats refreshed!', 'success');
            } catch (error) {
                showAlert('Failed to load stats: ' + error.message, 'error');
            }
        }

        async function loadPrompts() {
            try {
                const password = getAdminPassword();
                if (!password) return;
                
                const response = await fetch(`${API_BASE}/admin/prompts/list`, {
                    headers: { 'X-Admin-Password': password }
                });
                
                if (!response.ok) throw new Error(`HTTP ${response.status}`);
                
                const data = await response.json();
                const prompts = data.prompts || [];
                
                const list = document.getElementById('prompt-list');
                list.innerHTML = prompts.map(p => `
                    <li class="prompt-item" onclick="loadPrompt('${p.name}')">
                        <div class="prompt-item-name">${p.name.replace(/_/g, ' ')}</div>
                        <div class="prompt-item-meta">${p.length} chars • Last modified: ${new Date(p.last_modified).toLocaleString()}</div>
                    </li>
                `).join('');

                showAlert(`Loaded ${data.total} prompt(s)`, 'info');
            } catch (error) {
                showAlert('Failed to load prompts: ' + error.message, 'error');
            }
        }

        async function loadPrompt(name) {
            try {
                const password = getAdminPassword();
                if (!password) return;
                
                const response = await fetch(`${API_BASE}/admin/prompts/${name}`, {
                    headers: { 'X-Admin-Password': password }
                });
                
                if (!response.ok) throw new Error(`HTTP ${response.status}`);
                
                const data = await response.json();
                
                document.getElementById('prompt-name').value = data.name;
                document.getElementById('prompt-content').value = data.content;
                updateCharCount();
                
                // Scroll to editor
                document.querySelector('.prompt-editor').scrollIntoView({ behavior: 'smooth' });
                
                showAlert(`Loaded: ${name}`, 'info');
            } catch (error) {
                showAlert('Failed to load prompt: ' + error.message, 'error');
            }
        }

        async function savePrompt(event) {
            event.preventDefault();
            
            const name = document.getElementById('prompt-name').value;
            const content = document.getElementById('prompt-content').value;
            const maxChars = document.getElementById('max-chars').value;
            
            if (!content.trim()) {
                showAlert('Prompt content cannot be empty', 'error');
                return;
            }
            
            try {
                const password = getAdminPassword();
                if (!password) return;
                
                const response = await fetch(`${API_BASE}/admin/prompts/save`, {
                    method: 'POST',
                    headers: {
                        'X-Admin-Password': password,
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({ 
                        name, 
                        content,
                        max_chars: parseInt(maxChars)
                    })
                });
                
                if (!response.ok) throw new Error(`HTTP ${response.status}`);
                
                const data = await response.json();
                showAlert(data.message, 'success');
                loadPrompts();
            } catch (error) {
                showAlert('Failed to save: ' + error.message, 'error');
            }
        }

        async function testPrompt() {
            const name = document.getElementById('prompt-name').value;
            const content = document.getElementById('prompt-content').value;
            
            if (!content.trim()) {
                showAlert('Save the prompt first before testing', 'error');
                return;
            }
            
            // First save the prompt
            await savePrompt(new Event('submit'));
            
            // Wait for auto-reload
            await new Promise(resolve => setTimeout(resolve, 3000));
            
            // Test with sample query
            const testQuery = prompt('Enter test query (e.g., "theft bail"):', 'theft bail');
            if (!testQuery) return;
            
            try {
                const password = getAdminPassword();
                if (!password) return;
                
                showAlert('Testing prompt integration... (may take 5-10 seconds)', 'info');
                
                const response = await fetch(`${API_BASE}/admin/prompts/test`, {
                    method: 'POST',
                    headers: {
                        'X-Admin-Password': password,
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        prompt_name: name,
                        test_query: testQuery
                    })
                });
                
                if (!response.ok) throw new Error(`HTTP ${response.status}`);
                
                const result = await response.json();
                
                if (result.success) {
                    const charClass = result.in_range ? 'good' : 'warn';
                    const rangeText = result.in_range ? '✅ In range!' : '⚠️ Out of range';
                    
                    document.getElementById('test-result').classList.remove('hidden');
                    document.getElementById('test-output').innerHTML = `
                        <p><strong>Query:</strong> "${result.query}"</p>
                        <p><strong>Character Count:</strong> <span class="${charClass}">${result.char_count} chars</span> ${rangeText}</p>
                        <p><strong>Tokens Used:</strong> ${result.tokens_used}</p>
                        <h4 style="margin-top: 15px;">Response:</h4>
                        <pre>${result.response}</pre>
                    `;
                    
                    showAlert('✅ Prompt test complete! Check results below.', 'success');
                } else {
                    showAlert('Test failed: ' + result.error, 'error');
                }
            } catch (error) {
                showAlert('Test failed: ' + error.message, 'error');
            }
        }

        function showNewPromptForm() {
            document.getElementById('prompt-name').value = 'legal_research_prompt';
            document.getElementById('prompt-content').value = 
`You are an expert legal research assistant specializing in Indian law.

CRITICAL: Maximum 500 characters.

Provide concise answers with:
1. Legal Framework: Key sections/acts
2. Case Law: 1-2 landmark cases
3. Practical Application: How it applies
4. Next Steps: Clear recommendation

Be thorough but concise.`;
            updateCharCount();
            document.querySelector('.prompt-editor').scrollIntoView({ behavior: 'smooth' });
        }

        // Load data on page load
        window.onload = () => {
            loadStats();
            loadPrompts();
            loadPrompt('legal_research_prompt');
        };
    </script>
</body>
</html>
    """
    return HTMLResponse(content=html_content)
