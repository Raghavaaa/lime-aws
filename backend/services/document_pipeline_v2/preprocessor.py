"""
Document Preprocessor - Clean dirty/degraded property documents
Handles: stains, fading, rotation, noise, low contrast
"""

import cv2
import numpy as np
from PIL import Image
import logging
from pathlib import Path
from typing import Union, Tuple, Optional
import io

logger = logging.getLogger(__name__)


class DocumentPreprocessor:
    """Preprocess dirty/degraded property documents for better OCR."""

    def __init__(self, config: Optional[dict] = None):
        self.config = config or {}
        self.denoise_strength = self.config.get("denoise_strength", 10)
        self.contrast_clip = self.config.get("contrast_clip", 2.0)
        self.deskew_enabled = self.config.get("deskew", True)

    def process(self, image_input: Union[str, Path, bytes, Image.Image]) -> Image.Image:
        """
        Process a document image through the cleaning pipeline.

        Args:
            image_input: File path, bytes, or PIL Image

        Returns:
            Cleaned PIL Image ready for OCR
        """
        # Load image
        img = self._load_image(image_input)

        # Apply preprocessing pipeline
        img = self._deskew(img) if self.deskew_enabled else img
        img = self._denoise(img)
        img = self._enhance_contrast(img)
        img = self._remove_shadows(img)
        img = self._binarize(img)

        return Image.fromarray(img)

    def process_for_ocr(self, image_input: Union[str, Path, bytes, Image.Image]) -> Tuple[Image.Image, dict]:
        """
        Process image and return quality metrics.

        Returns:
            Tuple of (processed_image, quality_metrics)
        """
        original = self._load_image(image_input)
        processed = self.process(image_input)

        metrics = self._calculate_quality_metrics(original, np.array(processed))

        return processed, metrics

    def _load_image(self, image_input: Union[str, Path, bytes, Image.Image]) -> np.ndarray:
        """Load image from various input formats."""
        if isinstance(image_input, (str, Path)):
            img = cv2.imread(str(image_input))
        elif isinstance(image_input, bytes):
            nparr = np.frombuffer(image_input, np.uint8)
            img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        elif isinstance(image_input, Image.Image):
            img = cv2.cvtColor(np.array(image_input), cv2.COLOR_RGB2BGR)
        else:
            raise ValueError(f"Unsupported input type: {type(image_input)}")

        if img is None:
            raise ValueError("Failed to load image")

        return img

    def _deskew(self, img: np.ndarray) -> np.ndarray:
        """Correct rotation/skew in scanned documents."""
        try:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

            # Detect edges
            edges = cv2.Canny(gray, 50, 150, apertureSize=3)

            # Detect lines using Hough transform
            lines = cv2.HoughLines(edges, 1, np.pi / 180, 200)

            if lines is not None:
                # Calculate average angle
                angles = []
                for rho, theta in lines[:, 0]:
                    angle = (theta * 180 / np.pi) - 90
                    if -45 < angle < 45:
                        angles.append(angle)

                if angles:
                    median_angle = np.median(angles)

                    # Only deskew if angle is significant
                    if abs(median_angle) > 0.5:
                        (h, w) = img.shape[:2]
                        center = (w // 2, h // 2)
                        M = cv2.getRotationMatrix2D(center, median_angle, 1.0)
                        img = cv2.warpAffine(
                            img, M, (w, h),
                            flags=cv2.INTER_CUBIC,
                            borderMode=cv2.BORDER_REPLICATE
                        )
                        logger.debug(f"Deskewed by {median_angle:.2f} degrees")

            return img

        except Exception as e:
            logger.warning(f"Deskew failed: {e}")
            return img

    def _denoise(self, img: np.ndarray) -> np.ndarray:
        """Remove noise, stains, and spots."""
        try:
            # Non-local means denoising (best for document scans)
            denoised = cv2.fastNlMeansDenoisingColored(
                img, None,
                h=self.denoise_strength,
                hColor=self.denoise_strength,
                templateWindowSize=7,
                searchWindowSize=21
            )
            return denoised
        except Exception as e:
            logger.warning(f"Denoise failed: {e}")
            return img

    def _enhance_contrast(self, img: np.ndarray) -> np.ndarray:
        """Enhance contrast for faded documents using CLAHE."""
        try:
            # Convert to LAB color space
            lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
            l, a, b = cv2.split(lab)

            # Apply CLAHE to L channel
            clahe = cv2.createCLAHE(
                clipLimit=self.contrast_clip,
                tileGridSize=(8, 8)
            )
            l = clahe.apply(l)

            # Merge and convert back
            enhanced = cv2.merge([l, a, b])
            enhanced = cv2.cvtColor(enhanced, cv2.COLOR_LAB2BGR)

            return enhanced
        except Exception as e:
            logger.warning(f"Contrast enhancement failed: {e}")
            return img

    def _remove_shadows(self, img: np.ndarray) -> np.ndarray:
        """Remove shadows from document scans."""
        try:
            rgb_planes = cv2.split(img)
            result_planes = []

            for plane in rgb_planes:
                # Dilate to get background
                dilated = cv2.dilate(plane, np.ones((7, 7), np.uint8))
                bg = cv2.medianBlur(dilated, 21)

                # Subtract background
                diff = 255 - cv2.absdiff(plane, bg)
                result_planes.append(diff)

            return cv2.merge(result_planes)
        except Exception as e:
            logger.warning(f"Shadow removal failed: {e}")
            return img

    def _binarize(self, img: np.ndarray) -> np.ndarray:
        """Convert to black and white using adaptive thresholding."""
        try:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

            # Adaptive thresholding for uneven lighting
            binary = cv2.adaptiveThreshold(
                gray, 255,
                cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY,
                blockSize=11,
                C=2
            )

            # Slight morphological cleaning
            kernel = np.ones((1, 1), np.uint8)
            binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)

            return binary
        except Exception as e:
            logger.warning(f"Binarization failed: {e}")
            return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    def _calculate_quality_metrics(self, original: np.ndarray, processed: np.ndarray) -> dict:
        """Calculate image quality metrics."""
        try:
            # Convert to grayscale for comparison
            if len(original.shape) == 3:
                orig_gray = cv2.cvtColor(original, cv2.COLOR_BGR2GRAY)
            else:
                orig_gray = original

            if len(processed.shape) == 3:
                proc_gray = cv2.cvtColor(processed, cv2.COLOR_BGR2GRAY)
            else:
                proc_gray = processed

            # Calculate metrics
            orig_contrast = orig_gray.std()
            proc_contrast = proc_gray.std()

            # Sharpness using Laplacian variance
            orig_sharpness = cv2.Laplacian(orig_gray, cv2.CV_64F).var()
            proc_sharpness = cv2.Laplacian(proc_gray, cv2.CV_64F).var()

            return {
                "original_contrast": float(orig_contrast),
                "processed_contrast": float(proc_contrast),
                "contrast_improvement": float(proc_contrast / max(orig_contrast, 1)),
                "original_sharpness": float(orig_sharpness),
                "processed_sharpness": float(proc_sharpness),
                "sharpness_improvement": float(proc_sharpness / max(orig_sharpness, 1)),
                "is_improved": proc_contrast > orig_contrast * 0.9,
            }
        except Exception as e:
            logger.warning(f"Quality metrics calculation failed: {e}")
            return {"error": str(e)}


# Convenience function
def preprocess_document(image_input: Union[str, Path, bytes, Image.Image]) -> Image.Image:
    """Quick preprocessing with default settings."""
    preprocessor = DocumentPreprocessor()
    return preprocessor.process(image_input)
