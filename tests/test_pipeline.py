"""Tests for pdf_reader.core.pipeline — end-to-end PDF parsing."""

from __future__ import annotations

from pathlib import Path

import pytest

from pdf_reader.core.detector import PageType
from pdf_reader.core.pipeline import PDFInfo, PDFPipeline, ParseOptions, _format_file_size
from tests.conftest import requires_any_ocr


# ── _format_file_size ─────────────────────────────────────────


class TestFormatFileSize:
    def test_bytes(self):
        assert _format_file_size(500) == "500.0 B"

    def test_kilobytes(self):
        assert _format_file_size(2048) == "2.0 KB"

    def test_megabytes(self):
        assert _format_file_size(3 * 1024 * 1024) == "3.0 MB"

    def test_gigabytes(self):
        assert _format_file_size(2 * 1024 ** 3) == "2.0 GB"

    def test_zero(self):
        assert _format_file_size(0) == "0.0 B"


# ── _resolve_page_range ──────────────────────────────────────


class TestResolvePageRange:
    def test_none_returns_full_range(self):
        start, end = PDFPipeline._resolve_page_range(None, 10)
        assert start == 0
        assert end == 9

    def test_explicit_range(self):
        start, end = PDFPipeline._resolve_page_range((2, 5), 10)
        assert start == 1  # 0-based
        assert end == 4

    def test_single_page(self):
        start, end = PDFPipeline._resolve_page_range((3, 3), 10)
        assert start == 2
        assert end == 2

    def test_clamped_to_bounds(self):
        start, end = PDFPipeline._resolve_page_range((1, 100), 5)
        assert start == 0
        assert end == 4

    def test_inverted_range_swapped(self):
        start, end = PDFPipeline._resolve_page_range((5, 2), 10)
        assert start == 1
        assert end == 4


# ── get_info integration (scanned fixture PDFs) ──────────────


class TestGetInfoScanned:
    """get_info tests using scanned fixture PDFs (no OCR needed for info)."""

    def test_chinese_pdf_info(self, pipeline, chinese_pdf_path):
        info = pipeline.get_info(str(chinese_pdf_path))
        assert isinstance(info, PDFInfo)
        assert info.total_pages == 1
        assert info.file_size > 0
        assert not info.is_encrypted
        # Must be detected as scanned (no text layer)
        assert info.pages_info[0].page_type == PageType.SCANNED

    def test_english_pdf_info(self, pipeline, english_pdf_path):
        info = pipeline.get_info(str(english_pdf_path))
        assert isinstance(info, PDFInfo)
        assert info.total_pages == 1
        assert not info.is_encrypted
        assert info.pages_info[0].page_type == PageType.SCANNED

    def test_iaas_pdf_info(self, pipeline, iaas_pdf_path):
        """计算IAAS母机介绍.pdf: 4-page scanned PPT with title metadata."""
        info = pipeline.get_info(str(iaas_pdf_path))
        assert isinstance(info, PDFInfo)
        assert info.total_pages == 4
        assert not info.is_encrypted
        assert info.file_size > 0
        # All 4 pages should be scanned
        for pi in info.pages_info:
            assert pi.page_type == PageType.SCANNED
        # Should have metadata title
        assert "IAAS" in info.title or "母机" in info.title

    def test_info_to_dict(self, pipeline, chinese_pdf_path):
        info = pipeline.get_info(str(chinese_pdf_path))
        d = info.to_dict()
        assert "file_path" in d
        assert "total_pages" in d
        assert "page_types" in d
        assert set(d["page_types"].keys()) == {"text", "scanned", "mixed"}
        # Chinese PDF: 1 page, all scanned
        assert d["page_types"]["scanned"] == 1
        assert d["page_types"]["text"] == 0
        assert "pages_detail" in d
        assert len(d["pages_detail"]) == info.total_pages

    def test_iaas_info_to_dict(self, pipeline, iaas_pdf_path):
        info = pipeline.get_info(str(iaas_pdf_path))
        d = info.to_dict()
        assert d["total_pages"] == 4
        assert d["page_types"]["scanned"] == 4
        assert d["page_types"]["text"] == 0
        assert len(d["pages_detail"]) == 4
        # Each page should have images with significant area
        for detail in d["pages_detail"]:
            assert detail["images"] > 0
            assert detail["image_area_ratio"] > 0.5

    def test_file_not_found(self, pipeline):
        with pytest.raises(FileNotFoundError):
            pipeline.get_info("/nonexistent/file.pdf")


# ── get_info with generated text PDF ─────────────────────────


class TestGetInfoTextPDF:
    """get_info tests using generated text PDFs — always runnable."""

    def test_text_pdf_info(self, pipeline: PDFPipeline, text_pdf_path: Path):
        info = pipeline.get_info(str(text_pdf_path))
        assert isinstance(info, PDFInfo)
        assert info.total_pages == 2
        assert info.file_size > 0
        assert not info.is_encrypted

    def test_text_pdf_all_pages_are_text_type(self, pipeline: PDFPipeline, text_pdf_path: Path):
        info = pipeline.get_info(str(text_pdf_path))
        for pi in info.pages_info:
            assert pi.page_type == PageType.TEXT, (
                f"Page {pi.page_number} should be TEXT but is {pi.page_type.value}"
            )

    def test_text_pdf_info_to_dict(self, pipeline: PDFPipeline, text_pdf_path: Path):
        info = pipeline.get_info(str(text_pdf_path))
        d = info.to_dict()
        assert d["total_pages"] == 2
        assert d["page_types"]["text"] == 2
        assert d["page_types"]["scanned"] == 0


# ── parse with generated text PDF (fast, no OCR) ─────────────


class TestParseTextPDF:
    """Parse tests using generated text PDFs — always runnable, no OCR needed."""

    def test_parse_english_text_pdf(self, pipeline: PDFPipeline, text_pdf_path: Path):
        result = pipeline.parse(str(text_pdf_path))
        assert isinstance(result, str)
        assert len(result) > 100
        assert "project overview" in result.lower()

    def test_parse_chinese_text_pdf(self, pipeline: PDFPipeline, chinese_text_pdf_path: Path):
        result = pipeline.parse(str(chinese_text_pdf_path))
        assert isinstance(result, str)
        assert len(result) > 50
        has_chinese = any("\u4e00" <= ch <= "\u9fff" for ch in result)
        assert has_chinese

    def test_parse_with_page_range(self, pipeline: PDFPipeline, text_pdf_path: Path):
        opts = ParseOptions(pages=(1, 1))
        result = pipeline.parse(str(text_pdf_path), options=opts)
        assert isinstance(result, str)
        assert len(result) > 0

    def test_parse_no_watermark(self, pipeline: PDFPipeline, text_pdf_path: Path):
        opts = ParseOptions(remove_watermark=False)
        result = pipeline.parse(str(text_pdf_path), options=opts)
        assert isinstance(result, str)
        assert len(result) > 0

    def test_parse_file_not_found(self, pipeline):
        with pytest.raises(FileNotFoundError):
            pipeline.parse("/nonexistent/file.pdf")


# ── parse scanned PDFs (slow, requires OCR) ──────────────────


class TestParseScannedPDF:
    """Parse scanned (image-only) fixture PDFs — requires OCR engine."""

    @pytest.mark.slow
    @requires_any_ocr
    def test_parse_chinese_scanned_pdf(self, pipeline, chinese_pdf_path):
        """Parse 产品列表查询.pdf — should produce API documentation content."""
        result = pipeline.parse(str(chinese_pdf_path))
        assert isinstance(result, str)
        assert len(result) > 100, f"OCR should produce substantial output, got {len(result)} chars"
        # This PDF contains API documentation — check for recognizable content
        result_lower = result.lower()
        assert any(kw in result for kw in ["API", "api", "POST", "SKU", "sku", "产品"]), (
            f"Expected API documentation keywords in output:\n{result[:500]}"
        )

    @pytest.mark.slow
    @requires_any_ocr
    def test_parse_english_scanned_pdf(self, pipeline, english_pdf_path):
        """Parse sync_drop_shipping_orders.pdf — should produce English API docs."""
        result = pipeline.parse(str(english_pdf_path))
        assert isinstance(result, str)
        assert len(result) > 200, f"OCR should produce substantial output, got {len(result)} chars"
        result_lower = result.lower()
        # This PDF contains drop shipping order API docs
        assert any(kw in result_lower for kw in ["drop", "shipping", "order", "api", "post"]), (
            f"Expected shipping/order keywords in output:\n{result[:500]}"
        )

    @pytest.mark.slow
    @requires_any_ocr
    def test_parse_iaas_pdf(self, pipeline, iaas_pdf_path):
        """Parse 计算IAAS母机介绍.pdf — 4-page PPT about IAAS infrastructure."""
        result = pipeline.parse(str(iaas_pdf_path))
        assert isinstance(result, str)
        assert len(result) > 50, f"OCR should produce some output, got {len(result)} chars"
        # Title should be preserved from metadata
        assert "IAAS" in result or "母机" in result or "计算" in result, (
            f"Expected IAAS/母机/计算 in output:\n{result[:500]}"
        )

    @pytest.mark.slow
    @requires_any_ocr
    def test_parse_scanned_with_page_range(self, pipeline, iaas_pdf_path):
        """Parse only page 1 of 4-page IAAS PDF."""
        options = ParseOptions(pages=(1, 1))
        result = pipeline.parse(str(iaas_pdf_path), options=options)
        assert isinstance(result, str)
        assert len(result) > 0

    @pytest.mark.slow
    @requires_any_ocr
    def test_parse_scanned_page_range_subset(self, pipeline, iaas_pdf_path):
        """Parse pages 2-3 of 4-page IAAS PDF — should be shorter than full."""
        full_result = pipeline.parse(str(iaas_pdf_path))
        subset_options = ParseOptions(pages=(2, 3))
        subset_result = pipeline.parse(str(iaas_pdf_path), options=subset_options)
        assert len(subset_result) > 0
        assert len(subset_result) < len(full_result), (
            "Parsing a subset of pages should produce less output than full parse"
        )
