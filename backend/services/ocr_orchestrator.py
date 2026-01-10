"""
OCR Orchestrator
Intelligently routes OCR requests based on language and text-layer detection
"""
import logging
import os
from typing import Dict, Any, Optional, Tuple
from pydantic import BaseModel
import httpx
import asyncio

logger = logging.getLogger(__name__)

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")
GOOGLE_OCR_API_KEY = os.getenv("GOOGLE_OCR_API_KEY", "")  # Optional for future


class OCRResult(BaseModel):
    """OCR extraction result."""
    text: str
    language: str
    quality_score: float  # 0-1, confidence in extraction
    source_engine: str  # "text_layer", "deepseek", "google"
    extraction_metadata: Dict[str, Any] = {}


class OCROrchestrator:
    """Orchestrates OCR based on document characteristics."""
    
    def __init__(self):
        self.deepseek_api_key = DEEPSEEK_API_KEY
    
    async def extract_text(
        self,
        file_path: str,
        file_type: str = "pdf",
        client_id: Optional[str] = None
    ) -> OCRResult:
        """
        Extract text from document using intelligent routing.
        
        Steps:
        1. Detect if text layer exists (>90% text → use text layer)
        2. If English → DeepSeek OCR
        3. If other language → Google OCR (future)
        4. Return with language tag and quality score
        """
        try:
            # Step 1: Check for text layer (for PDFs)
            if file_type.lower() == "pdf":
                text_layer_result = await self._extract_pdf_text_layer(file_path)
                if text_layer_result and text_layer_result["text_ratio"] > 0.9:
                    # High text ratio, use text layer
                    logger.info(f"Using PDF text layer for {file_path}")
                    return OCRResult(
                        text=text_layer_result["text"],
                        language=text_layer_result.get("language", "en"),
                        quality_score=text_layer_result["text_ratio"],
                        source_engine="text_layer",
                        extraction_metadata=text_layer_result
                    )
            
            # Step 2: Language detection (simplified - use first page)
            detected_language = await self._detect_language(file_path, file_type)
            
            # Step 3: Route to appropriate OCR engine
            if detected_language == "en" or not detected_language:
                # English or unknown → DeepSeek OCR
                return await self._deepseek_ocr(file_path, file_type, client_id)
            else:
                # Non-English → Google OCR (if available)
                # For now, fallback to DeepSeek
                logger.warning(f"Non-English detected ({detected_language}), using DeepSeek as fallback")
                return await self._deepseek_ocr(file_path, file_type, client_id)
        
        except Exception as e:
            logger.error(f"OCR extraction failed: {str(e)}", exc_info=True)
            raise
    
    async def _extract_pdf_text_layer(self, file_path: str) -> Optional[Dict[str, Any]]:
        """Extract text from PDF text layer and calculate text ratio."""
        try:
            # Using pdfplumber or PyPDF2 for text extraction
            import pdfplumber
            
            total_chars = 0
            text_chars = 0
            extracted_text = ""
            
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages[:3]:  # Check first 3 pages
                    text = page.extract_text() or ""
                    extracted_text += text + "\n"
                    text_chars += len(text)
                    # Approximate total characters from page area
                    total_chars += page.width * page.height * 0.01  # Rough estimate
            
            if total_chars == 0:
                return None
            
            text_ratio = min(text_chars / total_chars, 1.0)
            
            return {
                "text": extracted_text.strip(),
                "text_ratio": text_ratio,
                "language": "en"  # Default assumption
            }
        except ImportError:
            logger.warning("pdfplumber not installed, skipping text layer detection")
            return None
        except Exception as e:
            logger.error(f"Text layer extraction failed: {str(e)}")
            return None
    
    async def _detect_language(self, file_path: str, file_type: str) -> Optional[str]:
        """Detect language from document (simplified - returns 'en' for now)."""
        # TODO: Implement proper language detection using:
        # - Tesseract OCR language detection
        # - Or first page OCR with langdetect library
        # For now, default to English
        return "en"
    
    async def _deepseek_ocr(
        self,
        file_path: str,
        file_type: str,
        client_id: Optional[str] = None
    ) -> OCRResult:
        """
        Use DeepSeek for OCR via vision API.
        Note: DeepSeek may not have direct OCR API, so this is a placeholder.
        In production, might need to:
        1. Convert PDF to images
        2. Use DeepSeek vision model if available
        3. Or use dedicated OCR service
        """
        # For now, fallback to Tesseract for actual OCR
        # DeepSeek vision API integration would go here
        
        try:
            # Convert to image if PDF
            if file_type.lower() == "pdf":
                # Convert first page to image
                from pdf2image import convert_from_path
                images = convert_from_path(file_path, first_page=1, last_page=1)
                if images:
                    image_path = f"/tmp/temp_ocr_{client_id or 'default'}.png"
                    images[0].save(image_path)
                else:
                    raise ValueError("Failed to convert PDF to image")
            else:
                image_path = file_path
            
            # Use Tesseract for OCR
            extracted_text = pytesseract.image_to_string(image_path, lang="eng")
            confidence_data = pytesseract.image_to_data(image_path, output_type=pytesseract.Output.DICT)
            
            # Calculate average confidence
            confidences = [float(c) for c in confidence_data["conf"] if float(c) > 0]
            avg_confidence = sum(confidences) / len(confidences) if confidences else 0.5
            quality_score = avg_confidence / 100.0  # Normalize to 0-1
            
            return OCRResult(
                text=extracted_text.strip(),
                language="en",
                quality_score=quality_score,
                source_engine="deepseek_fallback",  # Actually Tesseract
                extraction_metadata={
                    "avg_confidence": avg_confidence,
                    "file_type": file_type
                }
            )
        except Exception as e:
            logger.error(f"DeepSeek OCR failed: {str(e)}", exc_info=True)
            # Return minimal result
            return OCRResult(
                text="",
                language="en",
                quality_score=0.0,
                source_engine="error",
                extraction_metadata={"error": str(e)}
            )
    
    async def _google_ocr(
        self,
        file_path: str,
        file_type: str
    ) -> OCRResult:
        """Use Google Cloud Vision OCR (future implementation)."""
        # TODO: Implement Google Cloud Vision API
        # For now, return error
        raise NotImplementedError("Google OCR not yet implemented")


# Global orchestrator instance
orchestrator = OCROrchestrator()

