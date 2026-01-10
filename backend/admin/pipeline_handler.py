"""
Dynamic Pipeline Handler
Executes LLM pipelines with circuit breaker, fallbacks, and async processing
"""
import asyncio
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime
import time

from admin.models import (
    LLMProvider, ModuleType, PipelineExecutionRequest,
    PipelineExecutionResponse
)
from admin.database import (
    get_prompt_by_module, get_llm_config, update_llm_stats,
    log_llm_request, reset_circuit_breaker
)

logger = logging.getLogger(__name__)


class PipelineHandler:
    """Handles dynamic LLM pipeline execution"""
    
    def __init__(self):
        self.timeout_seconds = 60
        self.max_retries = 2
    
    async def execute_pipeline(
        self,
        request: PipelineExecutionRequest
    ) -> PipelineExecutionResponse:
        """
        Execute a complete LLM pipeline for a module
        """
        start_time = time.time()
        
        # Get prompt configuration for the module
        prompt = await get_prompt_by_module(request.module)
        if not prompt:
            return PipelineExecutionResponse(
                success=False,
                intermediate_results=[],
                total_time_seconds=time.time() - start_time,
                total_tokens_used=0,
                llms_used=[],
                errors=[f"No active prompt found for module: {request.module}"]
            )
        
        # Execute pipeline
        intermediate_results = []
        total_tokens = 0
        errors = []
        llms_used = []
        
        current_input = request.query
        
        for llm_provider in prompt.pipeline_order:
            try:
                # Execute LLM
                # Note: query already contains the combined format + lawyer's input
                result = await self._execute_llm(
                    llm_provider=llm_provider,
                    prompt_instruction="",  # Don't duplicate - query already has format
                    query=current_input,
                    prompt_id=prompt.id
                )
                
                if result["success"]:
                    intermediate_results.append({
                        "llm": llm_provider.value,
                        "response": result["response"],
                        "tokens_used": result["tokens_used"],
                        "response_time_ms": result["response_time_ms"]
                    })
                    
                    total_tokens += result["tokens_used"]
                    llms_used.append(llm_provider)
                    
                    # Use output as input for next LLM in pipeline
                    current_input = result["response"]
                else:
                    errors.append(f"{llm_provider.value}: {result['error']}")
                    logger.warning(f"LLM {llm_provider.value} failed, continuing pipeline")
                    
            except Exception as e:
                error_msg = f"{llm_provider.value}: {str(e)}"
                errors.append(error_msg)
                logger.error(f"Error executing LLM {llm_provider.value}: {e}")
        
        # Final response is the last successful result
        final_response = None
        if intermediate_results:
            final_response = intermediate_results[-1]["response"]
        
        total_time = time.time() - start_time
        
        return PipelineExecutionResponse(
            success=len(intermediate_results) > 0,
            final_response=final_response,
            intermediate_results=intermediate_results,
            total_time_seconds=total_time,
            total_tokens_used=total_tokens,
            llms_used=llms_used,
            errors=errors
        )
    
    async def _execute_llm(
        self,
        llm_provider: LLMProvider,
        prompt_instruction: str,
        query: str,
        prompt_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Execute a single LLM with circuit breaker and timeout
        """
        start_time = time.time()
        
        # Get LLM configuration
        config = await get_llm_config(llm_provider)
        if not config:
            return {
                "success": False,
                "error": f"LLM {llm_provider.value} not configured",
                "response_time_ms": (time.time() - start_time) * 1000
            }
        
        if not config.is_active:
            return {
                "success": False,
                "error": f"LLM {llm_provider.value} is disabled",
                "response_time_ms": (time.time() - start_time) * 1000
            }
        
        # Check circuit breaker
        if config.circuit_breaker_state == "OPEN":
            logger.warning(f"Circuit breaker OPEN for {llm_provider.value}")
            
            # Try to reset circuit breaker after 5 minutes
            if config.circuit_breaker_last_failure:
                minutes_since_failure = (datetime.utcnow() - config.circuit_breaker_last_failure).total_seconds() / 60
                if minutes_since_failure >= 5:
                    await reset_circuit_breaker(llm_provider)
                    logger.info(f"Circuit breaker reset attempted for {llm_provider.value}")
                else:
                    return {
                        "success": False,
                        "error": f"Circuit breaker OPEN (retry in {5 - int(minutes_since_failure)} minutes)",
                        "response_time_ms": (time.time() - start_time) * 1000
                    }
        
        # Execute LLM request with timeout
        try:
            response = await asyncio.wait_for(
                self._call_llm_api(llm_provider, config, prompt_instruction, query),
                timeout=config.timeout_seconds
            )
            
            response_time_ms = (time.time() - start_time) * 1000
            
            # Update statistics
            await update_llm_stats(
                llm_name=llm_provider,
                success=True,
                response_time_ms=response_time_ms,
                tokens_used=response.get("tokens_used", 0)
            )
            
            # Log request
            await log_llm_request(
                llm_provider=llm_provider,
                request_data={"prompt": prompt_instruction, "query": query},
                success=True,
                response_time_ms=response_time_ms,
                response_data=response,
                tokens_used=response.get("tokens_used", 0),
                prompt_id=prompt_id
            )
            
            return {
                "success": True,
                "response": response.get("text", ""),
                "tokens_used": response.get("tokens_used", 0),
                "response_time_ms": response_time_ms
            }
            
        except asyncio.TimeoutError:
            error_msg = f"Timeout after {config.timeout_seconds}s"
            response_time_ms = (time.time() - start_time) * 1000
            
            await update_llm_stats(
                llm_name=llm_provider,
                success=False,
                response_time_ms=response_time_ms,
                error=error_msg
            )
            
            await log_llm_request(
                llm_provider=llm_provider,
                request_data={"prompt": prompt_instruction, "query": query},
                success=False,
                response_time_ms=response_time_ms,
                error=error_msg,
                prompt_id=prompt_id
            )
            
            return {
                "success": False,
                "error": error_msg,
                "response_time_ms": response_time_ms
            }
            
        except Exception as e:
            error_msg = str(e)
            response_time_ms = (time.time() - start_time) * 1000
            
            await update_llm_stats(
                llm_name=llm_provider,
                success=False,
                response_time_ms=response_time_ms,
                error=error_msg
            )
            
            await log_llm_request(
                llm_provider=llm_provider,
                request_data={"prompt": prompt_instruction, "query": query},
                success=False,
                response_time_ms=response_time_ms,
                error=error_msg,
                prompt_id=prompt_id
            )
            
            return {
                "success": False,
                "error": error_msg,
                "response_time_ms": response_time_ms
            }
    
    async def _call_llm_api(
        self,
        llm_provider: LLMProvider,
        config: Any,
        prompt_instruction: str,
        query: str
    ) -> Dict[str, Any]:
        """
        Call the actual LLM API - DeepSeek Integration
        """
        import httpx
        import os
        
        # Get API key from config or environment
        api_key = config.api_key if hasattr(config, 'api_key') and config.api_key else os.getenv("DEEPSEEK_API_KEY")
        
        if not api_key:
            logger.error(f"No API key for {llm_provider.value}")
            return {
                "text": f"[Error: No API key configured for {llm_provider.value}]",
                "tokens_used": 0
            }
        
        # Build full prompt
        # If prompt_instruction is empty, query already contains everything
        if prompt_instruction:
            full_prompt = f"{prompt_instruction}\n\n{query}"
        else:
            full_prompt = query  # Query already has format template + lawyer's input
        
        try:
            # DeepSeek API call
            if llm_provider == LLMProvider.DEEPSEEK:
                async with httpx.AsyncClient() as client:
                    response = await client.post(
                        "https://api.deepseek.com/v1/chat/completions",
                        headers={
                            "Authorization": f"Bearer {api_key}",
                            "Content-Type": "application/json"
                        },
                        json={
                            "model": "deepseek-chat",
                            "messages": [
                                {"role": "system", "content": "You are a legal expert specializing in Indian law."},
                                {"role": "user", "content": full_prompt}
                            ],
                            "temperature": config.temperature if hasattr(config, 'temperature') else 0.3,
                            "max_tokens": config.max_tokens if hasattr(config, 'max_tokens') else 4000
                        },
                        timeout=120.0
                    )
                    
                    if response.status_code == 200:
                        data = response.json()
                        text = data["choices"][0]["message"]["content"]
                        tokens = data.get("usage", {}).get("total_tokens", 0)
                        
                        logger.info(f"DeepSeek API success: {tokens} tokens, {len(text)} chars")
                        
                        return {
                            "text": text,
                            "tokens_used": tokens
                        }
                    else:
                        error_msg = f"DeepSeek API error: {response.status_code} - {response.text}"
                        logger.error(error_msg)
                        return {
                            "text": f"[Error: {error_msg}]",
                            "tokens_used": 0
                        }
            
            # LegalBERT (using DeepSeek API with legal focus)
            elif llm_provider == LLMProvider.LEGALBERT:
                # Use DeepSeek with legal-focused system prompt
                async with httpx.AsyncClient() as client:
                    response = await client.post(
                        "https://api.deepseek.com/v1/chat/completions",
                        headers={
                            "Authorization": f"Bearer {api_key}",
                            "Content-Type": "application/json"
                        },
                        json={
                            "model": "deepseek-chat",
                            "messages": [
                                {"role": "system", "content": "You are LegalBERT, a specialized legal AI trained on Indian law. Provide precise legal analysis with case citations."},
                                {"role": "user", "content": full_prompt}
                            ],
                            "temperature": 0.2,  # Lower for legal precision
                            "max_tokens": config.max_tokens if hasattr(config, 'max_tokens') else 4000
                        },
                        timeout=120.0
                    )
                    
                    if response.status_code == 200:
                        data = response.json()
                        text = data["choices"][0]["message"]["content"]
                        tokens = data.get("usage", {}).get("total_tokens", 0)
                        
                        logger.info(f"LegalBERT (DeepSeek) success: {tokens} tokens, {len(text)} chars")
                        
                        return {
                            "text": text,
                            "tokens_used": tokens
                        }
                    else:
                        error_msg = f"LegalBERT API error: {response.status_code}"
                        logger.error(error_msg)
                        return {
                            "text": f"[Error: {error_msg}]",
                            "tokens_used": 0
                        }
            
            # Other LLM providers
            else:
                logger.warning(f"LLM {llm_provider.value} not implemented yet")
                return {
                    "text": f"[{llm_provider.value} integration pending]",
                    "tokens_used": 0
                }
                
        except Exception as e:
            error_msg = f"API call failed: {str(e)}"
            logger.error(error_msg)
            return {
                "text": f"[Error: {error_msg}]",
                "tokens_used": 0
            }


# Global pipeline handler instance
pipeline_handler = PipelineHandler()

