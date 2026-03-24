"""Markdown formatting utilities.

Converts extracted PDF content (text blocks, OCR results, tables)
into well-structured Markdown output suitable for AI consumption.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from pdf_reader.core.extractor import PageContent, TextBlock, TextLine

logger = logging.getLogger(__name__)


@dataclass
class MarkdownSection:
    """A section of Markdown content with metadata."""

    content: str
    section_type: str = "text"  # text, heading, table, list, code
    page_number: int = 0


@dataclass
class MarkdownDocument:
    """A complete Markdown document assembled from sections."""

    sections: list[MarkdownSection] = field(default_factory=list)
    title: str = ""

    def to_string(self) -> str:
        """Assemble all sections into a single Markdown string."""
        parts: list[str] = []

        if self.title:
            parts.append(f"# {self.title}\n")

        current_page = -1
        for section in self.sections:
            # Add page separator when page changes
            if section.page_number != current_page:
                if current_page >= 0:
                    parts.append("")  # Blank line before page separator
                current_page = section.page_number

            parts.append(section.content)

        return "\n\n".join(parts)


def format_page_content(
    page_content: PageContent,
    page_number: int = 0,
) -> list[MarkdownSection]:
    """Convert structured page content to Markdown sections.

    Analyzes font sizes and text properties to infer:
    - Heading levels (based on font size relative to median)
    - Bold/italic text
    - List items (based on text patterns)
    - Paragraphs

    Args:
        page_content: Extracted page content with structural info.
        page_number: Page number for section metadata.

    Returns:
        List of MarkdownSection objects.
    """
    sections: list[MarkdownSection] = []
    median_font_size = page_content.median_font_size

    for block in page_content.blocks:
        block_sections = _convert_block(block, median_font_size, page_number)
        sections.extend(block_sections)

    return sections


def format_ocr_text(
    text: str,
    page_number: int = 0,
) -> list[MarkdownSection]:
    """Convert OCR text to Markdown sections.

    OCR text lacks font information, so we use heuristics:
    - Short lines that look like titles
    - Bullet/numbered list patterns
    - Paragraph breaks

    Args:
        text: Raw OCR text.
        page_number: Page number for section metadata.

    Returns:
        List of MarkdownSection objects.
    """
    if not text.strip():
        return []

    sections: list[MarkdownSection] = []
    lines = text.split("\n")
    current_paragraph: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            # Empty line = paragraph break
            if current_paragraph:
                sections.append(MarkdownSection(
                    content=_join_paragraph(current_paragraph),
                    section_type="text",
                    page_number=page_number,
                ))
                current_paragraph = []
            continue

        # Check for list items
        if _is_list_item(stripped):
            # Flush current paragraph first
            if current_paragraph:
                sections.append(MarkdownSection(
                    content=_join_paragraph(current_paragraph),
                    section_type="text",
                    page_number=page_number,
                ))
                current_paragraph = []

            # Format as Markdown list
            formatted = _format_list_item(stripped)
            sections.append(MarkdownSection(
                content=formatted,
                section_type="list",
                page_number=page_number,
            ))
            continue

        # Check for potential headings (short, no ending punctuation)
        if _looks_like_heading(stripped):
            if current_paragraph:
                sections.append(MarkdownSection(
                    content=_join_paragraph(current_paragraph),
                    section_type="text",
                    page_number=page_number,
                ))
                current_paragraph = []

            sections.append(MarkdownSection(
                content=f"## {stripped}",
                section_type="heading",
                page_number=page_number,
            ))
            continue

        # Regular text - accumulate into paragraph
        current_paragraph.append(stripped)

    # Flush remaining paragraph
    if current_paragraph:
        sections.append(MarkdownSection(
            content=_join_paragraph(current_paragraph),
            section_type="text",
            page_number=page_number,
        ))

    return sections


def format_table_markdown(
    table_markdown: str,
    page_number: int = 0,
) -> MarkdownSection:
    """Wrap a table Markdown string in a section.

    Args:
        table_markdown: Pre-formatted Markdown table string.
        page_number: Page number for section metadata.

    Returns:
        MarkdownSection containing the table.
    """
    return MarkdownSection(
        content=table_markdown,
        section_type="table",
        page_number=page_number,
    )


# ──────────────────────────────────────────────────────────────
# Internal helpers
# ──────────────────────────────────────────────────────────────


def _convert_block(
    block: TextBlock,
    median_font_size: float,
    page_number: int,
) -> list[MarkdownSection]:
    """Convert a TextBlock to Markdown sections."""
    sections: list[MarkdownSection] = []

    for line in block.lines:
        text = line.text.strip()
        if not text:
            continue

        # Determine if this line is a heading
        heading_level = _detect_heading_level(line, median_font_size)

        if heading_level > 0:
            prefix = "#" * heading_level
            sections.append(MarkdownSection(
                content=f"{prefix} {text}",
                section_type="heading",
                page_number=page_number,
            ))
        elif _is_list_item(text):
            formatted = _format_list_item(text)
            sections.append(MarkdownSection(
                content=formatted,
                section_type="list",
                page_number=page_number,
            ))
        else:
            # Apply inline formatting
            formatted = _apply_inline_formatting(line)
            sections.append(MarkdownSection(
                content=formatted,
                section_type="text",
                page_number=page_number,
            ))

    return sections


def _detect_heading_level(line: TextLine, median_font_size: float) -> int:
    """Detect heading level based on font size relative to median.

    Returns:
        0 if not a heading, 1-4 for heading levels.
    """
    if not line.spans or median_font_size <= 0:
        return 0

    font_size = line.max_font_size
    ratio = font_size / median_font_size

    # Also consider if the line is bold
    is_bold = line.is_bold
    text = line.text.strip()

    # Short text with significantly larger font = heading
    if len(text) > 100:
        return 0  # Too long for a heading

    if ratio >= 2.0:
        return 1  # H1: 2x+ median size
    elif ratio >= 1.6:
        return 2  # H2: 1.6x+ median size
    elif ratio >= 1.3 and is_bold:
        return 3  # H3: 1.3x+ and bold
    elif ratio >= 1.1 and is_bold and len(text) < 50:
        return 4  # H4: slightly larger and bold, short
    return 0


def _apply_inline_formatting(line: TextLine) -> str:
    """Apply bold/italic Markdown formatting to a line."""
    parts: list[str] = []
    for span in line.spans:
        text = span.text
        if not text:
            continue
        if span.is_bold and span.is_italic:
            parts.append(f"***{text}***")
        elif span.is_bold:
            parts.append(f"**{text}**")
        elif span.is_italic:
            parts.append(f"*{text}*")
        else:
            parts.append(text)

    return "".join(parts)


def _is_list_item(text: str) -> bool:
    """Check if text looks like a list item."""
    # Bullet patterns: •, ·, -, *, ▪, ●, ○, ◦, ‣, ⁃
    # Note: · (U+00B7 middle dot) is included because PDF renderers
    # sometimes convert • (U+2022) to · during text extraction.
    if re.match(r"^[\•\·\-\*\▪\●\○\◦\‣\⁃]\s+", text):
        return True
    # Numbered list: 1. , 1) , (1) , ① etc.
    if re.match(r"^(\d+[\.\)、]|\(\d+\)|[①②③④⑤⑥⑦⑧⑨⑩])\s*", text):
        return True
    return False


def _format_list_item(text: str) -> str:
    """Format a detected list item as Markdown list."""
    # Remove original bullet/number and re-format
    cleaned = re.sub(
        r"^([\•\·\-\*\▪\●\○\◦\‣\⁃]\s+|(\d+[\.\)、]|\(\d+\)|[①②③④⑤⑥⑦⑧⑨⑩])\s*)",
        "",
        text,
    )
    return f"- {cleaned.strip()}"


def _looks_like_heading(text: str) -> bool:
    """Heuristic check if OCR text looks like a heading.

    Headings are typically:
    - Short (< 50 chars)
    - Don't end with period/comma
    - Not a list item
    """
    if len(text) > 50:
        return False
    if len(text) < 2:
        return False
    if text[-1] in ".，。,;；:：":
        return False
    if _is_list_item(text):
        return False
    # If the text is all caps or title case, more likely a heading
    if text.isupper() or text.istitle():
        return True
    return False


def _join_paragraph(lines: list[str]) -> str:
    """Join paragraph lines intelligently.

    For Chinese text, join without spaces.
    For English text, join with spaces.
    """
    if not lines:
        return ""
    if len(lines) == 1:
        return lines[0]

    # Detect if primarily Chinese
    chinese_count = sum(
        1 for line in lines for char in line if "\u4e00" <= char <= "\u9fff"
    )
    total_count = sum(len(line) for line in lines)

    if total_count > 0 and chinese_count / total_count > 0.3:
        # Chinese text: join directly (no space between lines)
        return "".join(lines)
    else:
        # English text: join with space
        return " ".join(lines)
