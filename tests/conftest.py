"""Shared pytest fixtures for OmniPDF test suite."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import fitz  # PyMuPDF
import pytest

from pdf_reader.core.pipeline import PDFPipeline

# ── Fixture paths ──────────────────────────────────────────────

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    """Path to the test fixtures directory."""
    return FIXTURES_DIR


@pytest.fixture(scope="session")
def chinese_pdf_path(fixtures_dir: Path) -> Path:
    """Path to the Chinese test PDF (产品列表查询.pdf).

    Note: This is a scanned (image-only) PDF and requires an OCR engine.
    """
    path = fixtures_dir / "产品列表查询.pdf"
    if not path.exists():
        pytest.skip(f"Test fixture not found: {path}")
    return path


@pytest.fixture(scope="session")
def english_pdf_path(fixtures_dir: Path) -> Path:
    """Path to the English test PDF (sync_drop_shipping_orders.pdf).

    Note: This is a scanned (image-only) PDF and requires an OCR engine.
    """
    path = fixtures_dir / "sync_drop_shipping_orders.pdf"
    if not path.exists():
        pytest.skip(f"Test fixture not found: {path}")
    return path


@pytest.fixture(scope="session")
def iaas_pdf_path(fixtures_dir: Path) -> Path:
    """Path to the IAAS test PDF (计算IAAS母机介绍.pdf).

    Note: This is a scanned (image-only) PDF with 4 pages, requires OCR.
    """
    path = fixtures_dir / "计算IAAS母机介绍.pdf"
    if not path.exists():
        pytest.skip(f"Test fixture not found: {path}")
    return path


# ── Programmatically generated PDFs with embedded text layer ──


def _create_text_pdf(path: str) -> str:
    """Create a simple English text PDF with headings, paragraphs, and lists.

    Returns the path to the generated PDF.
    """
    doc = fitz.open()

    # ── Page 1: Title, headings, paragraphs ──
    page = doc.new_page(width=612, height=792)  # US Letter

    # Document title — big font
    page.insert_text(
        fitz.Point(72, 72),
        "Project Overview Report",
        fontsize=24,
        fontname="helv",
    )

    # Section heading
    page.insert_text(
        fitz.Point(72, 120),
        "Introduction",
        fontsize=18,
        fontname="helv",
    )

    # Body paragraph
    body_text = (
        "This document provides a comprehensive overview of the project. "
        "The system is designed to process PDF documents efficiently using "
        "multiple extraction strategies including text layer analysis and OCR. "
        "Performance benchmarks show significant improvements over baseline."
    )
    rect = fitz.Rect(72, 145, 540, 280)
    page.insert_textbox(rect, body_text, fontsize=11, fontname="helv")

    # Another heading
    page.insert_text(
        fitz.Point(72, 300),
        "Key Features",
        fontsize=16,
        fontname="helv",
    )

    # Bullet list items (rendered as plain text with bullet chars)
    bullets = [
        "• Automatic page type detection (text, scanned, mixed)",
        "• Intelligent watermark removal",
        "• Multi-language OCR support with PaddleOCR and Tesseract",
        "• Table extraction and Markdown formatting",
    ]
    y = 330
    for bullet in bullets:
        page.insert_text(fitz.Point(90, y), bullet, fontsize=11, fontname="helv")
        y += 20

    # ── Page 2: More content ──
    page2 = doc.new_page(width=612, height=792)

    page2.insert_text(
        fitz.Point(72, 72),
        "Technical Architecture",
        fontsize=18,
        fontname="helv",
    )

    arch_text = (
        "The pipeline follows a modular design pattern. Each PDF page goes "
        "through detection, extraction, watermark filtering, and formatting. "
        "Results are assembled into a structured Markdown document with proper "
        "heading hierarchy and table formatting."
    )
    rect2 = fitz.Rect(72, 100, 540, 220)
    page2.insert_textbox(rect2, arch_text, fontsize=11, fontname="helv")

    page2.insert_text(
        fitz.Point(72, 250),
        "Conclusion",
        fontsize=16,
        fontname="helv",
    )

    conclusion = (
        "The OmniPDF system delivers reliable PDF parsing with support for "
        "both text-based and scanned documents. Future improvements will include "
        "enhanced layout analysis and formula recognition."
    )
    rect3 = fitz.Rect(72, 275, 540, 380)
    page2.insert_textbox(rect3, conclusion, fontsize=11, fontname="helv")

    # Set metadata
    doc.set_metadata({
        "title": "Project Overview Report",
        "author": "Test Suite",
    })

    doc.save(path)
    doc.close()
    return path


def _create_chinese_text_pdf(path: str) -> str:
    """Create a Chinese text PDF with headings and paragraphs.

    Uses the CJK-capable font bundled with PyMuPDF.
    Returns the path to the generated PDF.
    """
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4

    # Title
    page.insert_text(
        fitz.Point(72, 72),
        "产品需求文档",
        fontsize=22,
        fontname="china-s",  # PyMuPDF built-in Simplified Chinese
    )

    # Section heading
    page.insert_text(
        fitz.Point(72, 120),
        "项目背景",
        fontsize=16,
        fontname="china-s",
    )

    # Body paragraph
    body = (
        "本项目旨在开发一款智能PDF解析工具，支持中英文文档的自动识别与转换。"
        "系统采用模块化设计，核心功能包括文本提取、表格识别、水印去除等。"
        "通过深度学习技术实现高精度OCR识别，确保扫描件也能准确转换。"
    )
    rect = fitz.Rect(72, 145, 523, 280)
    page.insert_textbox(rect, body, fontsize=11, fontname="china-s")

    # Another section
    page.insert_text(
        fitz.Point(72, 300),
        "功能需求",
        fontsize=16,
        fontname="china-s",
    )

    features = "支持多种PDF格式的自动检测与解析，包括纯文本、扫描件和混合类型文档。"
    rect2 = fitz.Rect(72, 325, 523, 400)
    page.insert_textbox(rect2, features, fontsize=11, fontname="china-s")

    doc.set_metadata({"title": "产品需求文档", "author": "测试套件"})
    doc.save(path)
    doc.close()
    return path


def _create_table_pdf(path: str) -> str:
    """Create a PDF containing a simple table-like structure.

    Returns the path to the generated PDF.
    """
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)

    page.insert_text(
        fitz.Point(72, 60),
        "Sales Report",
        fontsize=20,
        fontname="helv",
    )

    # Draw a simple table using text placement
    # Headers
    headers = ["Product", "Q1 Sales", "Q2 Sales", "Total"]
    col_x = [90, 200, 310, 420]
    y = 110

    for i, h in enumerate(headers):
        page.insert_text(fitz.Point(col_x[i], y), h, fontsize=12, fontname="helv")

    # Separator line
    y += 5
    page.draw_line(fitz.Point(85, y), fitz.Point(500, y))

    # Data rows
    data = [
        ["Widget A", "1,200", "1,500", "2,700"],
        ["Widget B", "800", "950", "1,750"],
        ["Widget C", "2,000", "2,300", "4,300"],
    ]
    for row in data:
        y += 20
        for i, val in enumerate(row):
            page.insert_text(fitz.Point(col_x[i], y), val, fontsize=11, fontname="helv")

    doc.save(path)
    doc.close()
    return path


@pytest.fixture(scope="session")
def text_pdf_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Path to a programmatically generated English text PDF.

    This PDF has embedded text (not scanned), so it works without OCR.
    Contains: title, headings, paragraphs, bullet lists across 2 pages.
    """
    path = tmp_path_factory.mktemp("fixtures") / "text_sample.pdf"
    _create_text_pdf(str(path))
    return path


@pytest.fixture(scope="session")
def chinese_text_pdf_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Path to a programmatically generated Chinese text PDF.

    This PDF has embedded text (not scanned), so it works without OCR.
    Contains: Chinese title, headings, and paragraphs.
    """
    path = tmp_path_factory.mktemp("fixtures") / "chinese_text_sample.pdf"
    _create_chinese_text_pdf(str(path))
    return path


@pytest.fixture(scope="session")
def table_pdf_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Path to a programmatically generated PDF with table-like content.

    Contains column-aligned text that resembles a sales report table.
    """
    path = tmp_path_factory.mktemp("fixtures") / "table_sample.pdf"
    _create_table_pdf(str(path))
    return path


# ── Pipeline ───────────────────────────────────────────────────


@pytest.fixture(scope="session")
def pipeline() -> PDFPipeline:
    """Shared PDFPipeline instance (session-scoped to reuse OCR engines)."""
    return PDFPipeline()


# ── OCR availability markers ──────────────────────────────────

def _paddle_available() -> bool:
    try:
        from paddleocr import PaddleOCR  # noqa: F401
        return True
    except ImportError:
        return False


def _tesseract_available() -> bool:
    try:
        import pytesseract  # noqa: F401
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


requires_paddle = pytest.mark.skipif(
    not _paddle_available(),
    reason="PaddleOCR not installed",
)

requires_tesseract = pytest.mark.skipif(
    not _tesseract_available(),
    reason="Tesseract not installed or not in PATH",
)

requires_any_ocr = pytest.mark.skipif(
    not _paddle_available() and not _tesseract_available(),
    reason="No OCR engine available",
)

# Expose as a simple boolean for runtime checks within tests
OCR_AVAILABLE = _paddle_available() or _tesseract_available()
