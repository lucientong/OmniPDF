"""Watermark detection and removal module.

Handles two types of watermarks:
1. Text watermarks: Detected via PDF object structure analysis
   (transparency, rotation, repetition patterns)
2. Image watermarks: Reduced via image preprocessing before OCR
   (binarization, thresholding, morphological operations)
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass

import cv2
import fitz  # PyMuPDF
import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)


@dataclass
class WatermarkInfo:
    """Information about detected watermarks on a page."""

    has_text_watermark: bool = False
    has_image_watermark: bool = False
    watermark_texts: list[str] | None = None
    confidence: float = 0.0  # 0.0 to 1.0

    @property
    def has_watermark(self) -> bool:
        return self.has_text_watermark or self.has_image_watermark


# ──────────────────────────────────────────────────────────────
# Text Watermark Detection & Filtering
# ──────────────────────────────────────────────────────────────

# Heuristic thresholds for text watermark detection
WATERMARK_OPACITY_THRESHOLD = 0.5  # Text with opacity below this is suspect
WATERMARK_ROTATION_ANGLES = {45, -45, 30, -30, 60, -60}  # Common watermark angles
WATERMARK_FONT_SIZE_RATIO = 2.5  # Font size > 2.5x median is suspect
WATERMARK_REPETITION_THRESHOLD = 3  # Same text appearing > 3 times across pages


def detect_text_watermark(
    page: fitz.Page,
    median_font_size: float = 12.0,
    known_watermarks: set[str] | None = None,
) -> WatermarkInfo:
    """Detect text-based watermarks on a PDF page.

    Identifies watermark candidates based on:
    - Low opacity / transparency
    - Diagonal rotation (45°, -45°, etc.)
    - Abnormally large font size
    - Known watermark text patterns

    Args:
        page: PyMuPDF page object.
        median_font_size: Median font size for the document.
        known_watermarks: Set of known watermark texts from cross-page analysis.

    Returns:
        WatermarkInfo describing detected watermarks.
    """
    watermark_texts: list[str] = []

    page_dict = page.get_text("dict", flags=fitz.TEXTFLAGS_DICT)

    for block in page_dict.get("blocks", []):
        if block.get("type") != 0:
            continue

        for line in block.get("lines", []):
            # Check line rotation (wmode + dir vector)
            line_dir = line.get("dir", (1, 0))  # (cos, sin) of text direction
            angle = _direction_to_angle(line_dir)

            for span in line.get("spans", []):
                text = span.get("text", "").strip()
                if not text:
                    continue

                font_size = span.get("size", 12.0)
                color = span.get("color", 0)
                flags = span.get("flags", 0)

                is_watermark = False
                reasons: list[str] = []

                # Check 1: Rotation angle matches common watermark angles
                rounded_angle = round(abs(angle))
                if rounded_angle in WATERMARK_ROTATION_ANGLES or (
                    20 <= rounded_angle <= 70
                ):
                    is_watermark = True
                    reasons.append(f"rotated {angle:.0f}°")

                # Check 2: Abnormally large font size
                if (
                    median_font_size > 0
                    and font_size > median_font_size * WATERMARK_FONT_SIZE_RATIO
                ):
                    is_watermark = True
                    reasons.append(f"large font ({font_size:.1f})")

                # Check 3: Known watermark text
                if known_watermarks and text in known_watermarks:
                    is_watermark = True
                    reasons.append("known watermark")

                # Check 4: Light gray color (common watermark color)
                if _is_light_color(color):
                    # Light color alone isn't enough, but combined with other signals
                    if reasons:
                        reasons.append("light color")
                    elif font_size > median_font_size * 1.5:
                        is_watermark = True
                        reasons.append("light color + larger font")

                if is_watermark:
                    watermark_texts.append(text)
                    logger.debug(
                        "Watermark candidate: '%s' (reasons: %s)",
                        text,
                        ", ".join(reasons),
                    )

    has_watermark = len(watermark_texts) > 0
    confidence = min(len(watermark_texts) / 3, 1.0) if has_watermark else 0.0

    return WatermarkInfo(
        has_text_watermark=has_watermark,
        watermark_texts=watermark_texts if watermark_texts else None,
        confidence=confidence,
    )


def find_repeated_texts(doc: fitz.Document, min_pages: int = 3) -> set[str]:
    """Find texts that repeat across multiple pages (potential watermarks).

    Watermarks typically appear on every page or most pages. This function
    identifies such repeated texts for cross-page watermark detection.

    Args:
        doc: PyMuPDF document.
        min_pages: Minimum number of pages a text must appear on.

    Returns:
        Set of texts that appear on >= min_pages pages.
    """
    text_page_count: dict[str, int] = {}
    total_pages = len(doc)

    if total_pages < min_pages:
        return set()

    # Sample pages (first, middle, last, and a few random)
    sample_indices = _get_sample_indices(total_pages, max_samples=10)

    for page_idx in sample_indices:
        page = doc[page_idx]
        page_dict = page.get_text("dict", flags=fitz.TEXTFLAGS_DICT)
        page_texts: set[str] = set()

        for block in page_dict.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                line_dir = line.get("dir", (1, 0))
                angle = _direction_to_angle(line_dir)

                # Only consider rotated or large text as candidates
                if abs(angle) > 10:
                    for span in line.get("spans", []):
                        text = span.get("text", "").strip()
                        if text and len(text) >= 2:
                            page_texts.add(text)

        for text in page_texts:
            text_page_count[text] = text_page_count.get(text, 0) + 1

    # Texts appearing on enough pages are likely watermarks
    threshold = max(min_pages, len(sample_indices) // 2)
    return {text for text, count in text_page_count.items() if count >= threshold}


def filter_watermark_text(
    text_content: str,
    watermark_texts: set[str],
) -> str:
    """Remove known watermark texts from extracted content.

    Args:
        text_content: The extracted text content.
        watermark_texts: Set of known watermark texts to remove.

    Returns:
        Cleaned text with watermarks removed.
    """
    if not watermark_texts:
        return text_content

    result = text_content
    for wm_text in watermark_texts:
        result = result.replace(wm_text, "")

    # Clean up extra whitespace from removal
    lines = [line.strip() for line in result.split("\n")]
    lines = [line for line in lines if line]
    return "\n".join(lines)


# ──────────────────────────────────────────────────────────────
# Image Watermark Reduction
# ──────────────────────────────────────────────────────────────


def reduce_image_watermark(image: Image.Image) -> Image.Image:
    """Reduce image-based watermarks through preprocessing.

    Applies adaptive thresholding and morphological operations
    to suppress light watermark patterns while preserving text.

    Args:
        image: PIL Image (typically a rendered PDF page).

    Returns:
        Preprocessed PIL Image with reduced watermark visibility.
    """
    # Convert to numpy array
    img_array = np.array(image)

    # Convert to grayscale if needed
    if len(img_array.shape) == 3:
        gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
    else:
        gray = img_array

    # Step 1: Adaptive thresholding to separate text from background/watermark
    # This works because watermarks are typically lighter than the main text
    binary = cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        blockSize=15,
        C=10,
    )

    # Step 2: Morphological opening to remove small noise and watermark remnants
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
    cleaned = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)

    # Step 3: Optional - slight dilation to thicken remaining text
    kernel_dilate = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 1))
    final = cv2.dilate(cleaned, kernel_dilate, iterations=1)

    return Image.fromarray(final)


# ──────────────────────────────────────────────────────────────
# Helper Functions
# ──────────────────────────────────────────────────────────────


def _direction_to_angle(direction: tuple[float, float]) -> float:
    """Convert PyMuPDF line direction vector to angle in degrees."""
    cos_val, sin_val = direction
    angle_rad = math.atan2(sin_val, cos_val)
    return math.degrees(angle_rad)


def _is_light_color(color: int) -> bool:
    """Check if a color value represents a light/faded color.

    PyMuPDF stores color as an integer. Light gray watermarks
    typically have high RGB values (close to white).
    """
    # Extract RGB components
    r = (color >> 16) & 0xFF
    g = (color >> 8) & 0xFF
    b = color & 0xFF

    # Check if all components are high (light color)
    return r > 180 and g > 180 and b > 180


def _get_sample_indices(total: int, max_samples: int = 10) -> list[int]:
    """Get a representative sample of page indices."""
    if total <= max_samples:
        return list(range(total))

    # Always include first and last
    indices = {0, total - 1}

    # Add evenly spaced middle pages
    step = total / (max_samples - 2)
    for i in range(1, max_samples - 1):
        indices.add(min(int(i * step), total - 1))

    return sorted(indices)
