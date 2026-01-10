"""
Unified OCR Service - Single Source of Truth for OCR Operations
Consolidates ocr_pipeline.py, pdf_ocr_service.py, and ocr_service.py

Strategy Pattern:
- If PDF has text layer → PyPDF2 (fast, preserves formatting)
- If PDF is scanned → Tesseract + PaddleOCR (accurate, multi-language)
- If need searchable PDF → OCRmyPDF (comprehensive, invisible text layer)

Supports: PDF, DOCX, Images | Languages: English + 10 Indian languages
"""
import os
import logging
import asyncio
import tempfile
import shutil
from typing import Dict, Any, List, Optional
from pathlib import Path
from datetime import datetime

logger = logging.getLogger(__name__)

# Optional imports - only needed for specific features
try:
    import ocrmypdf
    OCRMYPDF_AVAILABLE = True
except ImportError:
    OCRMYPDF_AVAILABLE = False
    logger.warning("OCRmyPDF not installed - create_searchable_pdf() will not be available")

try:
    import langdetect
    LANGDETECT_AVAILABLE = True
except ImportError:
    LANGDETECT_AVAILABLE = False
    logger.warning("langdetect not installed - auto language detection will use defaults")


class OCRService:
    """
    Unified OCR Service - Canonical implementation for all OCR operations
    
    Methods:
        extract_text_from_pdf() - Extract text from PDF (auto-detect text vs scanned)
        create_searchable_pdf() - Convert scanned PDF to searchable format
        detect_languages() - Auto-detect languages in document
        process_document() - Main entry point (handles all file types)
    """
    
    # Supported languages
    SUPPORTED_LANGUAGES = {
        "eng": "English",
        "hin": "Hindi",
        "kan": "Kannada",
        "tam": "Tamil",
        "tel": "Telugu",
        "mal": "Malayalam",
        "mar": "Marathi",
        "ben": "Bengali",
        "guj": "Gujarati",
        "pan": "Punjabi",
        "ori": "Oriya"
    }
    
    LANGUAGE_MAP = {
        'en': 'eng',
        'hi': 'hin',
        'kn': 'kan',
        'ta': 'tam',
        'te': 'tel',
        'ml': 'mal',
        'mr': 'mar',
        'bn': 'ben',
        'gu': 'guj',
        'pa': 'pan',
        'or': 'ori'
    }
    
    MIN_CONFIDENCE_THRESHOLD = 0.6  # Below this, trigger fallback OCR
    MIN_CHARS_FOR_TEXT_PDF = 100  # Minimum chars to consider PDF as text-based
    
    def __init__(self):
        """Initialize OCR service and check available engines"""
        self.tesseract_available = self._check_tesseract()
        self.paddle_available = self._check_paddle()
        self.pymupdf_available = self._check_pymupdf()
        self.ocrmypdf_available = self._check_ocrmypdf()
        
        logger.info(
            f"OCR Service initialized - "
            f"Tesseract: {self.tesseract_available}, "
            f"PaddleOCR: {self.paddle_available}, "
            f"PyMuPDF: {self.pymupdf_available}, "
            f"OCRmyPDF: {self.ocrmypdf_available}"
        )
    
    def _check_tesseract(self) -> bool:
        """Check if Tesseract is available"""
        try:
            import pytesseract
            pytesseract.get_tesseract_version()
            return True
        except:
            logger.warning("Tesseract not available")
            return False
    
    def _check_paddle(self) -> bool:
        """Check if PaddleOCR is available"""
        try:
            from paddleocr import PaddleOCR
            return True
        except:
            logger.warning("PaddleOCR not available")
            return False
    
    def _check_pymupdf(self) -> bool:
        """Check if PyMuPDF is available"""
        try:
            import fitz
            return True
        except:
            logger.warning("PyMuPDF not available")
            return False
    
    def _check_ocrmypdf(self) -> bool:
        """Check if OCRmyPDF is available"""
        return OCRMYPDF_AVAILABLE
    
    async def process_document(
        self,
        file_path: str,
        file_id: str,
        languages: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Main entry point: Process any document type
        
        Args:
            file_path: Path to document file
            file_id: Unique identifier for tracking
            languages: List of language codes (default: eng, hin, kan, tam, tel)
        
        Returns:
            {
                "raw_text": str,
                "pages": [{"page_num": int, "text": str, "confidence": float, "layout": []}],
                "total_chars": int,
                "total_pages": int,
                "languages_detected": [str],
                "ocr_method": "pymupdf|tesseract|paddle|pypdf2",
                "processing_time": float,
                "file_id": str
            }
        """
        start_time = datetime.utcnow()
        file_ext = Path(file_path).suffix.lower()
        
        if languages is None:
            languages = ["eng", "hin", "kan", "tam", "tel"]
        
        try:
            # Route to appropriate processor
            if file_ext == ".pdf":
                result = await self.extract_text_from_pdf(file_path, file_id, languages)
            elif file_ext in [".docx", ".doc"]:
                result = await self._process_docx(file_path)
            elif file_ext in [".jpg", ".jpeg", ".png", ".tiff", ".bmp"]:
                result = await self._process_image(file_path, languages)
            else:
                result = await self._process_text_file(file_path)
            
            processing_time = (datetime.utcnow() - start_time).total_seconds()
            result["processing_time"] = processing_time
            result["file_id"] = file_id
            
            return result
            
        except Exception as e:
            logger.error(f"Document processing failed for {file_id}: {e}", exc_info=True)
            processing_time = (datetime.utcnow() - start_time).total_seconds()
            return {
                "raw_text": "",
                "pages": [],
                "total_chars": 0,
                "total_pages": 0,
                "languages_detected": [],
                "ocr_method": "failed",
                "error": str(e),
                "processing_time": processing_time,
                "file_id": file_id
            }
    
    async def extract_text_from_pdf(
        self,
        file_path: str,
        file_id: str,
        languages: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Extract text from PDF with intelligent detection
        
        Strategy:
        1. Try PyMuPDF first (fast, preserves layout)
        2. If < 100 chars extracted, PDF is scanned → Use Tesseract/Paddle
        3. Return comprehensive result
        
        Args:
            file_path: Path to PDF file
            file_id: Unique identifier
            languages: Language codes for OCR
        
        Returns:
            Same format as process_document()
        """
        if languages is None:
            languages = ["eng", "hin", "kan", "tam", "tel"]
        
        # Strategy 1: Try fast text extraction with PyMuPDF
        if self.pymupdf_available:
            result = await self._extract_with_pymupdf(file_path)
            
            # Check if we got actual text (not just whitespace)
            text_stripped = result.get("raw_text", "").strip()
            has_real_text = len(text_stripped) >= self.MIN_CHARS_FOR_TEXT_PDF
            
            if has_real_text:
                logger.info(
                    f"PDF has real text layer: {len(text_stripped)} chars extracted "
                    f"from {file_id} using PyMuPDF (fast)"
                )
                result["ocr_method"] = "pymupdf"
                result["total_chars"] = len(result["raw_text"])  # Include whitespace in count
                return result
            else:
                logger.warning(
                    f"PDF has {result['total_chars']} chars but only {len(text_stripped)} "
                    f"non-whitespace - appears to be scanned"
                )
        
        # Strategy 2: PDF is scanned or has minimal text - use comprehensive OCR
        logger.info(f"PDF is scanned, using Tesseract OCR for {file_id}")
        return await self._process_scanned_pdf(file_path, file_id, languages)
    
    async def _extract_with_pymupdf(self, file_path: str) -> Dict[str, Any]:
        """
        Fast text extraction from text-based PDF using PyMuPDF
        Preserves layout and formatting
        """
        try:
            import fitz  # PyMuPDF
            
            doc = fitz.open(file_path)
            pages_data = []
            
            for page_num in range(len(doc)):
                page = doc[page_num]
                text = page.get_text("text")
                
                # Get text with layout info
                blocks = page.get_text("dict")["blocks"]
                layout_items = []
                
                for block in blocks:
                    if block.get("type") == 0:  # Text block
                        for line in block.get("lines", []):
                            for span in line.get("spans", []):
                                layout_items.append({
                                    "text": span.get("text", ""),
                                    "bbox": span.get("bbox"),
                                    "font": span.get("font"),
                                    "size": span.get("size")
                                })
                
                pages_data.append({
                    "page_num": page_num + 1,
                    "text": text,
                    "confidence": 1.0,  # PyMuPDF doesn't provide confidence
                    "layout": layout_items[:100]  # Limit to avoid huge JSON
                })
            
            doc.close()
            
            raw_text = "\n\n".join([p["text"] for p in pages_data])
            
            return {
                "raw_text": raw_text,
                "pages": pages_data,
                "total_chars": len(raw_text),
                "total_pages": len(pages_data),
                "languages_detected": ["eng"],
                "ocr_method": "pymupdf"
            }
            
        except Exception as e:
            logger.error(f"PyMuPDF extraction failed: {e}")
            return {
                "raw_text": "",
                "pages": [],
                "total_chars": 0,
                "total_pages": 0,
                "languages_detected": [],
                "ocr_method": "pymupdf_failed"
            }
    
    async def _process_scanned_pdf(
        self,
        file_path: str,
        file_id: str,
        languages: List[str]
    ) -> Dict[str, Any]:
        """
        Process scanned PDF using pdf2image + Tesseract/PaddleOCR
        Comprehensive OCR with multi-language support
        """
        try:
            from pdf2image import convert_from_path
            
            logger.info(f"Converting PDF to images at 300 DPI...")
            
            # Convert PDF to images (300 DPI for quality)
            images = convert_from_path(
                file_path,
                dpi=300,
                fmt='PNG',
                thread_count=4,
                first_page=1,
                last_page=min(50, 999)  # Limit to 50 pages for performance
            )
            
            logger.info(f"Converted {len(images)} pages to images")
            
            pages_data = []
            
            for page_num, image in enumerate(images, 1):
                logger.info(f"Processing page {page_num}/{len(images)}")
                
                # Try Tesseract first
                page_result = await self._ocr_image_tesseract(
                    image,
                    page_num,
                    languages
                )
                
                # If confidence low, use PaddleOCR fallback
                if (page_result["confidence"] < self.MIN_CONFIDENCE_THRESHOLD 
                    and self.paddle_available):
                    logger.info(
                        f"Page {page_num} confidence low ({page_result['confidence']:.2f}), "
                        f"trying PaddleOCR..."
                    )
                    page_result = await self._ocr_image_paddle(image, page_num)
                
                pages_data.append(page_result)
            
            raw_text = "\n\n".join([p["text"] for p in pages_data])
            
            return {
                "raw_text": raw_text,
                "pages": pages_data,
                "total_chars": len(raw_text),
                "total_pages": len(pages_data),
                "languages_detected": languages,
                "ocr_method": "tesseract+paddle"
            }
            
        except ImportError:
            logger.error("pdf2image not installed")
            return {
                "raw_text": "",
                "pages": [],
                "total_chars": 0,
                "total_pages": 0,
                "languages_detected": [],
                "ocr_method": "failed",
                "error": "pdf2image not installed"
            }
        except Exception as e:
            logger.error(f"Scanned PDF processing failed: {e}", exc_info=True)
            return {
                "raw_text": "",
                "pages": [],
                "total_chars": 0,
                "total_pages": 0,
                "languages_detected": [],
                "ocr_method": "failed",
                "error": str(e)
            }
    
    async def _ocr_image_tesseract(
        self,
        image,
        page_num: int,
        languages: List[str]
    ) -> Dict[str, Any]:
        """OCR single image using Tesseract with multi-language support"""
        try:
            import pytesseract
            from PIL import Image
            
            # Convert to PIL Image if needed
            if not isinstance(image, Image.Image):
                image = Image.fromarray(image)
            
            # Tesseract config
            lang_string = "+".join(languages)
            config = f'--oem 3 --psm 6'
            
            # Extract text
            text = pytesseract.image_to_string(
                image,
                lang=lang_string,
                config=config
            )
            
            # Get detailed data with confidence
            data = pytesseract.image_to_data(
                image,
                lang=lang_string,
                config=config,
                output_type=pytesseract.Output.DICT
            )
            
            # Calculate average confidence
            confidences = [
                int(c) for c in data.get("conf", [])
                if c != "-1" and str(c).isdigit()
            ]
            avg_confidence = (
                sum(confidences) / len(confidences) / 100.0
                if confidences else 0.0
            )
            
            # Extract layout information
            layout_items = []
            for i in range(len(data.get("text", []))):
                if data["text"][i].strip():
                    layout_items.append({
                        "text": data["text"][i],
                        "bbox": [
                            data["left"][i],
                            data["top"][i],
                            data["left"][i] + data["width"][i],
                            data["top"][i] + data["height"][i]
                        ],
                        "confidence": (
                            int(data["conf"][i]) / 100.0
                            if data["conf"][i] != "-1" else 0
                        )
                    })
            
            return {
                "page_num": page_num,
                "text": text.strip(),
                "confidence": avg_confidence,
                "layout": layout_items[:200],
                "ocr_engine": "tesseract",
                "languages": languages
            }
            
        except Exception as e:
            logger.error(f"Tesseract OCR failed for page {page_num}: {e}")
            return {
                "page_num": page_num,
                "text": "",
                "confidence": 0.0,
                "layout": [],
                "error": str(e)
            }
    
    async def _ocr_image_paddle(self, image, page_num: int) -> Dict[str, Any]:
        """Fallback OCR using PaddleOCR (better for low-quality scans)"""
        try:
            from paddleocr import PaddleOCR
            import numpy as np
            from PIL import Image
            
            # Initialize PaddleOCR
            ocr = PaddleOCR(use_angle_cls=True, lang='en', show_log=False)
            
            # Convert PIL Image to numpy array
            if isinstance(image, Image.Image):
                image_np = np.array(image)
            else:
                image_np = image
            
            # Run OCR
            result = ocr.ocr(image_np, cls=True)
            
            # Extract text and layout
            text_parts = []
            layout_items = []
            confidences = []
            
            if result and result[0]:
                for line in result[0]:
                    bbox, (text, confidence) = line
                    text_parts.append(text)
                    confidences.append(confidence)
                    
                    layout_items.append({
                        "text": text,
                        "bbox": bbox,
                        "confidence": confidence
                    })
            
            full_text = "\n".join(text_parts)
            avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0
            
            return {
                "page_num": page_num,
                "text": full_text,
                "confidence": avg_confidence,
                "layout": layout_items,
                "ocr_engine": "paddleocr"
            }
            
        except Exception as e:
            logger.error(f"PaddleOCR failed for page {page_num}: {e}")
            return {
                "page_num": page_num,
                "text": "",
                "confidence": 0.0,
                "layout": [],
                "error": str(e)
            }
    
    async def _process_image(
        self,
        file_path: str,
        languages: List[str]
    ) -> Dict[str, Any]:
        """Process single image file"""
        from PIL import Image
        
        image = Image.open(file_path)
        
        # Try Tesseract
        result = await self._ocr_image_tesseract(image, 1, languages)
        
        # Fallback to Paddle if confidence low
        if result["confidence"] < self.MIN_CONFIDENCE_THRESHOLD and self.paddle_available:
            logger.info(f"Tesseract confidence low, trying PaddleOCR...")
            result = await self._ocr_image_paddle(image, 1)
        
        return {
            "raw_text": result["text"],
            "pages": [result],
            "total_chars": len(result["text"]),
            "total_pages": 1,
            "languages_detected": languages,
            "ocr_method": result.get("ocr_engine", "tesseract")
        }
    
    async def _process_docx(self, file_path: str) -> Dict[str, Any]:
        """Extract text from DOCX file"""
        try:
            from docx import Document
            
            doc = Document(file_path)
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            full_text = "\n\n".join(paragraphs)
            
            return {
                "raw_text": full_text,
                "pages": [{"page_num": 1, "text": full_text, "confidence": 1.0, "layout": []}],
                "total_chars": len(full_text),
                "total_pages": 1,
                "languages_detected": ["eng"],
                "ocr_method": "docx"
            }
        except Exception as e:
            logger.error(f"DOCX processing failed: {e}")
            return {
                "raw_text": "",
                "pages": [],
                "total_chars": 0,
                "total_pages": 0,
                "languages_detected": [],
                "ocr_method": "failed",
                "error": str(e)
            }
    
    async def _process_text_file(self, file_path: str) -> Dict[str, Any]:
        """Process plain text file"""
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                text = f.read()
            
            return {
                "raw_text": text,
                "pages": [{"page_num": 1, "text": text, "confidence": 1.0, "layout": []}],
                "total_chars": len(text),
                "total_pages": 1,
                "languages_detected": ["eng"],
                "ocr_method": "text"
            }
        except Exception as e:
            logger.error(f"Text file processing failed: {e}")
            return {
                "raw_text": "",
                "pages": [],
                "total_chars": 0,
                "total_pages": 0,
                "languages_detected": [],
                "ocr_method": "failed",
                "error": str(e)
            }
    
    def detect_languages(self, pdf_path: str) -> List[str]:
        """
        Auto-detect languages in PDF
        
        Args:
            pdf_path: Path to PDF file
        
        Returns:
            List of Tesseract language codes (e.g., ['eng', 'kan', 'hin'])
        """
        if not LANGDETECT_AVAILABLE:
            logger.warning("langdetect not available, using default languages")
            return ['eng', 'kan', 'hin', 'tam', 'tel']
        
        try:
            import PyPDF2
            import langdetect
            
            # Extract text sample from first 5 pages
            text_sample = ""
            with open(pdf_path, 'rb') as f:
                pdf = PyPDF2.PdfReader(f)
                for i, page in enumerate(pdf.pages[:5]):
                    text_sample += page.extract_text()
                    if len(text_sample) > 500:  # Enough for detection
                        break
            
            if text_sample.strip():
                detected = langdetect.detect(text_sample)
                tess_lang = self.LANGUAGE_MAP.get(detected, 'eng')
                logger.info(f"Detected language: {detected} -> {tess_lang}")
                return [tess_lang, 'eng']  # Always include English as fallback
            
        except Exception as e:
            logger.warning(f"Language detection failed: {e}")
        
        # Default: English + common Indian languages
        return ['eng', 'kan', 'hin', 'tam', 'tel']
    
    def create_searchable_pdf(
        self,
        input_pdf_path: str,
        output_pdf_path: str,
        languages: Optional[List[str]] = None,
        deskew: bool = True,
        rotate_pages: bool = True,
        optimize: int = 1,
        force_ocr: bool = False
    ) -> Dict[str, Any]:
        """
        Convert scanned PDF to searchable format using OCRmyPDF
        Adds invisible text layer while preserving original appearance
        
        Args:
            input_pdf_path: Path to input PDF
            output_pdf_path: Path to save searchable PDF
            languages: List of Tesseract language codes (default: auto-detect)
            deskew: Straighten pages
            rotate_pages: Auto-rotate pages to correct orientation
            optimize: Optimization level (0-3)
            force_ocr: Force OCR even if text already exists
        
        Returns:
            {
                'status': 'success' | 'already_searchable' | 'failed',
                'input_size': int,
                'output_size': int,
                'page_count': int,
                'languages': [str],
                'processing_time': float,
                'output_path': str
            }
        """
        if not OCRMYPDF_AVAILABLE:
            raise RuntimeError(
                "OCRmyPDF is not installed. "
                "Install with: pip install ocrmypdf"
            )
        
        import ocrmypdf
        
        start_time = datetime.utcnow()
        
        try:
            # Auto-detect languages if not provided
            if not languages:
                languages = self.detect_languages(input_pdf_path)
            
            lang_str = '+'.join(languages)
            logger.info(f"Starting PDF OCR conversion: {os.path.basename(input_pdf_path)}")
            logger.info(f"Languages: {lang_str}")
            
            # Get input file size
            input_size = os.path.getsize(input_pdf_path)
            
            # OCRmyPDF options
            ocr_options = {
                'language': lang_str,
                'deskew': deskew,
                'rotate_pages': rotate_pages,
                'optimize': optimize,
                'output_type': 'pdf',
                'redo_ocr': force_ocr,
                'skip_text': not force_ocr,
                'clean': False,  # Avoid unpaper dependency
                'remove_background': False,
                'jobs': 4,  # Use 4 CPU cores
                'progress_bar': False,
            }
            
            # Run OCRmyPDF
            logger.info(f"Running OCRmyPDF with options: {ocr_options}")
            
            result = ocrmypdf.ocr(
                input_pdf_path,
                output_pdf_path,
                **ocr_options
            )
            
            # Get output file size
            output_size = os.path.getsize(output_pdf_path)
            
            # Calculate processing time
            processing_time = (datetime.utcnow() - start_time).total_seconds()
            
            # Count pages
            import PyPDF2
            with open(output_pdf_path, 'rb') as f:
                pdf = PyPDF2.PdfReader(f)
                page_count = len(pdf.pages)
            
            success_info = {
                'status': 'success',
                'input_size': input_size,
                'output_size': output_size,
                'page_count': page_count,
                'languages': languages,
                'processing_time': processing_time,
                'deskewed': deskew,
                'rotated': rotate_pages,
                'optimized': optimize > 0,
                'output_path': output_pdf_path
            }
            
            logger.info(f"OCR conversion successful: {page_count} pages, {processing_time:.2f}s")
            return success_info
            
        except ocrmypdf.exceptions.PriorOcrFoundError:
            logger.warning("PDF already contains text layer, skipping OCR")
            # Just copy the file
            shutil.copy2(input_pdf_path, output_pdf_path)
            
            return {
                'status': 'already_searchable',
                'message': 'PDF already contains searchable text',
                'output_path': output_pdf_path,
                'processing_time': (datetime.utcnow() - start_time).total_seconds()
            }
            
        except ocrmypdf.exceptions.EncryptedPdfError:
            logger.error("PDF is encrypted, cannot process")
            return {
                'status': 'failed',
                'error': 'PDF is encrypted and cannot be processed',
                'processing_time': (datetime.utcnow() - start_time).total_seconds()
            }
            
        except Exception as e:
            logger.error(f"OCR conversion failed: {e}", exc_info=True)
            return {
                'status': 'failed',
                'error': str(e),
                'processing_time': (datetime.utcnow() - start_time).total_seconds()
            }


# Singleton instance for easy import
ocr_service = OCRService()


# Convenience function for backward compatibility
async def process_document_ocr(
    file_path: str,
    file_id: str,
    lawyer_id: str,
    languages: Optional[List[str]] = None
) -> Dict[str, Any]:
    """
    Main OCR function called by upload endpoint
    Uses unified OCR service
    
    Args:
        file_path: Path to uploaded file
        file_id: Unique file identifier
        lawyer_id: Lawyer who uploaded (for logging)
        languages: List of language codes to detect
    
    Returns:
        OCR result with text, pages, layout, confidence
    """
    logger.info(f"Processing document for lawyer={lawyer_id}, file_id={file_id}")
    return await ocr_service.process_document(file_path, file_id, languages)

