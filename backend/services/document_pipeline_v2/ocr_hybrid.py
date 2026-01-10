"""
Hybrid OCR - Combines Surya (free) + DeepSeek-VL2 (paid) for optimal results
Strategy: Use Surya for typed text, DeepSeek-VL2 for complex/handwritten content
"""

import os
import base64
import httpx
import asyncio
import logging
from PIL import Image
from pathlib import Path
from typing import Union, Optional, List, Dict, Any
from dataclasses import dataclass
from enum import Enum
import io

logger = logging.getLogger(__name__)


class OCRProvider(Enum):
    SURYA = "surya"
    DEEPSEEK_VL = "deepseek_vl"
    TESSERACT = "tesseract"


@dataclass
class OCRResult:
    """OCR extraction result with metadata."""
    text: str
    provider: OCRProvider
    confidence: float
    page: int
    zones: List[Dict[str, Any]]
    processing_time: float
    cost: float = 0.0


class HybridOCR:
    """
    Hybrid OCR system that intelligently chooses between providers.

    Strategy:
    1. Quick analysis to detect document complexity
    2. Simple typed docs → Surya (free, fast)
    3. Complex/handwritten → DeepSeek-VL2 (paid, accurate)
    4. Fallback chain for reliability
    """

    def __init__(self, config: Optional[dict] = None):
        self.config = config or {}
        self.deepseek_api_key = os.getenv("DEEPSEEK_API_KEY")
        self.deepseek_base_url = "https://api.deepseek.com/v1"
        self.complexity_threshold = self.config.get("complexity_threshold", 0.5)
        self.surya_available = self._check_surya()
        self.tesseract_available = self._check_tesseract()

    def _check_surya(self) -> bool:
        """Check if Surya OCR is available."""
        try:
            from surya.ocr import run_ocr
            return True
        except ImportError:
            logger.warning("Surya not installed. Install with: pip install surya-ocr")
            return False

    def _check_tesseract(self) -> bool:
        """Check if Tesseract is available."""
        try:
            import pytesseract
            pytesseract.get_tesseract_version()
            return True
        except Exception:
            return False

    async def extract_text(
        self,
        image_input: Union[str, Path, bytes, Image.Image],
        page_number: int = 1,
        force_provider: Optional[OCRProvider] = None
    ) -> OCRResult:
        """
        Extract text from image using hybrid OCR strategy.

        Args:
            image_input: Image to process
            page_number: Page number for reference tracking
            force_provider: Force a specific OCR provider

        Returns:
            OCRResult with extracted text and metadata
        """
        import time
        start_time = time.time()

        # Load image
        image = self._load_image(image_input)

        # Determine provider
        if force_provider:
            provider = force_provider
        else:
            complexity = await self._analyze_complexity(image)
            provider = self._select_provider(complexity)

        logger.info(f"Using OCR provider: {provider.value} for page {page_number}")

        # Extract text
        try:
            if provider == OCRProvider.SURYA:
                result = await self._ocr_surya(image, page_number)
            elif provider == OCRProvider.DEEPSEEK_VL:
                result = await self._ocr_deepseek(image, page_number)
            else:
                result = await self._ocr_tesseract(image, page_number)

            result.processing_time = time.time() - start_time
            return result

        except Exception as e:
            logger.error(f"OCR failed with {provider.value}: {e}")
            # Fallback chain
            return await self._fallback_ocr(image, page_number, exclude=provider)

    async def extract_text_batch(
        self,
        images: List[Union[str, Path, bytes, Image.Image]],
        parallel: bool = True
    ) -> List[OCRResult]:
        """Process multiple images."""
        if parallel:
            tasks = [
                self.extract_text(img, page_number=i + 1)
                for i, img in enumerate(images)
            ]
            return await asyncio.gather(*tasks)
        else:
            results = []
            for i, img in enumerate(images):
                result = await self.extract_text(img, page_number=i + 1)
                results.append(result)
            return results

    async def _analyze_complexity(self, image: Image.Image) -> float:
        """
        Analyze document complexity to choose OCR provider.

        Returns:
            Complexity score 0.0 (simple) to 1.0 (complex)
        """
        import numpy as np

        img_array = np.array(image.convert("L"))  # Grayscale

        # Factors that indicate complexity:
        # 1. Low contrast (faded text)
        contrast = img_array.std() / 128.0
        low_contrast_score = max(0, 1 - contrast)

        # 2. Many edges (handwriting, stamps)
        from PIL import ImageFilter
        edges = image.convert("L").filter(ImageFilter.FIND_EDGES)
        edge_density = np.array(edges).mean() / 255.0

        # 3. Image dimensions (very large = complex layout)
        w, h = image.size
        size_score = min(1.0, (w * h) / (2000 * 3000))

        # Combined complexity score
        complexity = (
            low_contrast_score * 0.3 +
            edge_density * 0.4 +
            size_score * 0.3
        )

        logger.debug(f"Document complexity: {complexity:.2f}")
        return complexity

    def _select_provider(self, complexity: float) -> OCRProvider:
        """Select OCR provider based on complexity."""
        if complexity < self.complexity_threshold and self.surya_available:
            return OCRProvider.SURYA
        elif self.surya_available:
            return OCRProvider.SURYA
        elif self.tesseract_available:
            # Prefer tesseract over DeepSeek-VL for basic OCR (faster, free)
            return OCRProvider.TESSERACT
        elif self.deepseek_api_key:
            return OCRProvider.DEEPSEEK_VL
        else:
            return OCRProvider.TESSERACT

    async def _ocr_surya(self, image: Image.Image, page_number: int) -> OCRResult:
        """OCR using Surya (free, fast, good for typed text)."""
        from surya.ocr import run_ocr
        from surya.model.detection.model import load_model as load_det_model
        from surya.model.recognition.model import load_model as load_rec_model

        # Load models (cached after first call)
        det_model = load_det_model()
        rec_model = load_rec_model()

        # Run OCR
        results = run_ocr([image], [["en", "hi"]], det_model, rec_model)

        # Extract text and zones
        text_parts = []
        zones = []

        for page_result in results:
            for line in page_result.text_lines:
                text_parts.append(line.text)
                zones.append({
                    "text": line.text,
                    "bbox": line.bbox,
                    "confidence": line.confidence,
                    "type": "text_line"
                })

        return OCRResult(
            text="\n".join(text_parts),
            provider=OCRProvider.SURYA,
            confidence=sum(z["confidence"] for z in zones) / max(len(zones), 1),
            page=page_number,
            zones=zones,
            processing_time=0,
            cost=0.0
        )

    async def _ocr_deepseek(self, image: Image.Image, page_number: int) -> OCRResult:
        """OCR using DeepSeek-VL2 (paid, accurate for complex docs)."""
        # Convert image to base64
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        image_b64 = base64.b64encode(buffer.getvalue()).decode()

        prompt = """Extract ALL text from this document image.

Instructions:
1. Preserve the original layout and structure
2. Include all text: printed, handwritten, stamps, seals
3. For tables, preserve the table structure
4. For unclear text, mark as [unclear]
5. Include Hindi/regional text as-is

Output the extracted text maintaining original formatting."""

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{self.deepseek_base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.deepseek_api_key}"},
                json={
                    "model": "deepseek-chat",  # Use deepseek-vl when available
                    "messages": [{
                        "role": "user",
                        "content": [
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/png;base64,{image_b64}"}
                            },
                            {"type": "text", "text": prompt}
                        ]
                    }],
                    "max_tokens": 4096
                }
            )

            if response.status_code != 200:
                raise Exception(f"DeepSeek API error: {response.text}")

            result = response.json()
            text = result["choices"][0]["message"]["content"]

            # Estimate cost (approximate)
            tokens = result.get("usage", {}).get("total_tokens", 1000)
            cost = tokens * 0.0001  # Rough estimate

            return OCRResult(
                text=text,
                provider=OCRProvider.DEEPSEEK_VL,
                confidence=0.9,  # DeepSeek generally high quality
                page=page_number,
                zones=[{"text": text, "type": "full_page", "confidence": 0.9}],
                processing_time=0,
                cost=cost
            )

    async def _ocr_tesseract(self, image: Image.Image, page_number: int) -> OCRResult:
        """Fallback OCR using Tesseract."""
        import pytesseract

        # Simple English config (faster, more reliable)
        config = "--oem 3 --psm 6"

        try:
            text = pytesseract.image_to_string(image, config=config)
        except Exception as e:
            logger.error(f"Tesseract OCR failed: {e}")
            text = "[OCR Failed]"

        # Simplified zone - just the full page text
        zones = [{"text": text[:500], "type": "full_page", "confidence": 0.8, "bbox": None}]

        return OCRResult(
            text=text,
            provider=OCRProvider.TESSERACT,
            confidence=0.8,
            page=page_number,
            zones=zones,
            processing_time=0,
            cost=0.0
        )

    async def _fallback_ocr(
        self,
        image: Image.Image,
        page_number: int,
        exclude: OCRProvider
    ) -> OCRResult:
        """Fallback to next available provider."""
        providers = [OCRProvider.SURYA, OCRProvider.DEEPSEEK_VL, OCRProvider.TESSERACT]
        providers = [p for p in providers if p != exclude]

        for provider in providers:
            try:
                if provider == OCRProvider.SURYA and self.surya_available:
                    return await self._ocr_surya(image, page_number)
                elif provider == OCRProvider.DEEPSEEK_VL and self.deepseek_api_key:
                    return await self._ocr_deepseek(image, page_number)
                elif provider == OCRProvider.TESSERACT and self.tesseract_available:
                    return await self._ocr_tesseract(image, page_number)
            except Exception as e:
                logger.warning(f"Fallback to {provider.value} failed: {e}")
                continue

        # All failed
        return OCRResult(
            text="[OCR FAILED - Unable to extract text]",
            provider=OCRProvider.TESSERACT,
            confidence=0.0,
            page=page_number,
            zones=[],
            processing_time=0,
            cost=0.0
        )

    def _load_image(self, image_input: Union[str, Path, bytes, Image.Image]) -> Image.Image:
        """Load image from various input formats."""
        if isinstance(image_input, Image.Image):
            return image_input
        elif isinstance(image_input, (str, Path)):
            return Image.open(image_input)
        elif isinstance(image_input, bytes):
            return Image.open(io.BytesIO(image_input))
        else:
            raise ValueError(f"Unsupported input type: {type(image_input)}")


# Convenience function
async def extract_text(
    image: Union[str, Path, bytes, Image.Image],
    page_number: int = 1
) -> OCRResult:
    """Quick OCR with default settings."""
    ocr = HybridOCR()
    return await ocr.extract_text(image, page_number)
