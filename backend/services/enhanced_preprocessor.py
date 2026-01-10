"""
Enhanced Preprocessor Service for Property Opinion V2
-----------------------------------------------------
A comprehensive image preprocessing pipeline for Indian legal documents.

Pipeline stages:
1. Deskewing - Corrects tilted mobile photos using Hough line detection
2. Shadow Removal - Handles bound document shadows
3. Denoising - Removes stains, spots from old documents
4. Contrast Enhancement - CLAHE for faded text
5. Text Thickening - Dilation/Erosion for dot-matrix prints
6. Binarization - Sharp black/white output (adaptive thresholding)
7. Quality Assessment - Determines if Tier 3+ OCR needed

Author: LegalIndia.ai
Version: 1.0.0
"""

import cv2
import numpy as np
from typing import Dict, Any, Tuple, List, Optional
from dataclasses import dataclass
from enum import Enum
import logging
from io import BytesIO
from PIL import Image
import math

logger = logging.getLogger(__name__)


class OCRTier(Enum):
    """OCR tier routing based on document quality"""
    TIER_1_PDFPLUMBER = 1  # Native PDFs - instant
    TIER_2_SURYA = 2       # Clean Indic - free
    TIER_3_PADDLE = 3      # Degraded docs - free
    TIER_4_TESSERACT = 4   # Fallback - always works


@dataclass
class QualityMetrics:
    """Multi-dimensional quality assessment"""
    contrast: float        # Text vs background separation (0-1)
    sharpness: float       # Edge definition (0-1)
    noise_level: float     # High-frequency artifacts (0-1, lower is better)
    brightness: float      # Overall brightness (0-1)
    overall: float         # Weighted combination (0-1)

    def to_dict(self) -> Dict[str, float]:
        return {
            "contrast": round(self.contrast, 3),
            "sharpness": round(self.sharpness, 3),
            "noise_level": round(self.noise_level, 3),
            "brightness": round(self.brightness, 3),
            "overall": round(self.overall, 3)
        }


@dataclass
class PreprocessingResult:
    """Result from preprocessing pipeline"""
    image: np.ndarray
    quality_before: QualityMetrics
    quality_after: QualityMetrics
    steps_applied: List[str]
    recommended_tier: OCRTier
    improvement_score: float
    metadata: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "quality_before": self.quality_before.to_dict(),
            "quality_after": self.quality_after.to_dict(),
            "steps_applied": self.steps_applied,
            "recommended_tier": self.recommended_tier.name,
            "improvement_score": round(self.improvement_score, 3),
            "metadata": self.metadata
        }


class EnhancedPreprocessor:
    """
    Enhanced document image preprocessor for Indian legal documents.

    Handles:
    - Mobile phone photos (rotation, perspective)
    - Old documents (fading, yellowing, stains)
    - Dot-matrix prints (faint text)
    - Bound documents (shadows from binding)
    - Poor lighting conditions
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or self._default_config()

    def _default_config(self) -> Dict[str, Any]:
        return {
            # Deskewing
            "deskew_threshold": 0.5,  # Minimum angle to trigger deskew
            "max_skew_angle": 45,     # Maximum expected skew

            # Shadow removal
            "shadow_kernel_size": 31,
            "shadow_threshold": 0.7,

            # Denoising
            "denoise_strength": 10,
            "denoise_template_size": 7,
            "denoise_search_size": 21,

            # Contrast (CLAHE)
            "clahe_clip_limit": 2.0,
            "clahe_tile_size": (8, 8),

            # Text thickening
            "dilate_kernel_size": 2,
            "erode_kernel_size": 1,

            # Binarization
            "adaptive_block_size": 11,
            "adaptive_c": 2,

            # Quality thresholds
            "quality_threshold_tier2": 0.6,
            "quality_threshold_tier3": 0.4,
            "quality_threshold_tier4": 0.2,

            # Improvement thresholds
            "min_improvement_for_tier2": 0.15
        }

    def process(self, image: np.ndarray, apply_all: bool = True) -> PreprocessingResult:
        """
        Process an image through the enhancement pipeline.

        Args:
            image: Input image (BGR or grayscale)
            apply_all: If True, applies all preprocessing steps.
                      If False, applies only necessary steps based on quality.

        Returns:
            PreprocessingResult with enhanced image and metrics
        """
        steps_applied = []
        metadata = {}

        # Convert to grayscale if needed
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image.copy()

        # Assess initial quality
        quality_before = self._assess_quality(gray)
        logger.info(f"Initial quality score: {quality_before.overall}")

        processed = gray.copy()

        # Stage 1: Deskewing
        if apply_all or self._needs_deskewing(processed):
            processed, angle = self._deskew(processed)
            if abs(angle) > self.config["deskew_threshold"]:
                steps_applied.append("deskew")
                metadata["skew_angle"] = angle
                logger.info(f"Deskewed by {angle:.2f} degrees")

        # Stage 2: Shadow Removal
        if apply_all or self._has_shadows(processed):
            processed_shadow = self._remove_shadows(processed)
            if self._assess_quality(processed_shadow).overall > self._assess_quality(processed).overall:
                processed = processed_shadow
                steps_applied.append("shadow_removal")
                logger.info("Shadow removal applied")

        # Stage 3: Denoising
        if apply_all or self._is_noisy(processed):
            processed = self._denoise(processed)
            steps_applied.append("denoise")
            logger.info("Denoising applied")

        # Stage 4: Contrast Enhancement (CLAHE)
        if apply_all or self._needs_contrast_enhancement(processed):
            processed = self._enhance_contrast(processed)
            steps_applied.append("contrast_enhancement")
            logger.info("Contrast enhancement applied")

        # Stage 5: Text Thickening (for dot-matrix prints)
        if self._is_faint_text(processed):
            processed = self._thicken_text(processed)
            steps_applied.append("text_thickening")
            logger.info("Text thickening applied")

        # Stage 6: Binarization
        if apply_all:
            processed = self._binarize(processed)
            steps_applied.append("binarization")
            logger.info("Binarization applied")

        # Assess final quality
        quality_after = self._assess_quality(processed)
        improvement_score = quality_after.overall - quality_before.overall

        # Determine recommended OCR tier
        recommended_tier = self._determine_ocr_tier(
            quality_after,
            improvement_score,
            len(steps_applied)
        )

        logger.info(f"Final quality score: {quality_after.overall}")
        logger.info(f"Improvement: {improvement_score:.3f}")
        logger.info(f"Recommended OCR tier: {recommended_tier.name}")

        return PreprocessingResult(
            image=processed,
            quality_before=quality_before,
            quality_after=quality_after,
            steps_applied=steps_applied,
            recommended_tier=recommended_tier,
            improvement_score=improvement_score,
            metadata=metadata
        )

    def _assess_quality(self, image: np.ndarray) -> QualityMetrics:
        """
        Assess document image quality using multiple metrics.

        Returns:
            QualityMetrics with scores for each dimension
        """
        # Contrast: Standard deviation of pixel intensities
        contrast = np.std(image) / 128.0  # Normalize to 0-1 range
        contrast = min(contrast, 1.0)

        # Sharpness: Laplacian variance (edge definition)
        laplacian = cv2.Laplacian(image, cv2.CV_64F)
        sharpness = np.var(laplacian) / 10000.0  # Normalize
        sharpness = min(sharpness, 1.0)

        # Noise level: High-frequency content via Canny edges
        edges = cv2.Canny(image, 100, 200)
        noise_level = np.sum(edges > 0) / (image.shape[0] * image.shape[1])
        # Invert so lower noise = higher score
        noise_score = 1.0 - min(noise_level * 10, 1.0)

        # Brightness: Mean pixel value
        brightness = np.mean(image) / 255.0
        # Penalize both too dark and too bright
        brightness_score = 1.0 - abs(brightness - 0.5) * 2
        brightness_score = max(0, brightness_score)

        # Overall: Weighted combination
        overall = (
            contrast * 0.30 +
            sharpness * 0.35 +
            noise_score * 0.20 +
            brightness_score * 0.15
        )

        return QualityMetrics(
            contrast=contrast,
            sharpness=sharpness,
            noise_level=1.0 - noise_score,  # Store as noise, not score
            brightness=brightness,
            overall=overall
        )

    def _needs_deskewing(self, image: np.ndarray) -> bool:
        """Check if image needs rotation correction"""
        _, angle = self._deskew(image.copy(), detect_only=True)
        return abs(angle) > self.config["deskew_threshold"]

    def _deskew(self, image: np.ndarray, detect_only: bool = False) -> Tuple[np.ndarray, float]:
        """
        Deskew image using Hough line detection.

        Args:
            image: Input grayscale image
            detect_only: If True, only detect angle without rotating

        Returns:
            Tuple of (corrected image, detected angle)
        """
        # Edge detection
        edges = cv2.Canny(image, 50, 150, apertureSize=3)

        # Hough line detection
        lines = cv2.HoughLines(edges, 1, np.pi / 180, threshold=100)

        if lines is None:
            return image, 0.0

        # Calculate dominant angle
        angles = []
        for line in lines[:20]:  # Use top 20 lines
            rho, theta = line[0]
            angle = (theta * 180 / np.pi) - 90
            if abs(angle) < self.config["max_skew_angle"]:
                angles.append(angle)

        if not angles:
            return image, 0.0

        # Median angle for robustness
        median_angle = np.median(angles)

        if detect_only:
            return image, median_angle

        # Rotate image
        (h, w) = image.shape[:2]
        center = (w // 2, h // 2)
        M = cv2.getRotationMatrix2D(center, median_angle, 1.0)
        rotated = cv2.warpAffine(
            image, M, (w, h),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE
        )

        return rotated, median_angle

    def _has_shadows(self, image: np.ndarray) -> bool:
        """Detect if image has significant shadows"""
        # Check for uneven illumination
        kernel_size = self.config["shadow_kernel_size"]
        blur = cv2.GaussianBlur(image, (kernel_size, kernel_size), 0)

        # Compare local and global brightness variation
        global_mean = np.mean(image)
        local_variation = np.std(blur)

        return local_variation / global_mean > self.config["shadow_threshold"]

    def _remove_shadows(self, image: np.ndarray) -> np.ndarray:
        """
        Remove shadows from bound documents.
        Uses morphological operations and background subtraction.
        """
        # Dilate to create background estimate
        kernel = cv2.getStructuringElement(
            cv2.MORPH_ELLIPSE,
            (self.config["shadow_kernel_size"], self.config["shadow_kernel_size"])
        )
        background = cv2.dilate(image, kernel)
        background = cv2.GaussianBlur(background, (51, 51), 0)

        # Divide by background to normalize illumination
        normalized = cv2.divide(image, background, scale=255)

        return normalized

    def _is_noisy(self, image: np.ndarray) -> bool:
        """Detect if image has significant noise"""
        quality = self._assess_quality(image)
        return quality.noise_level > 0.3

    def _denoise(self, image: np.ndarray) -> np.ndarray:
        """
        Remove noise from old documents.
        Uses Non-local Means Denoising.
        """
        return cv2.fastNlMeansDenoising(
            image,
            None,
            h=self.config["denoise_strength"],
            templateWindowSize=self.config["denoise_template_size"],
            searchWindowSize=self.config["denoise_search_size"]
        )

    def _needs_contrast_enhancement(self, image: np.ndarray) -> bool:
        """Check if image needs contrast enhancement"""
        quality = self._assess_quality(image)
        return quality.contrast < 0.5

    def _enhance_contrast(self, image: np.ndarray) -> np.ndarray:
        """
        Enhance contrast using CLAHE (Contrast Limited Adaptive Histogram Equalization).
        Especially effective for faded documents.
        """
        clahe = cv2.createCLAHE(
            clipLimit=self.config["clahe_clip_limit"],
            tileGridSize=self.config["clahe_tile_size"]
        )
        return clahe.apply(image)

    def _is_faint_text(self, image: np.ndarray) -> bool:
        """
        Detect faint text (common in dot-matrix prints).
        Checks text-to-background contrast.
        """
        # Apply Otsu's threshold to find text
        _, binary = cv2.threshold(image, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

        # Calculate text pixels
        text_pixels = image[binary == 0]
        bg_pixels = image[binary == 255]

        if len(text_pixels) == 0 or len(bg_pixels) == 0:
            return False

        # Check contrast between text and background
        text_mean = np.mean(text_pixels)
        bg_mean = np.mean(bg_pixels)

        contrast = abs(bg_mean - text_mean) / 255.0
        return contrast < 0.4  # Faint text has low contrast

    def _thicken_text(self, image: np.ndarray) -> np.ndarray:
        """
        Thicken faint text using morphological operations.
        Useful for dot-matrix printer output.
        """
        # First binarize
        _, binary = cv2.threshold(image, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

        # Dilate to thicken text (text is black, so we dilate the inverse)
        kernel = cv2.getStructuringElement(
            cv2.MORPH_RECT,
            (self.config["dilate_kernel_size"], self.config["dilate_kernel_size"])
        )
        dilated = cv2.dilate(255 - binary, kernel)

        # Slight erosion to clean up
        if self.config["erode_kernel_size"] > 0:
            erode_kernel = cv2.getStructuringElement(
                cv2.MORPH_RECT,
                (self.config["erode_kernel_size"], self.config["erode_kernel_size"])
            )
            dilated = cv2.erode(dilated, erode_kernel)

        return 255 - dilated

    def _binarize(self, image: np.ndarray) -> np.ndarray:
        """
        Convert to sharp black/white using adaptive thresholding.
        Better than global threshold for uneven lighting.
        """
        return cv2.adaptiveThreshold(
            image,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            self.config["adaptive_block_size"],
            self.config["adaptive_c"]
        )

    def _determine_ocr_tier(
        self,
        quality: QualityMetrics,
        improvement: float,
        steps_count: int
    ) -> OCRTier:
        """
        Determine recommended OCR tier based on quality and processing.

        Decision logic:
        - High quality (>0.6) + good improvement → Tier 2 (Surya)
        - Medium quality (0.4-0.6) → Tier 3 (PaddleOCR)
        - Low quality (<0.4) or many steps → Tier 4 (Tesseract)
        - If minimal processing needed → Tier 1 (pdfplumber) can be tried first
        """
        overall = quality.overall

        # Many preprocessing steps indicates difficult document
        if steps_count > 5:
            return OCRTier.TIER_4_TESSERACT

        # High quality after preprocessing
        if overall >= self.config["quality_threshold_tier2"]:
            if improvement >= self.config["min_improvement_for_tier2"]:
                return OCRTier.TIER_2_SURYA
            # Minimal improvement means document was already good
            if steps_count <= 2:
                return OCRTier.TIER_1_PDFPLUMBER
            return OCRTier.TIER_2_SURYA

        # Medium quality
        if overall >= self.config["quality_threshold_tier3"]:
            return OCRTier.TIER_3_PADDLE

        # Low quality
        if overall >= self.config["quality_threshold_tier4"]:
            return OCRTier.TIER_3_PADDLE

        # Very low quality - use fallback
        return OCRTier.TIER_4_TESSERACT

    def process_from_bytes(self, image_bytes: bytes) -> PreprocessingResult:
        """Process image from bytes (file upload)"""
        nparr = np.frombuffer(image_bytes, np.uint8)
        image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        return self.process(image)

    def process_from_pil(self, pil_image: Image.Image) -> PreprocessingResult:
        """Process PIL Image"""
        # Convert PIL to numpy array
        image = np.array(pil_image)
        # Convert RGB to BGR (OpenCV format)
        if len(image.shape) == 3 and image.shape[2] == 3:
            image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
        return self.process(image)

    def get_processed_bytes(self, result: PreprocessingResult, format: str = "png") -> bytes:
        """Convert processed image to bytes for further processing"""
        success, encoded = cv2.imencode(f".{format}", result.image)
        if not success:
            raise ValueError(f"Failed to encode image to {format}")
        return encoded.tobytes()


class GibberishDetector:
    """
    Detect gibberish/nonsense OCR output that indicates poor quality.
    Used to escalate to higher OCR tiers.
    """

    # Critical legal keywords that should be present in Indian property documents
    CRITICAL_KEYWORDS = {
        "english": [
            "schedule", "property", "deed", "sale", "consideration",
            "grant", "vendor", "purchaser", "boundary", "survey",
            "khata", "mutation", "encumbrance", "certificate", "registration"
        ],
        "kannada": [
            "ಅನುಸೂಚಿ", "ಆಸ್ತಿ", "ಪತ್ರ", "ಮಾರಾಟ", "ಪರಿಗಣನೆ"
        ],
        "hindi": [
            "अनुसूची", "संपत्ति", "विलेख", "बिक्री", "प्रतिफल"
        ]
    }

    def __init__(self, min_keyword_confidence: float = 0.3):
        self.min_keyword_confidence = min_keyword_confidence

    def detect_gibberish(self, text: str) -> Dict[str, Any]:
        """
        Analyze OCR text for gibberish patterns.

        Returns:
            Dict with gibberish_score (0-1, higher = more gibberish),
            keyword_matches, and recommendation
        """
        if not text or len(text) < 50:
            return {
                "gibberish_score": 1.0,
                "keyword_matches": 0,
                "recommendation": "escalate",
                "reason": "text_too_short"
            }

        text_lower = text.lower()

        # Check for critical keywords
        keyword_matches = 0
        total_keywords = 0

        for lang, keywords in self.CRITICAL_KEYWORDS.items():
            for keyword in keywords:
                total_keywords += 1
                if keyword.lower() in text_lower:
                    keyword_matches += 1

        keyword_confidence = keyword_matches / total_keywords if total_keywords > 0 else 0

        # Check for gibberish patterns
        gibberish_indicators = self._check_gibberish_patterns(text)

        # Calculate overall gibberish score
        gibberish_score = self._calculate_gibberish_score(
            keyword_confidence,
            gibberish_indicators
        )

        # Determine recommendation
        if gibberish_score > 0.7:
            recommendation = "escalate"
            reason = "high_gibberish_score"
        elif keyword_confidence < self.min_keyword_confidence:
            recommendation = "escalate"
            reason = "low_keyword_confidence"
        else:
            recommendation = "proceed"
            reason = "acceptable_quality"

        return {
            "gibberish_score": round(gibberish_score, 3),
            "keyword_matches": keyword_matches,
            "keyword_confidence": round(keyword_confidence, 3),
            "recommendation": recommendation,
            "reason": reason,
            "indicators": gibberish_indicators
        }

    def _check_gibberish_patterns(self, text: str) -> Dict[str, float]:
        """Check for common gibberish patterns"""
        indicators = {}

        # 1. Too many consecutive consonants
        import re
        consonant_runs = re.findall(r'[bcdfghjklmnpqrstvwxyz]{5,}', text.lower())
        indicators["consonant_runs"] = len(consonant_runs) / (len(text) / 100)

        # 2. Too many special characters
        special_chars = len(re.findall(r'[^a-zA-Z0-9\s\u0900-\u097F\u0C80-\u0CFF\u0B80-\u0BFF]', text))
        indicators["special_char_ratio"] = special_chars / len(text) if text else 0

        # 3. Very short words average (OCR errors often fragment words)
        words = text.split()
        if words:
            avg_word_length = sum(len(w) for w in words) / len(words)
            indicators["short_words"] = 1.0 if avg_word_length < 3 else 0.0
        else:
            indicators["short_words"] = 1.0

        # 4. Repeating characters
        repeats = len(re.findall(r'(.)\1{3,}', text))
        indicators["repeating_chars"] = repeats / (len(text) / 100) if text else 0

        return indicators

    def _calculate_gibberish_score(
        self,
        keyword_confidence: float,
        indicators: Dict[str, float]
    ) -> float:
        """Calculate overall gibberish score"""
        # Weight the indicators
        score = 0.0
        score += (1 - keyword_confidence) * 0.4  # Missing keywords
        score += min(indicators.get("consonant_runs", 0), 1.0) * 0.2
        score += min(indicators.get("special_char_ratio", 0) * 5, 1.0) * 0.2
        score += indicators.get("short_words", 0) * 0.1
        score += min(indicators.get("repeating_chars", 0), 1.0) * 0.1

        return min(score, 1.0)


# Singleton instance for easy import
_preprocessor = None
_gibberish_detector = None


def get_preprocessor() -> EnhancedPreprocessor:
    """Get or create singleton preprocessor instance"""
    global _preprocessor
    if _preprocessor is None:
        _preprocessor = EnhancedPreprocessor()
    return _preprocessor


def get_gibberish_detector() -> GibberishDetector:
    """Get or create singleton gibberish detector instance"""
    global _gibberish_detector
    if _gibberish_detector is None:
        _gibberish_detector = GibberishDetector()
    return _gibberish_detector


# Convenience functions
def preprocess_image(image: np.ndarray) -> PreprocessingResult:
    """Quick preprocessing using default settings"""
    return get_preprocessor().process(image)


def check_ocr_quality(text: str) -> Dict[str, Any]:
    """Quick OCR quality check using gibberish detection"""
    return get_gibberish_detector().detect_gibberish(text)
