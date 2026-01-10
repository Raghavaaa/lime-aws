"""
LegalIndia Backend - Main Application
=====================================

Clean Architecture Backend with:
- Modular router structure
- Sovereign Legal Infrastructure (5 Non-Negotiable Patterns)
- Multi-tenant isolation
- Production-ready observability

Modules:
- JIKR: Judgment Intelligence Knowledge Retrieval
- Research: Legal research engines (TCRE, Gen)
- Consultation: 8-stage legal consultation
- Property Opinion: Title search analysis
- Drafting: Document generation
"""
import os
import sys
import logging
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# Load environment variables
try:
    from dotenv import load_dotenv
    env_path = Path(__file__).parent / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path)
except ImportError:
    pass

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# =============================================================================
# IMPORTS: Core Infrastructure
# =============================================================================
try:
    from db import get_database, get_client
    logger.info("✅ MongoDB connection available")
except ImportError:
    get_database = None
    get_client = None

try:
    from cache import get_redis_client
    logger.info("✅ Redis client available")
except ImportError:
    get_redis_client = None

# Sovereign Legal Infrastructure
try:
    from sovereign_legal import (
        SovereignLegalSystem,
        create_sovereign_system,
        ResidencyKillSwitch,
    )
    from sovereign_legal.residency_kill_switch import SovereigntyViolation
    SOVEREIGN_LEGAL_AVAILABLE = True
    logger.info("✅ Sovereign Legal Infrastructure loaded")
except ImportError:
    SOVEREIGN_LEGAL_AVAILABLE = False
    SovereigntyViolation = Exception
    ResidencyKillSwitch = None

# Global sovereign system instance
_sovereign_system = None


# =============================================================================
# ROUTER IMPORTS (Clean Architecture)
# =============================================================================
def safe_import(module_path: str, name: str):
    """Safely import a router with error handling."""
    try:
        # Handle proxy modules (from modules/*)
        if module_path.startswith("modules."):
            parts = module_path.split(".")
            if len(parts) >= 3:  # e.g., modules.jikr.router
                module_name = parts[1]  # jikr
                attr_name = parts[2]  # router
                
                # Import the proxy
                modules_pkg = __import__("modules", fromlist=[module_name])
                proxy = getattr(modules_pkg, module_name)
                
                # Try to get the attribute (triggers lazy loading)
                # First try exact name, then try with module prefix
                try:
                    router = getattr(proxy, attr_name)
                except AttributeError:
                    # Try with module prefix (e.g., jikr_router instead of router)
                    prefixed_name = f"{module_name}_{attr_name}"
                    router = getattr(proxy, prefixed_name)
                
                logger.info(f"✅ {name} loaded from proxy")
                return router
        
        # Standard import for regular modules
        module = __import__(module_path, fromlist=['router'])
        logger.info(f"✅ {name} loaded")
        return module.router
    except (ImportError, AttributeError) as e:
        logger.warning(f"⚠️ {name} not available: {e}")
        return None


# Core Modules (from modules/) - Disabled for local dev (requires S3)
jikr_router = None  # safe_import("modules.jikr.router", "JIKR")

# Feature Routes (from routes/)
consultation_router = safe_import("routes.consultation_v3", "Consultation V3")
udrhe_router = safe_import("routes.udrhe", "UDRHE (Case Research 2)")
research_gen_router = safe_import("routes.research_gen", "Research Gen")
research_final_router = safe_import("routes.research_final", "Research Final")
factual_research_router = safe_import("routes.factual_research", "Factual Research V3")
drafting_router = safe_import("routes.drafting", "Drafting")
judgment_discussion_router = safe_import("routes.judgment_discussion", "Judgment Discussion")
case_discussion_router = safe_import("routes.case_discussion", "Case Discussion V4.2")

# Property Opinion
property_opinion_router = safe_import("routes.property_opinion", "Property Opinion (Clean)")
property_opinion_stable_router = safe_import("routes.property_opinion_stable", "Property Opinion Stable")
property_opinion_deterministic_router = safe_import("routes.property_opinion_deterministic", "Property Opinion Deterministic")
property_folders_router = safe_import("routes.property_folders", "Property Folders")
property_health_router = safe_import("routes.property_opinion_health", "Property Opinion Health")
property_opinion_3_router = safe_import("modules.property_opinion_3.router", "Property Opinion 3 (PO3)")
property_opinion_workflow_router = safe_import("routes.property_opinion_workflow", "Property Opinion Workflow")

# Storage & OCR
storage_router = safe_import("routes.storage", "Storage")
ocr_router = safe_import("routes.ocr", "OCR")
pdf_ocr_router = safe_import("routes.pdf_ocr", "PDF OCR")
ocr_display_router = safe_import("routes.ocr_display", "OCR Display")

# Admin & CRM
admin_panel_router = safe_import("routes.admin_panel", "Admin Panel")
admin_crm_router = safe_import("routes.admin_crm", "Admin CRM")
admin_workspace_router = safe_import("routes.admin_workspace_monitor", "Admin Workspace")
module_admin_router = safe_import("routes.module_admin", "Module Admin")

# Supporting Routes
crm_router = safe_import("crm.routes", "CRM")
auth_registration_router = safe_import("auth.registration", "Auth Registration")
markers_router = safe_import("routes.markers", "Markers")
history_router = safe_import("routes.history_v2", "History")
sessions_router = safe_import("routes.sessions_v2", "Sessions")
jobs_router = safe_import("routes.jobs_v2", "Jobs")
junior_router = safe_import("routes.junior_v2", "Junior")
vv_router = safe_import("routes.vv", "V&V")
template_save_router = safe_import("routes.template_save", "Template Save")
clean_pipeline_router = safe_import("routes.clean_pipeline", "Clean Pipeline")
view_opinion_router = safe_import("routes.view_opinion", "View Opinion")
regenerate_router = safe_import("routes.regenerate_opinion", "Regenerate Opinion")
document_layout_router = safe_import("routes.document_layout", "Document Layout")
public_profiles_router = safe_import("routes.public_profiles", "Public Profiles")
prompt_control_router = safe_import("routes.prompt_control", "Prompt Control")

# RBAC
rbac_router = safe_import("rbac.routes", "RBAC")
rbac_admin_router = safe_import("rbac.admin_routes", "RBAC Admin")


# =============================================================================
# APPLICATION FACTORY
# =============================================================================
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    global _sovereign_system

    # Startup
    if SOVEREIGN_LEGAL_AVAILABLE:
        try:
            mongo_db = None
            if get_database is not None:
                try:
                    mongo_db = get_database()
                except:
                    pass
            
            redis_client = None
            if get_redis_client is not None:
                try:
                    redis_client = get_redis_client()
                except:
                    pass
            
            environment = os.getenv("ENVIRONMENT", "development")

            _sovereign_system = await create_sovereign_system(
                redis_client=redis_client,
                mongo_db=mongo_db,
                s3_client=None,
                s3_bucket=os.getenv("LEGAL_VAULT_S3_BUCKET"),
                kms_provider=None,
                country_code='IN',
                environment=environment
            )

            logger.info("=" * 60)
            logger.info("🛡️ SOVEREIGN LEGAL INFRASTRUCTURE INITIALIZED")
            logger.info("=" * 60)
        except Exception as e:
            logger.error(f"❌ Failed to initialize Sovereign Legal System: {e}")
            if os.getenv("ENVIRONMENT") == "production":
                raise

    yield

    # Shutdown
    if _sovereign_system:
        await _sovereign_system.shutdown()
        logger.info("🛡️ Sovereign Legal System shutdown complete")


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    app = FastAPI(
        title="LegalIndia Backend",
        version="2.0.0",
        description="Backend API for LegalIndia.ai - AI-powered legal assistant",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # Telemetry
    try:
        from observability.telemetry import setup_telemetry
        setup_telemetry(app, service_name="legalindia-backend")
    except ImportError:
        pass

    # CORS
    frontend_url = os.getenv("FRONTEND_URL", "http://localhost:3000")
    
    # Allow all localhost ports in development
    allowed_origins = [
        "*"
    ]
    
    if os.getenv("ENVIRONMENT") != "production":
        allowed_origins = ["*"]
    else:
        # In production, be more restrictive
        allowed_origins = [frontend_url]
    
    logger.info(f"🌐 CORS enabled for origins: {allowed_origins}")
    
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["*"],
    )

    # Residency Kill-Switch Middleware
    if SOVEREIGN_LEGAL_AVAILABLE and os.getenv("ENFORCE_RESIDENCY", "false").lower() == "true":
        @app.middleware("http")
        async def residency_enforcement_middleware(request: Request, call_next):
            try:
                legal_endpoints = [
                    "/api/research", "/api/property-opinion", "/api/drafting",
                    "/api/judgment-discussion", "/api/jikr", "/api/consultation", "/api/udrhe",
                ]
                is_legal = any(request.url.path.startswith(ep) for ep in legal_endpoints)

                if is_legal and ResidencyKillSwitch:
                    ResidencyKillSwitch.enforce_or_die(
                        operation_name=f"HTTP:{request.method}:{request.url.path}",
                        country_code='IN'
                    )
                return await call_next(request)
            except SovereigntyViolation:
                return Response(
                    content='{"error": "Sovereignty violation", "code": "RESIDENCY_KILL_SWITCH"}',
                    status_code=451,
                    media_type="application/json"
                )
        logger.info("🛡️ Residency Kill-Switch middleware ACTIVE")

    # Static files
    uploads_dir = os.path.join(os.getcwd(), "uploads")
    os.makedirs(uploads_dir, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=uploads_dir), name="uploads")

    frontend_dir = os.path.join(os.path.dirname(__file__), "frontend")
    if os.path.exists(frontend_dir):
        app.mount("/static", StaticFiles(directory=frontend_dir), name="frontend")

    # Health endpoints
    @app.get("/health")
    async def health():
        return {"status": "ok", "version": "2.0.0"}

    @app.get("/")
    async def root():
        from fastapi.responses import FileResponse
        index_path = os.path.join(os.path.dirname(__file__), "frontend", "index.html")
        if os.path.exists(index_path):
            return FileResponse(index_path, media_type="text/html")
        return {"name": "LegalIndia Backend", "version": "2.0.0", "docs": "/docs"}

    # =========================================================================
    # MOUNT ROUTERS
    # =========================================================================

    # Core Modules
    if jikr_router:
        app.include_router(jikr_router, prefix="/api")
        logger.info("   JIKR: /api/jikr")

    # Research & Consultation
    if consultation_router:
        app.include_router(consultation_router, prefix="/api")
    if udrhe_router:
        app.include_router(udrhe_router, prefix="/api")
    if research_gen_router:
        app.include_router(research_gen_router, prefix="/api")
    if research_final_router:
        app.include_router(research_final_router, prefix="/api")
    if factual_research_router:
        app.include_router(factual_research_router, prefix="/api")
    if drafting_router:
        app.include_router(drafting_router, prefix="/api")
    if judgment_discussion_router:
        app.include_router(judgment_discussion_router, prefix="/api")
    if case_discussion_router:
        app.include_router(case_discussion_router, prefix="/api")

    # Property Opinion
    if property_opinion_router:
        app.include_router(property_opinion_router)  # Clean route with /api/property-opinion prefix
    if property_opinion_stable_router:
        app.include_router(property_opinion_stable_router, prefix="/api")
    if property_opinion_deterministic_router:
        app.include_router(property_opinion_deterministic_router, prefix="/api")
    if property_folders_router:
        app.include_router(property_folders_router, prefix="/api")
    if property_health_router:
        app.include_router(property_health_router)
    if property_opinion_3_router:
        app.include_router(property_opinion_3_router, prefix="/api")
    if property_opinion_workflow_router:
        app.include_router(property_opinion_workflow_router)  # Has /api/property-opinion prefix

    # Storage & OCR
    if storage_router:
        app.include_router(storage_router, prefix="/api")
    if ocr_router:
        app.include_router(ocr_router, prefix="/api")
    if pdf_ocr_router:
        app.include_router(pdf_ocr_router, prefix="/api")
    if ocr_display_router:
        app.include_router(ocr_display_router)

    # Admin
    if admin_panel_router:
        app.include_router(admin_panel_router, prefix="/api")
    if admin_crm_router:
        app.include_router(admin_crm_router, prefix="/api")
    if admin_workspace_router:
        app.include_router(admin_workspace_router, prefix="/api")
    if module_admin_router:
        app.include_router(module_admin_router, prefix="/api")

    # CRM & Auth
    if crm_router:
        app.include_router(crm_router, prefix="/api")
    if auth_registration_router:
        app.include_router(auth_registration_router, prefix="/api")

    # Supporting Routes
    if markers_router:
        app.include_router(markers_router, prefix="/api")
    if history_router:
        app.include_router(history_router, prefix="/api")
    if sessions_router:
        app.include_router(sessions_router, prefix="/api")
    if jobs_router:
        app.include_router(jobs_router, prefix="/api")
    if junior_router:
        app.include_router(junior_router, prefix="/api")
    if vv_router:
        app.include_router(vv_router, prefix="/api")
    if template_save_router:
        app.include_router(template_save_router, prefix="/api")
    if clean_pipeline_router:
        app.include_router(clean_pipeline_router, prefix="/api")
    if view_opinion_router:
        app.include_router(view_opinion_router, prefix="/api")
    if regenerate_router:
        app.include_router(regenerate_router)
    if document_layout_router:
        app.include_router(document_layout_router)
    if public_profiles_router:
        app.include_router(public_profiles_router, prefix="/api")
    if prompt_control_router:
        app.include_router(prompt_control_router)

    # RBAC
    if rbac_router:
        app.include_router(rbac_router, prefix="/api")
    if rbac_admin_router:
        app.include_router(rbac_admin_router, prefix="/api")

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "1001"))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)
