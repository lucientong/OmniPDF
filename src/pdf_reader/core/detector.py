"""PDF page type detector.

Analyzes each page to determine if it's text-based, scanned (image-based),
or mixed. This drives the extraction strategy selection.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum

import fitz  # PyMuPDF

logger = logging.getLogger(__name__)


class PageType(Enum):
    """Classification of a PDF page."""

    TEXT = "text"  # Has sufficient text layer
    SCANNED = "scanned"  # Image-based, needs OCR
    MIXED = "mixed"  # Has some text but also significant image content


@dataclass
class PageInfo:
    """Analysis result for a single PDF page."""

    page_number: int  # 0-based index
    page_type: PageType
    text_char_count: int
    image_count: int
    image_area_ratio: float  # Ratio of image area to page area
    width: float
    height: float


# Thresholds for page type classification
MIN_TEXT_CHARS_FOR_TEXT_PAGE = 50  # Minimum chars to consider a page as text-based
IMAGE_AREA_RATIO_THRESHOLD = 0.5  # If images cover > 50% of page area
MIN_TEXT_CHARS_FOR_MIXED = 10  # Some text but not enough


def detect_page_type(page: fitz.Page) -> PageInfo:
    """Analyze a single PDF page and determine its type.

    Args:
        page: A PyMuPDF page object.

    Returns:
        PageInfo with classification and metadata.
    """
    # Get page dimensions
    rect = page.rect
    page_width = rect.width
    page_height = rect.height
    page_area = page_width * page_height

    # Extract text and count characters (strip whitespace)
    text = page.get_text("text")
    text_char_count = len(text.strip())

    # Analyze images on the page
    image_list = page.get_images(full=True)
    image_count = len(image_list)

    # Calculate total image area ratio
    image_area_ratio = _calculate_image_area_ratio(page, page_area)

    # Classify page type
    page_type = _classify_page(text_char_count, image_count, image_area_ratio)

    return PageInfo(
        page_number=page.number,
        page_type=page_type,
        text_char_count=text_char_count,
        image_count=image_count,
        image_area_ratio=image_area_ratio,
        width=page_width,
        height=page_height,
    )


def detect_document(doc: fitz.Document) -> list[PageInfo]:
    """Analyze all pages in a PDF document.

    Args:
        doc: A PyMuPDF document object.

    Returns:
        List of PageInfo for each page.
    """
    pages_info = []
    for page_idx in range(len(doc)):
        page = doc[page_idx]
        info = detect_page_type(page)
        pages_info.append(info)
        logger.debug(
            "Page %d: type=%s, chars=%d, images=%d, image_ratio=%.2f",
            page_idx + 1,
            info.page_type.value,
            info.text_char_count,
            info.image_count,
            info.image_area_ratio,
        )
    return pages_info


def _calculate_image_area_ratio(page: fitz.Page, page_area: float) -> float:
    """Calculate the ratio of image area to page area.

    Uses the image bounding boxes on the page rather than raw image dimensions,
    as images may be scaled/cropped when placed on the page.
    """
    if page_area <= 0:
        return 0.0

    total_image_area = 0.0

    # Get image blocks from page - these contain position info
    blocks = page.get_text("dict", flags=fitz.TEXTFLAGS_DICT)["blocks"]
    for block in blocks:
        if block.get("type") == 1:  # Image block
            bbox = block["bbox"]  # (x0, y0, x1, y1)
            w = bbox[2] - bbox[0]
            h = bbox[3] - bbox[1]
            total_image_area += w * h

    return min(total_image_area / page_area, 1.0)


def _classify_page(
    text_char_count: int,
    image_count: int,
    image_area_ratio: float,
) -> PageType:
    """Classify a page based on its text and image characteristics."""
    has_sufficient_text = text_char_count >= MIN_TEXT_CHARS_FOR_TEXT_PAGE
    has_some_text = text_char_count >= MIN_TEXT_CHARS_FOR_MIXED
    has_dominant_images = image_area_ratio > IMAGE_AREA_RATIO_THRESHOLD

    if has_sufficient_text and not has_dominant_images:
        return PageType.TEXT
    elif has_some_text and has_dominant_images:
        return PageType.MIXED
    elif not has_sufficient_text and (image_count > 0 or has_dominant_images):
        return PageType.SCANNED
    elif has_sufficient_text:
        # Has enough text even with large images - treat as text
        return PageType.TEXT
    else:
        # No text, no images - likely a blank page, treat as scanned
        # (OCR will simply return empty)
        return PageType.SCANNED
