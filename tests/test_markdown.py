"""Tests for pdf_reader.utils.markdown — Markdown formatting utilities."""

from __future__ import annotations

import pytest

from pdf_reader.core.extractor import TextLine, TextSpan
from pdf_reader.utils.markdown import (
    MarkdownDocument,
    MarkdownSection,
    _detect_heading_level,
    _format_list_item,
    _is_list_item,
    _join_paragraph,
    _looks_like_heading,
    format_ocr_text,
    format_table_markdown,
)


# ── _join_paragraph ───────────────────────────────────────────


class TestJoinParagraph:
    def test_single_line(self):
        assert _join_paragraph(["Hello world"]) == "Hello world"

    def test_empty_list(self):
        assert _join_paragraph([]) == ""

    def test_english_lines_joined_with_space(self):
        lines = ["The quick brown", "fox jumps over", "the lazy dog"]
        result = _join_paragraph(lines)
        assert result == "The quick brown fox jumps over the lazy dog"

    def test_chinese_lines_joined_without_space(self):
        lines = ["这是第一行", "这是第二行", "这是第三行"]
        result = _join_paragraph(lines)
        assert result == "这是第一行这是第二行这是第三行"

    def test_mixed_content_chinese_dominant(self):
        """When > 30% Chinese chars, join without spaces."""
        lines = ["产品说明：这是一个测试", "更多中文内容在这里"]
        result = _join_paragraph(lines)
        assert " " not in result  # No space between lines

    def test_mixed_content_english_dominant(self):
        """When < 30% Chinese chars, join with spaces."""
        lines = ["This is mostly English text", "with some 中文"]
        result = _join_paragraph(lines)
        assert "text with" in result  # Space between lines


# ── _is_list_item ─────────────────────────────────────────────


class TestIsListItem:
    @pytest.mark.parametrize("text", [
        "• Item one",
        "- Item two",
        "* Item three",
        "● Bullet item",
        "○ Open bullet",
        "▪ Square bullet",
        "· Middle dot bullet",
    ])
    def test_bullet_patterns(self, text):
        assert _is_list_item(text) is True

    @pytest.mark.parametrize("text", [
        "1. First",
        "2) Second",
        "3、Third",
        "(4) Fourth",
        "① Circle one",
    ])
    def test_numbered_patterns(self, text):
        assert _is_list_item(text) is True

    @pytest.mark.parametrize("text", [
        "Normal paragraph text",
        "Not a list",
        "The 1. is in the middle",
        "",
    ])
    def test_non_list_items(self, text):
        assert _is_list_item(text) is False


# ── _format_list_item ─────────────────────────────────────────


class TestFormatListItem:
    def test_bullet_to_markdown(self):
        assert _format_list_item("• Item") == "- Item"

    def test_numbered_to_markdown(self):
        assert _format_list_item("1. Item") == "- Item"

    def test_parenthesized_to_markdown(self):
        assert _format_list_item("(2) Item") == "- Item"

    def test_circled_to_markdown(self):
        assert _format_list_item("① Item") == "- Item"

    def test_middle_dot_to_markdown(self):
        assert _format_list_item("· Item") == "- Item"


# ── _looks_like_heading ───────────────────────────────────────


class TestLooksLikeHeading:
    def test_short_title_case(self):
        assert _looks_like_heading("Introduction") is True

    def test_all_caps(self):
        assert _looks_like_heading("SUMMARY") is True

    def test_too_long(self):
        assert _looks_like_heading("A" * 51) is False

    def test_ends_with_period(self):
        assert _looks_like_heading("Not a heading.") is False

    def test_ends_with_chinese_period(self):
        assert _looks_like_heading("不是标题。") is False

    def test_single_char(self):
        assert _looks_like_heading("A") is False

    def test_list_item_not_heading(self):
        assert _looks_like_heading("- Item") is False

    def test_lowercase_not_heading(self):
        assert _looks_like_heading("this is not a heading") is False


# ── _detect_heading_level ─────────────────────────────────────


class TestDetectHeadingLevel:
    def _make_line(self, text: str, font_size: float, is_bold: bool = False) -> TextLine:
        span = TextSpan(
            text=text,
            font_size=font_size,
            font_name="TestFont-Bold" if is_bold else "TestFont",
            is_bold=is_bold,
            is_italic=False,
            bbox=(0, 0, 100, 20),
        )
        return TextLine(spans=[span], bbox=(0, 0, 100, 20))

    def test_h1_large_font(self):
        line = self._make_line("Title", font_size=24.0)
        assert _detect_heading_level(line, median_font_size=12.0) == 1

    def test_h2_medium_large_font(self):
        line = self._make_line("Section", font_size=20.0)
        assert _detect_heading_level(line, median_font_size=12.0) == 2

    def test_h3_slightly_large_bold(self):
        line = self._make_line("Subsection", font_size=16.0, is_bold=True)
        assert _detect_heading_level(line, median_font_size=12.0) == 3

    def test_h4_small_bold_short(self):
        line = self._make_line("Small heading", font_size=14.0, is_bold=True)
        assert _detect_heading_level(line, median_font_size=12.0) == 4

    def test_no_heading_normal_text(self):
        line = self._make_line("Normal paragraph text", font_size=12.0)
        assert _detect_heading_level(line, median_font_size=12.0) == 0

    def test_no_heading_too_long(self):
        line = self._make_line("A" * 101, font_size=24.0)
        assert _detect_heading_level(line, median_font_size=12.0) == 0

    def test_no_heading_zero_median(self):
        line = self._make_line("Title", font_size=24.0)
        assert _detect_heading_level(line, median_font_size=0) == 0

    def test_empty_spans(self):
        line = TextLine(spans=[], bbox=(0, 0, 100, 20))
        assert _detect_heading_level(line, median_font_size=12.0) == 0


# ── format_ocr_text ───────────────────────────────────────────


class TestFormatOcrText:
    def test_empty_text(self):
        assert format_ocr_text("") == []
        assert format_ocr_text("   ") == []

    def test_simple_paragraph(self):
        sections = format_ocr_text("This is a simple sentence that is long enough.")
        assert len(sections) >= 1
        assert sections[0].section_type == "text"

    def test_heading_detection(self):
        text = "INTRODUCTION\n\nThis is the body text."
        sections = format_ocr_text(text)
        headings = [s for s in sections if s.section_type == "heading"]
        assert len(headings) >= 1
        assert "INTRODUCTION" in headings[0].content

    def test_list_detection(self):
        text = "- Item one\n- Item two\n- Item three"
        sections = format_ocr_text(text)
        lists = [s for s in sections if s.section_type == "list"]
        assert len(lists) == 3

    def test_paragraph_breaks(self):
        text = "Paragraph one.\n\nParagraph two."
        sections = format_ocr_text(text)
        text_sections = [s for s in sections if s.section_type == "text"]
        assert len(text_sections) == 2

    def test_page_number_metadata(self):
        sections = format_ocr_text("Hello", page_number=5)
        assert all(s.page_number == 5 for s in sections)


# ── format_table_markdown ─────────────────────────────────────


class TestFormatTableMarkdown:
    def test_wraps_in_section(self):
        md = "| A | B |\n| - | - |\n| 1 | 2 |"
        section = format_table_markdown(md, page_number=3)
        assert section.section_type == "table"
        assert section.page_number == 3
        assert section.content == md


# ── MarkdownDocument ──────────────────────────────────────────


class TestMarkdownDocument:
    def test_empty_document(self):
        doc = MarkdownDocument()
        assert doc.to_string() == ""

    def test_with_title(self):
        doc = MarkdownDocument(title="My Document")
        doc.sections = [MarkdownSection(content="Hello", page_number=0)]
        result = doc.to_string()
        assert result.startswith("# My Document")
        assert "Hello" in result

    def test_page_separation(self):
        doc = MarkdownDocument()
        doc.sections = [
            MarkdownSection(content="Page 1 content", page_number=0),
            MarkdownSection(content="Page 2 content", page_number=1),
        ]
        result = doc.to_string()
        assert "Page 1 content" in result
        assert "Page 2 content" in result
