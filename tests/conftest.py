"""Shared pytest fixtures for OmniPDF test suite."""

from __future__ import annotations

import os
from pathlib import Path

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
    """Path to the Chinese test PDF (产品列表查询.pdf)."""
    path = fixtures_dir / "产品列表查询.pdf"
    if not path.exists():
        pytest.skip(f"Test fixture not found: {path}")
    return path


@pytest.fixture(scope="session")
def english_pdf_path(fixtures_dir: Path) -> Path:
    """Path to the English test PDF (sync_drop_shipping_orders.pdf)."""
    path = fixtures_dir / "sync_drop_shipping_orders.pdf"
    if not path.exists():
        pytest.skip(f"Test fixture not found: {path}")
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
