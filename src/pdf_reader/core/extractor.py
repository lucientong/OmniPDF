"""PDF text extractor using PyMuPDF.

Extracts text content from text-based PDF pages while preserving
structural information (font size, bold, position) for Markdown conversion.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import fitz  # PyMuPDF

logger = logging.getLogger(__name__)


@dataclass
class TextSpan:
    """A span of text with consistent formatting."""

    text: str
    font_size: float
    font_name: str
    is_bold: bool
    is_italic: bool
    bbox: tuple[float, float, float, float]  # x0, y0, x1, y1
    color: int = 0  # Text color as integer
    origin: tuple[float, float] = (0.0, 0.0)  # Text origin point


@dataclass
class TextLine:
    """A line of text composed of spans."""

    spans: list[TextSpan] = field(default_factory=list)
    bbox: tuple[float, float, float, float] = (0, 0, 0, 0)

    @property
    def text(self) -> str:
        return "".join(s.text for s in self.spans)

    @property
    def max_font_size(self) -> float:
        if not self.spans:
            return 0.0
        return max(s.font_size for s in self.spans)

    @property
    def is_bold(self) -> bool:
        """Line is bold if majority of non-space text is bold."""
        if not self.spans:
            return False
        bold_chars = sum(len(s.text) for s in self.spans if s.is_bold)
        total_chars = sum(len(s.text) for s in self.spans)
        return total_chars > 0 and bold_chars / total_chars > 0.5


@dataclass
class TextBlock:
    """A block of text (paragraph-level grouping)."""

    lines: list[TextLine] = field(default_factory=list)
    bbox: tuple[float, float, float, float] = (0, 0, 0, 0)

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)


@dataclass
class PageContent:
    """Extracted content from a single page."""

    page_number: int  # 0-based
    blocks: list[TextBlock] = field(default_factory=list)
    median_font_size: float = 12.0  # Median font size on the page

    @property
    def text(self) -> str:
        return "\n\n".join(block.text for block in self.blocks)


def extract_page_content(page: fitz.Page) -> PageContent:
    """Extract structured text content from a PDF page.

    Uses PyMuPDF's dict output to preserve font information,
    which is crucial for heading detection and Markdown formatting.

    Args:
        page: A PyMuPDF page object.

    Returns:
        PageContent with structured text blocks, lines, and spans.
    """
    page_dict = page.get_text("dict", flags=fitz.TEXTFLAGS_DICT)

    text_blocks: list[TextBlock] = []
    all_font_sizes: list[float] = []

    for block in page_dict.get("blocks", []):
        # Skip image blocks
        if block.get("type") != 0:
            continue

        lines: list[TextLine] = []
        for line_data in block.get("lines", []):
            spans: list[TextSpan] = []
            for span_data in line_data.get("spans", []):
                text = span_data.get("text", "")
                if not text:
                    continue

                font_size = span_data.get("size", 12.0)
                font_name = span_data.get("font", "")
                flags = span_data.get("flags", 0)
                # PyMuPDF font flags: bit 0 = superscript, bit 1 = italic,
                # bit 2 = serif, bit 3 = monospaced, bit 4 = bold
                is_bold = bool(flags & (1 << 4)) or "bold" in font_name.lower()
                is_italic = bool(flags & (1 << 1)) or "italic" in font_name.lower()

                span = TextSpan(
                    text=text,
                    font_size=font_size,
                    font_name=font_name,
                    is_bold=is_bold,
                    is_italic=is_italic,
                    bbox=tuple(span_data.get("bbox", (0, 0, 0, 0))),
                    color=span_data.get("color", 0),
                    origin=tuple(span_data.get("origin", (0, 0))),
                )
                spans.append(span)
                all_font_sizes.append(font_size)

            if spans:
                line = TextLine(
                    spans=spans,
                    bbox=tuple(line_data.get("bbox", (0, 0, 0, 0))),
                )
                lines.append(line)

        if lines:
            text_block = TextBlock(
                lines=lines,
                bbox=tuple(block.get("bbox", (0, 0, 0, 0))),
            )
            text_blocks.append(text_block)

    # Calculate median font size for heading detection
    median_font_size = _calculate_median(all_font_sizes) if all_font_sizes else 12.0

    return PageContent(
        page_number=page.number,
        blocks=text_blocks,
        median_font_size=median_font_size,
    )


def extract_plain_text(page: fitz.Page) -> str:
    """Extract plain text from a page without structural info.

    Simple fallback for quick text extraction.

    Args:
        page: A PyMuPDF page object.

    Returns:
        Plain text content of the page.
    """
    return page.get_text("text").strip()


def _calculate_median(values: list[float]) -> float:
    """Calculate median of a list of numbers."""
    if not values:
        return 0.0
    sorted_vals = sorted(values)
    n = len(sorted_vals)
    if n % 2 == 0:
        return (sorted_vals[n // 2 - 1] + sorted_vals[n // 2]) / 2
    return sorted_vals[n // 2]
