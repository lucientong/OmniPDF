"""Tests for pdf_reader.core.detector — page type classification."""

from __future__ import annotations

import fitz
import pytest

from pdf_reader.core.detector import (
    IMAGE_AREA_RATIO_THRESHOLD,
    MIN_TEXT_CHARS_FOR_MIXED,
    MIN_TEXT_CHARS_FOR_TEXT_PAGE,
    PageType,
    _classify_page,
    detect_document,
    detect_page_type,
)


# ── _classify_page unit tests ─────────────────────────────────


class TestClassifyPage:
    """Pure-function tests for _classify_page at various thresholds."""

    def test_text_page_sufficient_text_no_images(self):
        result = _classify_page(
            text_char_count=100,
            image_count=0,
            image_area_ratio=0.0,
        )
        assert result == PageType.TEXT

    def test_text_page_sufficient_text_small_images(self):
        result = _classify_page(
            text_char_count=100,
            image_count=2,
            image_area_ratio=0.3,
        )
        assert result == PageType.TEXT

    def test_scanned_page_no_text_has_images(self):
        result = _classify_page(
            text_char_count=5,
            image_count=1,
            image_area_ratio=0.8,
        )
        assert result == PageType.SCANNED

    def test_scanned_page_no_text_no_images(self):
        """Blank page → SCANNED (OCR returns empty)."""
        result = _classify_page(
            text_char_count=0,
            image_count=0,
            image_area_ratio=0.0,
        )
        assert result == PageType.SCANNED

    def test_mixed_page_some_text_dominant_images(self):
        result = _classify_page(
            text_char_count=30,
            image_count=3,
            image_area_ratio=0.7,
        )
        assert result == PageType.MIXED

    def test_text_page_sufficient_text_dominant_images(self):
        """Sufficient text + dominant images → MIXED (second branch matches first)."""
        result = _classify_page(
            text_char_count=200,
            image_count=1,
            image_area_ratio=0.9,
        )
        assert result == PageType.MIXED

    def test_fourth_branch_sufficient_text_no_images_but_not_first(self):
        """has_sufficient_text but no images and no dominant images → TEXT (first branch)."""
        # The 4th branch (has_sufficient_text alone) is a fallback for edge cases
        # In practice, the 1st branch catches most "sufficient text" cases
        result = _classify_page(
            text_char_count=200,
            image_count=0,
            image_area_ratio=0.0,
        )
        assert result == PageType.TEXT

    def test_boundary_text_chars_at_threshold(self):
        """Exactly at MIN_TEXT_CHARS_FOR_TEXT_PAGE → TEXT."""
        result = _classify_page(
            text_char_count=MIN_TEXT_CHARS_FOR_TEXT_PAGE,
            image_count=0,
            image_area_ratio=0.0,
        )
        assert result == PageType.TEXT

    def test_boundary_text_chars_below_threshold(self):
        result = _classify_page(
            text_char_count=MIN_TEXT_CHARS_FOR_TEXT_PAGE - 1,
            image_count=1,
            image_area_ratio=0.6,
        )
        assert result in (PageType.SCANNED, PageType.MIXED)

    def test_mixed_boundary_some_text_at_threshold(self):
        result = _classify_page(
            text_char_count=MIN_TEXT_CHARS_FOR_MIXED,
            image_count=2,
            image_area_ratio=IMAGE_AREA_RATIO_THRESHOLD + 0.01,
        )
        assert result == PageType.MIXED


# ── Integration tests with real PDF fixtures ──────────────────


class TestDetectPageTypeWithPDF:
    """Use fixture PDFs to verify detect_page_type returns correct classification."""

    def test_chinese_scanned_pdf_detected_as_scanned(self, chinese_pdf_path):
        """产品列表查询.pdf is pure image — MUST be detected as SCANNED."""
        doc = fitz.open(str(chinese_pdf_path))
        try:
            assert len(doc) > 0
            page_info = detect_page_type(doc[0])
            assert page_info.page_type == PageType.SCANNED, (
                f"Expected SCANNED, got {page_info.page_type.value} "
                f"(chars={page_info.text_char_count}, imgs={page_info.image_count})"
            )
            assert page_info.page_number == 0
            assert page_info.width > 0
            assert page_info.height > 0
            assert page_info.text_char_count == 0
            assert page_info.image_count > 0
        finally:
            doc.close()

    def test_english_scanned_pdf_detected_as_scanned(self, english_pdf_path):
        """sync_drop_shipping_orders.pdf is pure image — MUST be SCANNED."""
        doc = fitz.open(str(english_pdf_path))
        try:
            assert len(doc) > 0
            page_info = detect_page_type(doc[0])
            assert page_info.page_type == PageType.SCANNED, (
                f"Expected SCANNED, got {page_info.page_type.value}"
            )
            assert page_info.text_char_count == 0
        finally:
            doc.close()

    def test_iaas_pdf_all_pages_scanned(self, iaas_pdf_path):
        """计算IAAS母机介绍.pdf (4-page PPT) — all pages should be SCANNED."""
        doc = fitz.open(str(iaas_pdf_path))
        try:
            assert len(doc) == 4
            for i in range(len(doc)):
                page_info = detect_page_type(doc[i])
                assert page_info.page_type == PageType.SCANNED, (
                    f"Page {i+1}: expected SCANNED, got {page_info.page_type.value} "
                    f"(chars={page_info.text_char_count})"
                )
        finally:
            doc.close()

    def test_detect_document_returns_all_pages(self, chinese_pdf_path):
        doc = fitz.open(str(chinese_pdf_path))
        try:
            pages_info = detect_document(doc)
            assert len(pages_info) == len(doc)
            for pi in pages_info:
                assert pi.page_type == PageType.SCANNED
        finally:
            doc.close()

    def test_detect_document_iaas_pdf(self, iaas_pdf_path):
        """detect_document on 4-page PDF should return 4 SCANNED results."""
        doc = fitz.open(str(iaas_pdf_path))
        try:
            pages_info = detect_document(doc)
            assert len(pages_info) == 4
            for pi in pages_info:
                assert pi.page_type == PageType.SCANNED
                assert pi.image_count > 0
                assert pi.image_area_ratio > 0.5
        finally:
            doc.close()
