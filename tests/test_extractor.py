"""Tests for pdf_reader.core.extractor — structured text extraction."""

from __future__ import annotations

import fitz
import pytest

from pdf_reader.core.extractor import (
    PageContent,
    TextBlock,
    TextLine,
    TextSpan,
    _calculate_median,
    extract_page_content,
    extract_plain_text,
)


# ── _calculate_median ─────────────────────────────────────────


class TestCalculateMedian:
    def test_odd_count(self):
        assert _calculate_median([1.0, 3.0, 2.0]) == 2.0

    def test_even_count(self):
        assert _calculate_median([1.0, 2.0, 3.0, 4.0]) == 2.5

    def test_single_value(self):
        assert _calculate_median([5.0]) == 5.0

    def test_empty_list(self):
        assert _calculate_median([]) == 0.0

    def test_identical_values(self):
        assert _calculate_median([12.0, 12.0, 12.0]) == 12.0


# ── Data structure property tests ─────────────────────────────


class TestTextLineProperties:
    def test_text_concatenation(self):
        line = TextLine(spans=[
            TextSpan(text="Hello ", font_size=12, font_name="F", is_bold=False, is_italic=False, bbox=(0, 0, 50, 10)),
            TextSpan(text="World", font_size=12, font_name="F", is_bold=False, is_italic=False, bbox=(50, 0, 100, 10)),
        ])
        assert line.text == "Hello World"

    def test_max_font_size(self):
        line = TextLine(spans=[
            TextSpan(text="Small", font_size=10, font_name="F", is_bold=False, is_italic=False, bbox=(0, 0, 50, 10)),
            TextSpan(text="Big", font_size=24, font_name="F", is_bold=False, is_italic=False, bbox=(50, 0, 100, 10)),
        ])
        assert line.max_font_size == 24.0

    def test_is_bold_majority(self):
        line = TextLine(spans=[
            TextSpan(text="Bold text here", font_size=12, font_name="F-Bold", is_bold=True, is_italic=False, bbox=(0, 0, 80, 10)),
            TextSpan(text="no", font_size=12, font_name="F", is_bold=False, is_italic=False, bbox=(80, 0, 90, 10)),
        ])
        assert line.is_bold is True

    def test_is_not_bold_minority(self):
        line = TextLine(spans=[
            TextSpan(text="no", font_size=12, font_name="F", is_bold=False, is_italic=False, bbox=(0, 0, 10, 10)),
            TextSpan(text="Normal text here", font_size=12, font_name="F", is_bold=False, is_italic=False, bbox=(10, 0, 100, 10)),
        ])
        assert line.is_bold is False

    def test_empty_line(self):
        line = TextLine(spans=[])
        assert line.text == ""
        assert line.max_font_size == 0.0
        assert line.is_bold is False


class TestPageContentProperties:
    def test_text_property(self):
        block1 = TextBlock(lines=[
            TextLine(spans=[TextSpan(text="Line 1", font_size=12, font_name="F", is_bold=False, is_italic=False, bbox=(0,0,100,10))]),
        ])
        block2 = TextBlock(lines=[
            TextLine(spans=[TextSpan(text="Line 2", font_size=12, font_name="F", is_bold=False, is_italic=False, bbox=(0,0,100,10))]),
        ])
        page = PageContent(page_number=0, blocks=[block1, block2])
        assert "Line 1" in page.text
        assert "Line 2" in page.text


# ── Integration: scanned fixture PDFs (no text layer) ─────────


class TestExtractPageContentScannedPDF:
    """Scanned PDFs have NO text layer — extractor should return empty blocks."""

    def test_scanned_chinese_pdf_has_no_text_blocks(self, chinese_pdf_path):
        """产品列表查询.pdf is a scanned image — extract_page_content should yield empty."""
        doc = fitz.open(str(chinese_pdf_path))
        try:
            page_content = extract_page_content(doc[0])
            assert isinstance(page_content, PageContent)
            assert page_content.page_number == 0
            # Scanned PDF: text layer is empty
            assert len(page_content.blocks) == 0, (
                f"Scanned PDF should have 0 text blocks, got {len(page_content.blocks)}"
            )
            assert page_content.text.strip() == ""
        finally:
            doc.close()

    def test_scanned_english_pdf_has_no_text_blocks(self, english_pdf_path):
        """sync_drop_shipping_orders.pdf is a scanned image — no text layer."""
        doc = fitz.open(str(english_pdf_path))
        try:
            page_content = extract_page_content(doc[0])
            assert isinstance(page_content, PageContent)
            assert len(page_content.blocks) == 0
        finally:
            doc.close()

    def test_plain_text_extraction_empty_on_scanned(self, chinese_pdf_path):
        """extract_plain_text on a scanned PDF should return empty string."""
        doc = fitz.open(str(chinese_pdf_path))
        try:
            text = extract_plain_text(doc[0])
            assert isinstance(text, str)
            assert text == "", f"Expected empty, got {len(text)} chars"
        finally:
            doc.close()


# ── Integration: generated text PDFs (real text layer) ────────


class TestExtractPageContentTextPDF:
    """Generated PDFs with embedded text layer — should produce real content."""

    def test_english_text_pdf_has_blocks(self, text_pdf_path):
        doc = fitz.open(str(text_pdf_path))
        try:
            page_content = extract_page_content(doc[0])
            assert isinstance(page_content, PageContent)
            assert page_content.page_number == 0
            assert len(page_content.blocks) > 0, "Text PDF should have text blocks"
            assert page_content.median_font_size > 0

            # Verify block structure
            block = page_content.blocks[0]
            assert isinstance(block, TextBlock)
            assert len(block.lines) > 0
            assert block.lines[0].text.strip() != ""
        finally:
            doc.close()

    def test_english_text_pdf_contains_expected_content(self, text_pdf_path):
        doc = fitz.open(str(text_pdf_path))
        try:
            page_content = extract_page_content(doc[0])
            full_text = page_content.text.lower()
            assert "project overview" in full_text, (
                f"Expected 'Project Overview' in extracted text, got: {full_text[:200]}"
            )
        finally:
            doc.close()

    def test_english_text_pdf_font_sizes_vary(self, text_pdf_path):
        """Headings should have different font sizes from body text."""
        doc = fitz.open(str(text_pdf_path))
        try:
            page_content = extract_page_content(doc[0])
            all_sizes = set()
            for block in page_content.blocks:
                for line in block.lines:
                    all_sizes.add(round(line.max_font_size, 1))
            assert len(all_sizes) > 1, (
                f"Expected multiple font sizes for heading detection, got: {all_sizes}"
            )
        finally:
            doc.close()

    def test_chinese_text_pdf_has_blocks(self, chinese_text_pdf_path):
        doc = fitz.open(str(chinese_text_pdf_path))
        try:
            page_content = extract_page_content(doc[0])
            assert len(page_content.blocks) > 0
            full_text = page_content.text
            has_chinese = any("\u4e00" <= ch <= "\u9fff" for ch in full_text)
            assert has_chinese, "Chinese PDF extraction should contain Chinese characters"
        finally:
            doc.close()

    def test_plain_text_extraction_on_text_pdf(self, text_pdf_path):
        doc = fitz.open(str(text_pdf_path))
        try:
            text = extract_plain_text(doc[0])
            assert isinstance(text, str)
            assert len(text) > 50, f"Expected substantial text, got {len(text)} chars"
            assert "Project Overview" in text or "project" in text.lower()
        finally:
            doc.close()
