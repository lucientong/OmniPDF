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


# ── Integration: extract from real PDF ────────────────────────


class TestExtractPageContent:
    def test_chinese_pdf_extraction(self, chinese_pdf_path):
        doc = fitz.open(str(chinese_pdf_path))
        try:
            page_content = extract_page_content(doc[0])
            assert isinstance(page_content, PageContent)
            assert page_content.page_number == 0
            assert page_content.median_font_size > 0
            # Should have some blocks if the PDF has text
            if page_content.blocks:
                block = page_content.blocks[0]
                assert isinstance(block, TextBlock)
                assert len(block.lines) > 0
        finally:
            doc.close()

    def test_english_pdf_extraction(self, english_pdf_path):
        doc = fitz.open(str(english_pdf_path))
        try:
            page_content = extract_page_content(doc[0])
            assert isinstance(page_content, PageContent)
            assert page_content.median_font_size > 0
        finally:
            doc.close()

    def test_plain_text_extraction(self, chinese_pdf_path):
        doc = fitz.open(str(chinese_pdf_path))
        try:
            text = extract_plain_text(doc[0])
            assert isinstance(text, str)
        finally:
            doc.close()
