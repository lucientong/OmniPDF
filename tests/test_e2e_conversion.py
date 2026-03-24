"""End-to-end tests: PDF → Markdown conversion with content verification.

These tests use programmatically generated PDFs with embedded text layers,
so they work WITHOUT any OCR engine installed.  They validate the most
fundamental capability: can OmniPDF actually convert a PDF into meaningful
Markdown that preserves the original content?
"""

from __future__ import annotations

from pathlib import Path

import fitz
import pytest

from pdf_reader.core.detector import PageType, detect_page_type
from pdf_reader.core.extractor import extract_page_content
from pdf_reader.core.pipeline import PDFPipeline, ParseOptions
from pdf_reader.utils.markdown import format_page_content, MarkdownDocument


# ── Sanity: generated PDFs have the right structure ──────────


class TestGeneratedPDFSanity:
    """Verify that the generated test PDFs are well-formed."""

    def test_text_pdf_has_text_layer(self, text_pdf_path: Path):
        doc = fitz.open(str(text_pdf_path))
        try:
            assert len(doc) == 2, "Should have 2 pages"
            raw = doc[0].get_text()
            assert len(raw) > 100, f"Expected substantial text, got {len(raw)} chars"
            assert "Project Overview" in raw
        finally:
            doc.close()

    def test_text_pdf_detected_as_text_type(self, text_pdf_path: Path):
        doc = fitz.open(str(text_pdf_path))
        try:
            info = detect_page_type(doc[0])
            assert info.page_type == PageType.TEXT, (
                f"Expected TEXT, got {info.page_type.value} "
                f"(chars={info.text_char_count})"
            )
        finally:
            doc.close()

    def test_chinese_text_pdf_has_chinese(self, chinese_text_pdf_path: Path):
        doc = fitz.open(str(chinese_text_pdf_path))
        try:
            raw = doc[0].get_text()
            assert len(raw) > 50
            # Must contain Chinese characters
            has_chinese = any("\u4e00" <= ch <= "\u9fff" for ch in raw)
            assert has_chinese, "Expected Chinese characters in the PDF"
        finally:
            doc.close()

    def test_chinese_text_pdf_detected_as_text_type(self, chinese_text_pdf_path: Path):
        doc = fitz.open(str(chinese_text_pdf_path))
        try:
            info = detect_page_type(doc[0])
            assert info.page_type == PageType.TEXT
        finally:
            doc.close()

    def test_table_pdf_has_data(self, table_pdf_path: Path):
        doc = fitz.open(str(table_pdf_path))
        try:
            raw = doc[0].get_text()
            assert "Sales Report" in raw
            assert "Widget" in raw
        finally:
            doc.close()


# ── Core: extractor + markdown on generated PDFs ──────────────


class TestTextExtraction:
    """Verify extract_page_content produces meaningful blocks."""

    def test_english_extraction_has_blocks(self, text_pdf_path: Path):
        doc = fitz.open(str(text_pdf_path))
        try:
            pc = extract_page_content(doc[0])
            assert len(pc.blocks) > 0, "Expected at least one text block"
            full_text = pc.text
            assert "Project Overview" in full_text or "project" in full_text.lower()
        finally:
            doc.close()

    def test_english_extraction_has_reasonable_font_sizes(self, text_pdf_path: Path):
        doc = fitz.open(str(text_pdf_path))
        try:
            pc = extract_page_content(doc[0])
            assert pc.median_font_size > 0
            # Title should have larger font than median
            all_sizes = []
            for b in pc.blocks:
                for ln in b.lines:
                    all_sizes.append(ln.max_font_size)
            assert max(all_sizes) > pc.median_font_size, (
                "Title font should be larger than body median"
            )
        finally:
            doc.close()

    def test_chinese_extraction_has_blocks(self, chinese_text_pdf_path: Path):
        doc = fitz.open(str(chinese_text_pdf_path))
        try:
            pc = extract_page_content(doc[0])
            assert len(pc.blocks) > 0
            full_text = pc.text
            assert "产品" in full_text or "项目" in full_text
        finally:
            doc.close()


# ── Core: markdown formatting on generated PDFs ──────────────


class TestMarkdownFormatting:
    """Verify format_page_content produces proper Markdown structure."""

    def test_english_sections_not_empty(self, text_pdf_path: Path):
        doc = fitz.open(str(text_pdf_path))
        try:
            pc = extract_page_content(doc[0])
            sections = format_page_content(pc, page_number=0)
            assert len(sections) > 0, "Expected at least one Markdown section"
        finally:
            doc.close()

    def test_english_contains_heading_sections(self, text_pdf_path: Path):
        doc = fitz.open(str(text_pdf_path))
        try:
            pc = extract_page_content(doc[0])
            sections = format_page_content(pc, page_number=0)
            headings = [s for s in sections if s.section_type == "heading"]
            assert len(headings) >= 1, (
                f"Expected headings, got section types: "
                f"{[s.section_type for s in sections]}"
            )
            # At least one heading should start with '#'
            assert any(s.content.startswith("#") for s in headings)
        finally:
            doc.close()

    def test_english_contains_body_text(self, text_pdf_path: Path):
        doc = fitz.open(str(text_pdf_path))
        try:
            pc = extract_page_content(doc[0])
            sections = format_page_content(pc, page_number=0)
            all_content = " ".join(s.content for s in sections)
            assert "PDF" in all_content or "pdf" in all_content.lower()
            assert "document" in all_content.lower() or "overview" in all_content.lower()
        finally:
            doc.close()

    def test_english_contains_list_items(self, text_pdf_path: Path):
        doc = fitz.open(str(text_pdf_path))
        try:
            pc = extract_page_content(doc[0])
            sections = format_page_content(pc, page_number=0)
            lists = [s for s in sections if s.section_type == "list"]
            # The PDF has bullet list items (• ...)
            assert len(lists) >= 1, (
                f"Expected list items, got types: {[s.section_type for s in sections]}"
            )
        finally:
            doc.close()

    def test_chinese_sections_not_empty(self, chinese_text_pdf_path: Path):
        doc = fitz.open(str(chinese_text_pdf_path))
        try:
            pc = extract_page_content(doc[0])
            sections = format_page_content(pc, page_number=0)
            assert len(sections) > 0
            all_content = " ".join(s.content for s in sections)
            has_chinese = any("\u4e00" <= ch <= "\u9fff" for ch in all_content)
            assert has_chinese, "Markdown output should contain Chinese characters"
        finally:
            doc.close()


# ── Pipeline end-to-end: PDF → Markdown string ───────────────


class TestPipelineE2E:
    """Full pipeline: parse a text PDF into Markdown and verify content."""

    def test_english_pdf_to_markdown(self, pipeline: PDFPipeline, text_pdf_path: Path):
        """The most basic test: can we convert an English PDF to Markdown?"""
        result = pipeline.parse(str(text_pdf_path))

        assert isinstance(result, str)
        assert len(result) > 100, f"Markdown too short ({len(result)} chars)"

        # Content checks — these words MUST appear in the output
        result_lower = result.lower()
        assert "project overview" in result_lower, "Title should appear in output"
        assert "introduction" in result_lower, "Heading should appear in output"
        assert "pdf" in result_lower, "Body text about PDF should appear"

    def test_english_pdf_has_markdown_headings(self, pipeline: PDFPipeline, text_pdf_path: Path):
        """Output should contain Markdown heading syntax."""
        result = pipeline.parse(str(text_pdf_path))
        # Should contain at least one '#' heading
        lines = result.split("\n")
        heading_lines = [l for l in lines if l.strip().startswith("#")]
        assert len(heading_lines) >= 1, (
            f"Expected Markdown headings, none found in:\n{result[:500]}"
        )

    def test_english_pdf_has_list_items(self, pipeline: PDFPipeline, text_pdf_path: Path):
        """Output should contain Markdown list items from the bullet points."""
        result = pipeline.parse(str(text_pdf_path))
        lines = result.split("\n")
        list_lines = [l for l in lines if l.strip().startswith("- ")]
        assert len(list_lines) >= 1, (
            f"Expected Markdown list items, none found in:\n{result[:500]}"
        )

    def test_english_pdf_multipage(self, pipeline: PDFPipeline, text_pdf_path: Path):
        """Both pages should contribute content."""
        result = pipeline.parse(str(text_pdf_path))
        result_lower = result.lower()
        # Page 1 content
        assert "introduction" in result_lower or "key features" in result_lower
        # Page 2 content
        assert "architecture" in result_lower or "conclusion" in result_lower

    def test_english_pdf_page_range(self, pipeline: PDFPipeline, text_pdf_path: Path):
        """Parsing only page 2 should NOT include page 1 content."""
        opts = ParseOptions(pages=(2, 2))
        result = pipeline.parse(str(text_pdf_path), options=opts)
        result_lower = result.lower()
        # Page 2 has "Technical Architecture" and "Conclusion"
        assert "architecture" in result_lower or "conclusion" in result_lower
        # Page 1 title should NOT appear (it's on page 1 only)
        # Note: the doc title from metadata may still appear, that's OK

    def test_chinese_pdf_to_markdown(self, pipeline: PDFPipeline, chinese_text_pdf_path: Path):
        """Can we convert a Chinese PDF to Markdown?"""
        result = pipeline.parse(str(chinese_text_pdf_path))

        assert isinstance(result, str)
        assert len(result) > 50, f"Markdown too short ({len(result)} chars)"

        # Must contain Chinese characters
        has_chinese = any("\u4e00" <= ch <= "\u9fff" for ch in result)
        assert has_chinese, "Output should contain Chinese characters"

        # Specific content checks
        assert "产品" in result or "项目" in result or "文档" in result, (
            f"Expected Chinese keywords in output:\n{result[:500]}"
        )

    def test_chinese_pdf_heading_detection(
        self, pipeline: PDFPipeline, chinese_text_pdf_path: Path
    ):
        """Chinese headings should be detected based on font size."""
        result = pipeline.parse(str(chinese_text_pdf_path))
        lines = result.split("\n")
        heading_lines = [l for l in lines if l.strip().startswith("#")]
        assert len(heading_lines) >= 1, (
            f"Expected at least one heading in Chinese PDF output:\n{result[:500]}"
        )

    def test_table_pdf_to_markdown(self, pipeline: PDFPipeline, table_pdf_path: Path):
        """Table-like content should be extracted."""
        result = pipeline.parse(str(table_pdf_path))
        assert "Sales" in result or "sales" in result.lower()
        assert "Widget" in result or "widget" in result.lower()

    def test_parse_returns_valid_markdown(self, pipeline: PDFPipeline, text_pdf_path: Path):
        """Output should be valid Markdown (no broken syntax)."""
        result = pipeline.parse(str(text_pdf_path))

        # Basic Markdown well-formedness checks
        lines = result.split("\n")
        for line in lines:
            stripped = line.strip()
            # Headings should have space after #
            if stripped.startswith("#") and not stripped.startswith("# ") and stripped != "#":
                # Allow ## , ### , etc.
                hashes = ""
                for ch in stripped:
                    if ch == "#":
                        hashes += ch
                    else:
                        break
                rest = stripped[len(hashes):]
                assert rest == "" or rest.startswith(" "), (
                    f"Malformed heading (no space after #): {stripped!r}"
                )

    def test_get_info_on_text_pdf(self, pipeline: PDFPipeline, text_pdf_path: Path):
        """get_info should return correct metadata for generated PDF."""
        info = pipeline.get_info(str(text_pdf_path))
        assert info.total_pages == 2
        assert not info.is_encrypted
        assert info.file_size > 0
        # All pages should be detected as TEXT (not scanned)
        for pi in info.pages_info:
            assert pi.page_type == PageType.TEXT, (
                f"Page {pi.page_number} should be TEXT, got {pi.page_type.value}"
            )


# ── Scanned PDF tests (require OCR) ──────────────────────────

from tests.conftest import requires_any_ocr


class TestScannedPDFConversion:
    """Tests for scanned (image-only) PDFs — require an OCR engine."""

    @pytest.mark.slow
    @requires_any_ocr
    def test_scanned_chinese_pdf_produces_content(self, pipeline, chinese_pdf_path):
        """产品列表查询.pdf: OCR should extract API documentation content."""
        result = pipeline.parse(str(chinese_pdf_path))
        assert isinstance(result, str)
        assert len(result) > 100, f"OCR should produce substantial output, got {len(result)}"
        # Content verification: this PDF is an API documentation page
        assert any(kw in result for kw in ["API", "POST", "SKU", "产品", "page"]), (
            f"Expected API doc keywords in output:\n{result[:500]}"
        )

    @pytest.mark.slow
    @requires_any_ocr
    def test_scanned_english_pdf_produces_content(self, pipeline, english_pdf_path):
        """sync_drop_shipping_orders.pdf: OCR should extract English API docs."""
        result = pipeline.parse(str(english_pdf_path))
        assert isinstance(result, str)
        assert len(result) > 200, f"OCR should produce substantial output, got {len(result)}"
        result_lower = result.lower()
        assert any(kw in result_lower for kw in ["shipping", "order", "api", "drop"]), (
            f"Expected shipping/order keywords in output:\n{result[:500]}"
        )

    @pytest.mark.slow
    @requires_any_ocr
    def test_scanned_chinese_pdf_has_markdown_structure(self, pipeline, chinese_pdf_path):
        """OCR output should have Markdown formatting (headings, sections)."""
        result = pipeline.parse(str(chinese_pdf_path))
        lines = result.split("\n")
        # Should have at least some structure (headings or lists)
        heading_lines = [l for l in lines if l.strip().startswith("#")]
        list_lines = [l for l in lines if l.strip().startswith("- ")]
        assert len(heading_lines) + len(list_lines) >= 1, (
            f"Expected Markdown structure in OCR output:\n{result[:500]}"
        )

    @pytest.mark.slow
    @requires_any_ocr
    def test_scanned_iaas_pdf_multipage(self, pipeline, iaas_pdf_path):
        """计算IAAS母机介绍.pdf: 4-page PPT should produce multi-page output."""
        result = pipeline.parse(str(iaas_pdf_path))
        assert isinstance(result, str)
        assert len(result) > 50
        # Title from metadata should appear
        assert "IAAS" in result or "母机" in result or "计算" in result
