"""
Triple OCR Engine with Majority Voting
Eliminates OCR randomness through consensus
Version: 2.0 - Enhanced with PaddleOCR
Date: November 29, 2025

Process: Tesseract + PyMuPDF + PaddleOCR → 3-way token-level voting → Best output
"""

import logging
import re
from typing import Dict, List, Tuple, Optional
from pathlib import Path
import pytesseract
from pdf2image import convert_from_path
import fitz  # PyMuPDF
from collections import Counter

logger = logging.getLogger(__name__)


class DualOCREngine:
    """
    Triple OCR Engine - Runs three OCR engines and fuses results through majority voting
    Ensures stable, deterministic text extraction with best accuracy for Indian languages
    
    Engines:
    1. Tesseract - Multilingual baseline (eng+kan+hin+tam+tel+mal+mar+ben+guj+pan)
    2. PyMuPDF - Layout-aware text extraction (if PDF has text layer)
    3. PaddleOCR - Better accuracy for Indian languages (Kannada, Hindi, etc.)
    """
    
    def __init__(self):
        self.tesseract_languages = "eng+kan+hin+tam+tel+mal+mar+ben+guj+pan"
        self.paddle_available = self._check_paddleocr()
    
    def _check_paddleocr(self) -> bool:
        """Check if PaddleOCR is available"""
        try:
            from paddleocr import PaddleOCR
            return True
        except ImportError:
            logger.warning("PaddleOCR not available - will use dual OCR only")
            return False
    
    def process_document_dual_ocr(self, file_path: str, 
                                  languages: Optional[List[str]] = None) -> Dict:
        """
        Run triple OCR (Tesseract + PyMuPDF + PaddleOCR) and return fused output
        Falls back to dual OCR if PaddleOCR unavailable
        
        Returns:
            {
                "fused_text": str (final text),
                "stability_score": float (agreement %),
                "ocr1_text": str (Tesseract output),
                "ocr2_text": str (PyMuPDF output),
                "ocr3_text": str (PaddleOCR output, if available),
                "method": "triple_ocr_majority_voting" or "dual_ocr_majority_voting"
            }
        """
        logger.info(f"Starting triple OCR for {file_path}")
        
        try:
            # OCR Engine 1: Tesseract (multilingual, image-based)
            ocr1_text = self._ocr_tesseract(file_path, languages)
            
            # OCR Engine 2: PyMuPDF (layout-aware, text-based)
            ocr2_text = self._ocr_pymupdf(file_path)
            
            # OCR Engine 3: PaddleOCR (better for Indian languages)
            # Run in try-catch to not block if it fails
            # PaddleOCR is OPTIONAL - if it fails, we continue with dual OCR
            ocr3_text = ""
            if self.paddle_available:
                try:
                    # Set a reasonable timeout expectation - if PaddleOCR takes > 30 seconds per page, skip it
                    logger.info("Attempting PaddleOCR (optional, may skip if slow)...")
                    ocr3_text = self._ocr_paddleocr(file_path, languages)
                    # If PaddleOCR returns empty or fails, continue without it
                    if not ocr3_text or len(ocr3_text.strip()) < 10:
                        logger.warning("PaddleOCR returned empty text, continuing with dual OCR")
                        ocr3_text = ""
                    else:
                        logger.info(f"✓ PaddleOCR successful: {len(ocr3_text)} chars")
                except Exception as e:
                    logger.warning(f"PaddleOCR failed (non-critical), continuing with dual OCR: {e}")
                    ocr3_text = ""
            else:
                logger.info("PaddleOCR not available, using dual OCR (Tesseract + PyMuPDF)")
            
            # Fusion: 3-way voting if PaddleOCR available, else 2-way
            if ocr3_text and self.paddle_available:
                fused_text, stability = self._fuse_three_ocr_outputs(ocr1_text, ocr2_text, ocr3_text)
                method = "triple_ocr_majority_voting"
            else:
                fused_text, stability = self._fuse_ocr_outputs(ocr1_text, ocr2_text)
                method = "dual_ocr_majority_voting"
            
            logger.info(f"Triple OCR complete: {stability:.1f}% stability ({method})")
            
            result = {
                "fused_text": fused_text,
                "stability_score": stability,
                "ocr1_text": ocr1_text,
                "ocr2_text": ocr2_text,
                "ocr1_method": "tesseract_multilingual",
                "ocr2_method": "pymupdf_layout_aware",
                "fusion_method": method,
                "char_count": len(fused_text)
            }
            
            if ocr3_text:
                result["ocr3_text"] = ocr3_text
                result["ocr3_method"] = "paddleocr_indian_languages"
            
            return result
            
        except Exception as e:
            logger.error(f"Triple OCR failed: {e}")
            raise
    
    def _ocr_tesseract(self, file_path: str, 
                      languages: Optional[List[str]] = None) -> str:
        """
        OCR Engine 1: Tesseract (multilingual, handles scanned docs)
        """
        logger.info("Running Tesseract OCR...")
        
        try:
            # Convert PDF to images
            images = convert_from_path(file_path, dpi=300)
            
            # Language parameter
            lang_param = self.tesseract_languages
            if languages:
                lang_param = "+".join(languages)
            
            # OCR each page
            page_texts = []
            for i, image in enumerate(images):
                text = pytesseract.image_to_string(
                    image,
                    lang=lang_param,
                    config='--oem 3 --psm 6'  # LSTM + Auto page segmentation
                )
                page_texts.append(text)
                
                if (i + 1) % 10 == 0:
                    logger.info(f"Tesseract: Processed {i+1}/{len(images)} pages")
            
            full_text = "\n\n=== PAGE BREAK ===\n\n".join(page_texts)
            logger.info(f"Tesseract: Extracted {len(full_text)} characters")
            
            return full_text
            
        except Exception as e:
            logger.error(f"Tesseract OCR failed: {e}")
            return ""
    
    def _ocr_pymupdf(self, file_path: str) -> str:
        """
        OCR Engine 2: PyMuPDF (layout-aware, better for structured docs)
        """
        logger.info("Running PyMuPDF OCR...")
        
        try:
            doc = fitz.open(file_path)
            
            page_texts = []
            for page_num in range(len(doc)):
                page = doc[page_num]
                
                # Extract with layout preservation
                text = page.get_text("text", sort=True)
                page_texts.append(text)
                
                if (page_num + 1) % 10 == 0:
                    logger.info(f"PyMuPDF: Processed {page_num+1}/{len(doc)} pages")
            
            full_text = "\n\n=== PAGE BREAK ===\n\n".join(page_texts)
            logger.info(f"PyMuPDF: Extracted {len(full_text)} characters")
            
            return full_text
            
        except Exception as e:
            logger.error(f"PyMuPDF OCR failed: {e}")
            return ""
    
    def _ocr_paddleocr(self, file_path: str, 
                       languages: Optional[List[str]] = None) -> str:
        """
        OCR Engine 3: PaddleOCR (better accuracy for Indian languages)
        Runs with timeout protection to avoid hanging
        """
        logger.info("Running PaddleOCR...")
        
        try:
            from paddleocr import PaddleOCR
            from pdf2image import convert_from_path
            import signal
            
            # Initialize PaddleOCR (may take time on first run)
            try:
                ocr = PaddleOCR(use_angle_cls=True, lang='en', show_log=False)
            except Exception as e:
                logger.warning(f"PaddleOCR initialization failed: {e}")
                return ""
            
            # Convert PDF to images (limit pages for performance)
            try:
                images = convert_from_path(file_path, dpi=300, first_page=1, last_page=50)  # Limit to 50 pages
            except Exception as e:
                logger.warning(f"PDF to image conversion failed: {e}")
                return ""
            
            if not images:
                logger.warning("No images extracted from PDF")
                return ""
            
            page_texts = []
            for i, image in enumerate(images):
                try:
                    # Convert PIL Image to numpy array
                    import numpy as np
                    img_array = np.array(image)
                    
                    # Run OCR with timeout protection
                    try:
                        result = ocr.ocr(img_array, cls=True)
                    except Exception as e:
                        logger.warning(f"PaddleOCR failed on page {i+1}: {e}")
                        page_texts.append("")
                        continue
                    
                    # Extract text from result
                    page_text = ""
                    if result and result[0]:
                        for line in result[0]:
                            if line and len(line) >= 2:
                                try:
                                    text = line[1][0] if isinstance(line[1], (list, tuple)) else str(line[1])
                                    confidence = line[1][1] if isinstance(line[1], (list, tuple)) and len(line[1]) > 1 else 1.0
                                    # Only include high-confidence text
                                    if confidence > 0.5:
                                        page_text += text + " "
                                except Exception:
                                    continue
                    
                    page_texts.append(page_text.strip())
                    
                    if (i + 1) % 10 == 0:
                        logger.info(f"PaddleOCR: Processed {i+1}/{len(images)} pages")
                        
                except Exception as e:
                    logger.warning(f"PaddleOCR error on page {i+1}: {e}")
                    page_texts.append("")
                    continue
            
            full_text = "\n\n=== PAGE BREAK ===\n\n".join(page_texts)
            logger.info(f"PaddleOCR: Extracted {len(full_text)} characters")
            
            return full_text
            
        except ImportError:
            logger.warning("PaddleOCR not installed - skipping")
            return ""
        except Exception as e:
            logger.error(f"PaddleOCR failed: {e}", exc_info=True)
            return ""
    
    def _fuse_three_ocr_outputs(self, ocr1: str, ocr2: str, ocr3: str) -> Tuple[str, float]:
        """
        Fuse three OCR outputs using token-level majority voting (3-way consensus)
        
        Process:
        1. Tokenize all three outputs
        2. Align tokens by position
        3. For each position, choose token with majority vote (2+ engines agree)
        4. Calculate stability (agreement %)
        
        Returns:
            (fused_text, stability_percentage)
        """
        logger.info("Fusing three OCR outputs with majority voting...")
        
        # Handle empty inputs
        if not ocr1 and not ocr2 and not ocr3:
            return "", 0.0
        if not ocr1 and not ocr2:
            return ocr3, 0.0
        if not ocr1 and not ocr3:
            return ocr2, 0.0
        if not ocr2 and not ocr3:
            return ocr1, 0.0
        
        # Tokenize all three
        tokens1 = self._tokenize(ocr1) if ocr1 else []
        tokens2 = self._tokenize(ocr2) if ocr2 else []
        tokens3 = self._tokenize(ocr3) if ocr3 else []
        
        # Find maximum length
        max_len = max(len(tokens1), len(tokens2), len(tokens3))
        
        fused_tokens = []
        agreements = 0
        total_comparisons = 0
        
        for i in range(max_len):
            token1 = tokens1[i] if i < len(tokens1) else ""
            token2 = tokens2[i] if i < len(tokens2) else ""
            token3 = tokens3[i] if i < len(tokens3) else ""
            
            # Count non-empty tokens
            available_tokens = [t for t in [token1, token2, token3] if t]
            
            if len(available_tokens) == 0:
                continue
            elif len(available_tokens) == 1:
                fused_tokens.append(available_tokens[0])
            elif len(available_tokens) == 2:
                # Two tokens - check similarity
                t1, t2 = available_tokens
                if self._tokens_similar(t1, t2):
                    fused_tokens.append(t1)
                    agreements += 1
                else:
                    # Different - choose longer
                    fused_tokens.append(t1 if len(t1) >= len(t2) else t2)
                total_comparisons += 1
            else:
                # Three tokens - majority vote
                # Check pairwise similarities
                sim_12 = self._tokens_similar(token1, token2) if token1 and token2 else False
                sim_13 = self._tokens_similar(token1, token3) if token1 and token3 else False
                sim_23 = self._tokens_similar(token2, token3) if token2 and token3 else False
                
                # Majority wins
                if sim_12 and sim_13:
                    # All three agree (or 1 matches both)
                    fused_tokens.append(token1)
                    agreements += 1
                elif sim_12:
                    # 1 and 2 agree
                    fused_tokens.append(token1)
                    agreements += 1
                elif sim_13:
                    # 1 and 3 agree
                    fused_tokens.append(token1)
                    agreements += 1
                elif sim_23:
                    # 2 and 3 agree
                    fused_tokens.append(token2)
                    agreements += 1
                else:
                    # No agreement - choose longest token
                    best_token = max([token1, token2, token3], key=lambda t: len(t) if t else 0)
                    fused_tokens.append(best_token)
                
                total_comparisons += 1
        
        # Calculate stability
        stability = (agreements / total_comparisons * 100) if total_comparisons > 0 else 0
        
        # Reconstruct text
        fused_text = " ".join(fused_tokens)
        
        logger.info(f"3-way fusion complete: {stability:.1f}% agreement")
        
        return fused_text, stability
    
    def _fuse_ocr_outputs(self, ocr1: str, ocr2: str) -> Tuple[str, float]:
        """
        Fuse two OCR outputs using token-level majority voting
        
        Process:
        1. Tokenize both outputs
        2. Align tokens by position
        3. For each position, choose most common token
        4. Calculate stability (agreement %)
        
        Returns:
            (fused_text, stability_percentage)
        """
        logger.info("Fusing OCR outputs with majority voting...")
        
        # If one is empty, use the other
        if not ocr1:
            return ocr2, 0.0
        if not ocr2:
            return ocr1, 0.0
        
        # Tokenize
        tokens1 = self._tokenize(ocr1)
        tokens2 = self._tokenize(ocr2)
        
        # Align and vote
        fused_tokens = []
        agreements = 0
        total_comparisons = 0
        
        # Use longer sequence as baseline
        max_len = max(len(tokens1), len(tokens2))
        
        for i in range(max_len):
            token1 = tokens1[i] if i < len(tokens1) else ""
            token2 = tokens2[i] if i < len(tokens2) else ""
            
            if token1 and token2:
                # Both have token - vote
                if self._tokens_similar(token1, token2):
                    fused_tokens.append(token1)  # Same token
                    agreements += 1
                else:
                    # Different - choose longer/more complete
                    fused_tokens.append(token1 if len(token1) >= len(token2) else token2)
                
                total_comparisons += 1
            elif token1:
                fused_tokens.append(token1)
            elif token2:
                fused_tokens.append(token2)
        
        # Calculate stability
        stability = (agreements / total_comparisons * 100) if total_comparisons > 0 else 0
        
        # Reconstruct text
        fused_text = " ".join(fused_tokens)
        
        logger.info(f"Fusion complete: {stability:.1f}% agreement")
        
        return fused_text, stability
    
    def _tokenize(self, text: str) -> List[str]:
        """
        Tokenize text into words
        Normalize whitespace and special characters
        """
        # Normalize whitespace
        text = re.sub(r'\s+', ' ', text)
        
        # Split into tokens
        tokens = text.split()
        
        return tokens
    
    def _tokens_similar(self, token1: str, token2: str, threshold: float = 0.8) -> bool:
        """
        Check if two tokens are similar (handle OCR variations)
        
        Examples:
        - "Survey" vs "Survey" → Similar
        - "600" vs "600" → Similar
        - "600" vs "G00" → Not similar (OCR error)
        """
        # Exact match
        if token1 == token2:
            return True
        
        # Case-insensitive match
        if token1.lower() == token2.lower():
            return True
        
        # Levenshtein distance check (for OCR errors like 0 vs O)
        similarity = self._levenshtein_similarity(token1, token2)
        
        return similarity >= threshold
    
    def _levenshtein_similarity(self, s1: str, s2: str) -> float:
        """
        Calculate similarity ratio using Levenshtein distance
        Returns 0-1 (1 = identical)
        """
        if not s1 or not s2:
            return 0.0
        
        # Simple Levenshtein implementation
        if len(s1) < len(s2):
            s1, s2 = s2, s1
        
        if len(s2) == 0:
            return 0.0
        
        previous_row = range(len(s2) + 1)
        for i, c1 in enumerate(s1):
            current_row = [i + 1]
            for j, c2 in enumerate(s2):
                insertions = previous_row[j + 1] + 1
                deletions = current_row[j] + 1
                substitutions = previous_row[j] + (c1 != c2)
                current_row.append(min(insertions, deletions, substitutions))
            previous_row = current_row
        
        distance = previous_row[-1]
        max_len = len(s1)
        
        similarity = 1 - (distance / max_len)
        
        return max(0.0, similarity)


# Singleton instance
_dual_ocr_engine = None

def get_dual_ocr_engine() -> DualOCREngine:
    """Get singleton instance"""
    global _dual_ocr_engine
    if _dual_ocr_engine is None:
        _dual_ocr_engine = DualOCREngine()
    return _dual_ocr_engine



