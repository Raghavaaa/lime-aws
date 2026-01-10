"""
Junior Module - Sprint 2
Omniprompt endpoint with client context, research, opinion fetch
"""
import logging
from typing import Optional, Dict, Any, List
from fastapi import APIRouter, HTTPException, status, Depends
from pydantic import BaseModel
from datetime import datetime

from middleware.tenant_guard import get_current_lawyer, require_profile_complete, verify_tenant_access
from services.audit import audit_store, ActionType, get_correlation_id
from services.secret_prompts import secret_prompts, PromptModule
from models.pipeline import registry
from routes.research_v2 import research_service, ResearchRequest
from services.opinion_generator import opinion_generator

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/junior", tags=["Junior Assistant"])


class JuniorRequest(BaseModel):
    query: str
    client_id: Optional[str] = None
    pipeline_id: Optional[str] = None


class JuniorResponse(BaseModel):
    response: str
    actions_taken: List[Dict[str, Any]]
    scope: str  # "general" or "client:<id>"
    correlation_id: str
    created_at: datetime


class JuniorService:
    """Omniprompt service for Junior assistant."""
    
    def __init__(self):
        pass
    
    async def process_omniprompt(
        self,
        query: str,
        lawyer_id: str,
        client_id: Optional[str] = None,
        pipeline_id: Optional[str] = None,
        correlation_id: Optional[str] = None
    ) -> JuniorResponse:
        """
        Process omniprompt query:
        - Can open client context
        - Can run research
        - Can fetch last opinion
        - All actions logged with scope
        """
        if not correlation_id:
            correlation_id = get_correlation_id()
        
        actions_taken = []
        scope = f"client:{client_id}" if client_id else "general"
        
        try:
            # Parse command intent
            intent = self._parse_intent(query)
            
            if intent["type"] == "open_client":
                # Open client context
                client_name = intent["params"].get("name")
                actions_taken.append({
                    "action": "open_client",
                    "client_name": client_name,
                    "status": "success"
                })
                response_text = f"I've opened the client context for '{client_name}'. What would you like to do?"
            
            elif intent["type"] == "run_research":
                # Run research
                research_query = intent["params"].get("query", query)
                research_result = await research_service.conduct_research(
                    query=research_query,
                    lawyer_id=lawyer_id,
                    client_id=client_id,
                    pipeline_id=pipeline_id,
                    correlation_id=correlation_id
                )
                actions_taken.append({
                    "action": "run_research",
                    "research_id": research_result.research_id,
                    "citations_count": len(research_result.citations),
                    "status": "success"
                })
                response_text = f"Research completed. Found {len(research_result.citations)} citations.\n\n{research_result.summary[:500]}..."
            
            elif intent["type"] == "fetch_opinion":
                # Fetch last opinion for client
                if not client_id:
                    response_text = "Please specify a client to fetch opinion for."
                    actions_taken.append({
                        "action": "fetch_opinion",
                        "status": "error",
                        "error": "client_id required"
                    })
                else:
                    # Get last opinion for client (would query database)
                    # For now, placeholder
                    actions_taken.append({
                        "action": "fetch_opinion",
                        "client_id": client_id,
                        "status": "success"
                    })
                    response_text = "Last opinion for client retrieved. [Opinion content would be here]"
            
            else:
                # General AI query
                system_prompt = secret_prompts.get_prompt(PromptModule.JUNIOR)
                
                full_prompt = f"""{system_prompt}

User Query: {query}
Scope: {scope}
"""
                
                # Select pipeline
                pipeline = registry.select_pipeline(
                    pipeline_id=pipeline_id,
                    lawyer_id=lawyer_id,
                    client_id=client_id
                )
                
                # Execute pipeline
                response_text = await self._execute_pipeline(full_prompt, pipeline, lawyer_id, correlation_id)
                
                actions_taken.append({
                    "action": "ai_query",
                    "pipeline_id": pipeline.id,
                    "status": "success"
                })
            
            # Permission checks
            if client_id:
                # Verify client belongs to lawyer
                allowed = verify_tenant_access(
                    current_lawyer={"lawyer_id": lawyer_id},
                    resource_tenant_id=lawyer_id,
                    resource_client_id=client_id
                )
                if not allowed:
                    raise ValueError(f"Client {client_id} does not belong to lawyer {lawyer_id}")
            
            # Audit action trail
            audit_store.log(
                ActionType.PIPELINE_EXECUTE,
                lawyer_id=lawyer_id,
                correlation_id=correlation_id,
                status="success",
                metadata={
                    "tool": "junior",
                    "scope": scope,
                    "intent": intent["type"],
                    "actions": actions_taken
                }
            )
            
            return JuniorResponse(
                response=response_text,
                actions_taken=actions_taken,
                scope=scope,
                correlation_id=correlation_id,
                created_at=datetime.utcnow()
            )
        
        except Exception as e:
            logger.error(f"Junior omniprompt failed: {str(e)}", exc_info=True)
            audit_store.log(
                ActionType.PIPELINE_EXECUTE,
                lawyer_id=lawyer_id,
                correlation_id=correlation_id or get_correlation_id(),
                status="error",
                error_type=type(e).__name__,
                error_message=str(e)
            )
            raise
    
    def _parse_intent(self, query: str) -> Dict[str, Any]:
        """Parse query to determine intent."""
        query_lower = query.lower().strip()
        
        if query_lower.startswith("open client ") or query_lower.startswith("open "):
            name = query.split("client", 1)[-1].strip().split()[0] if "client" in query_lower else query.split()[1]
            return {
                "type": "open_client",
                "params": {"name": name}
            }
        
        if query_lower.startswith("research ") or query_lower.startswith("search research on "):
            research_query = query.replace("research", "").replace("search research on", "").strip()
            return {
                "type": "run_research",
                "params": {"query": research_query or query}
            }
        
        if query_lower.startswith("fetch last opinion") or query_lower.startswith("get last opinion"):
            return {
                "type": "fetch_opinion",
                "params": {}
            }
        
        return {
            "type": "ai_query",
            "params": {}
        }
    
    async def _execute_pipeline(
        self,
        prompt: str,
        pipeline,
        lawyer_id: str,
        correlation_id: str
    ) -> str:
        """Execute pipeline."""
        from services.pipeline_executor import pipeline_executor
        
        result = await pipeline_executor.execute_pipeline(
            pipeline=pipeline,
            input_text=prompt,
            lawyer_id=lawyer_id,
            correlation_id=correlation_id
        )
        
        return result["output"]


# Global service instance
junior_service = JuniorService()


@router.post("/", response_model=JuniorResponse)
@require_profile_complete
async def omniprompt(
    request: JuniorRequest,
    current_lawyer: dict = Depends(get_current_lawyer)
):
    """
    Omniprompt endpoint for Junior assistant.
    
    Capabilities:
    - "Open client <name>" - Open client context
    - "Research <query>" - Run legal research
    - "Fetch last opinion" - Get last opinion for client
    - General AI queries
    
    All actions logged with scope and permission checks.
    """
    lawyer_id = current_lawyer["lawyer_id"]
    correlation_id = get_correlation_id()
    
    response = await junior_service.process_omniprompt(
        query=request.query,
        lawyer_id=lawyer_id,
        client_id=request.client_id,
        pipeline_id=request.pipeline_id,
        correlation_id=correlation_id
    )
    
    return response

