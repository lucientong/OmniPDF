"""Tests for pdf_reader.core.pipeline — end-to-end PDF parsing."""

from __future__ import annotations

import pytest

from pdf_reader.core.pipeline import PDFInfo, PDFPipeline, ParseOptions, _format_file_size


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


# ── get_info integration ─────────────────────────────────────


class TestGetInfo:
    def test_chinese_pdf_info(self, pipeline, chinese_pdf_path):
        info = pipeline.get_info(str(chinese_pdf_path))
        assert isinstance(info, PDFInfo)
        assert info.total_pages > 0
        assert info.file_size > 0
        assert not info.is_encrypted

    def test_english_pdf_info(self, pipeline, english_pdf_path):
        info = pipeline.get_info(str(english_pdf_path))
        assert isinstance(info, PDFInfo)
        assert info.total_pages > 0

    def test_info_to_dict(self, pipeline, chinese_pdf_path):
        info = pipeline.get_info(str(chinese_pdf_path))
        d = info.to_dict()
        assert "file_path" in d
        assert "total_pages" in d
        assert "page_types" in d
        assert set(d["page_types"].keys()) == {"text", "scanned", "mixed"}
        assert "pages_detail" in d
        assert len(d["pages_detail"]) == info.total_pages

    def test_file_not_found(self, pipeline):
        with pytest.raises(FileNotFoundError):
            pipeline.get_info("/nonexistent/file.pdf")


# ── parse integration ─────────────────────────────────────────


class TestParse:
    @pytest.mark.slow
    def test_parse_chinese_pdf(self, pipeline, chinese_pdf_path):
        result = pipeline.parse(str(chinese_pdf_path))
        assert isinstance(result, str)
        assert len(result) > 0

    @pytest.mark.slow
    def test_parse_english_pdf(self, pipeline, english_pdf_path):
        result = pipeline.parse(str(english_pdf_path))
        assert isinstance(result, str)
        assert len(result) > 0

    @pytest.mark.slow
    def test_parse_with_page_range(self, pipeline, chinese_pdf_path):
        options = ParseOptions(pages=(1, 1))
        result = pipeline.parse(str(chinese_pdf_path), options=options)
        assert isinstance(result, str)

    @pytest.mark.slow
    def test_parse_no_watermark(self, pipeline, chinese_pdf_path):
        options = ParseOptions(remove_watermark=False)
        result = pipeline.parse(str(chinese_pdf_path), options=options)
        assert isinstance(result, str)

    def test_parse_file_not_found(self, pipeline):
        with pytest.raises(FileNotFoundError):
            pipeline.parse("/nonexistent/file.pdf")
