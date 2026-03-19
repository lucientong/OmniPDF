"""PDF parsing pipeline.

Orchestrates the complete PDF parsing workflow:
PDF input -> Type detection -> Text extraction / OCR -> Watermark filtering
-> Table extraction -> Markdown formatting -> Output.

This is the central coordination module that ties all core components together.
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field

import fitz  # PyMuPDF

from pdf_reader.core.detector import PageInfo, PageType, detect_document, detect_page_type
from pdf_reader.core.extractor import extract_page_content
from pdf_reader.core.ocr import OCRDispatcher
from pdf_reader.core.table import extract_tables_from_page
from pdf_reader.core.watermark import (
    WatermarkInfo,
    detect_text_watermark,
    filter_watermark_text,
    find_repeated_texts,
    reduce_image_watermark,
)
from pdf_reader.utils.image import preprocess_for_ocr, render_page_to_image
from pdf_reader.utils.markdown import (
    MarkdownDocument,
    MarkdownSection,
    format_ocr_text,
    format_page_content,
    format_table_markdown,
)

logger = logging.getLogger(__name__)


@dataclass
class ParseOptions:
    """Configuration options for PDF parsing."""

    ocr_engine: str | None = None  # Force specific OCR engine, None = auto
    remove_watermark: bool = True  # Enable watermark detection and removal
    password: str | None = None  # PDF password for encrypted files
    extract_tables: bool = True  # Enable table extraction
    pages: tuple[int, int] | None = None  # Page range (start, end), 1-based inclusive
    dpi: int = 300  # DPI for page rendering
    ocr_timeout: float = 30.0  # Timeout per page for OCR (seconds)


@dataclass
class PDFInfo:
    """Metadata and analysis of a PDF document."""

    file_path: str
    file_size: int  # bytes
    total_pages: int
    is_encrypted: bool
    title: str = ""
    author: str = ""
    subject: str = ""
    creator: str = ""
    creation_date: str = ""
    modification_date: str = ""
    pages_info: list[PageInfo] = field(default_factory=list)
    has_watermark: bool = False
    watermark_texts: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Convert to a dictionary for JSON serialization."""
        page_types_summary = {"text": 0, "scanned": 0, "mixed": 0}
        for p in self.pages_info:
            page_types_summary[p.page_type.value] += 1

        return {
            "file_path": self.file_path,
            "file_size_bytes": self.file_size,
            "file_size_human": _format_file_size(self.file_size),
            "total_pages": self.total_pages,
            "is_encrypted": self.is_encrypted,
            "metadata": {
                "title": self.title,
                "author": self.author,
                "subject": self.subject,
                "creator": self.creator,
                "creation_date": self.creation_date,
                "modification_date": self.modification_date,
            },
            "page_types": page_types_summary,
            "pages_detail": [
                {
                    "page": p.page_number + 1,
                    "type": p.page_type.value,
                    "text_chars": p.text_char_count,
                    "images": p.image_count,
                    "image_area_ratio": round(p.image_area_ratio, 2),
                }
                for p in self.pages_info
            ],
            "has_watermark": self.has_watermark,
            "watermark_texts": self.watermark_texts,
        }


class PDFPipeline:
    """Main PDF parsing pipeline.

    Coordinates all parsing steps and manages the OCR dispatcher
    lifecycle for engine reuse across pages.
    """

    def __init__(self) -> None:
        self._ocr_dispatcher = OCRDispatcher()

    def get_info(
        self,
        pdf_path: str,
        password: str | None = None,
    ) -> PDFInfo:
        """Get PDF metadata and page analysis.

        Args:
            pdf_path: Path to the PDF file.
            password: Password for encrypted PDFs.

        Returns:
            PDFInfo with metadata and per-page analysis.
        """
        pdf_path = os.path.abspath(pdf_path)

        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")

        file_size = os.path.getsize(pdf_path)

        doc = fitz.open(pdf_path)
        try:
            if doc.is_encrypted:
                if password:
                    if not doc.authenticate(password):
                        raise PermissionError("Invalid PDF password.")
                else:
                    raise PermissionError(
                        "PDF is encrypted. Please provide a password."
                    )

            # Detect page types
            pages_info = detect_document(doc)

            # Check for watermarks
            known_watermarks = find_repeated_texts(doc)
            has_watermark = len(known_watermarks) > 0

            # Get metadata
            metadata = doc.metadata or {}

            return PDFInfo(
                file_path=pdf_path,
                file_size=file_size,
                total_pages=len(doc),
                is_encrypted=doc.is_encrypted,
                title=metadata.get("title", "") or "",
                author=metadata.get("author", "") or "",
                subject=metadata.get("subject", "") or "",
                creator=metadata.get("creator", "") or "",
                creation_date=metadata.get("creationDate", "") or "",
                modification_date=metadata.get("modDate", "") or "",
                pages_info=pages_info,
                has_watermark=has_watermark,
                watermark_texts=list(known_watermarks),
            )
        finally:
            doc.close()

    def parse(
        self,
        pdf_path: str,
        options: ParseOptions | None = None,
    ) -> str:
        """Parse a PDF and return Markdown content.

        This is the main entry point for PDF parsing. It orchestrates:
        1. Opening the PDF and detecting page types
        2. Extracting text from text-based pages
        3. Running OCR on scanned/image pages
        4. Detecting and filtering watermarks
        5. Extracting tables
        6. Formatting everything as Markdown

        Args:
            pdf_path: Path to the PDF file.
            options: Parsing configuration options.

        Returns:
            Markdown-formatted string of the PDF content.
        """
        if options is None:
            options = ParseOptions()

        pdf_path = os.path.abspath(pdf_path)

        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")

        doc = fitz.open(pdf_path)
        try:
            # Handle encrypted PDFs
            if doc.is_encrypted:
                if options.password:
                    if not doc.authenticate(options.password):
                        raise PermissionError("Invalid PDF password.")
                else:
                    raise PermissionError(
                        "PDF is encrypted. Please provide a password."
                    )

            total_pages = len(doc)

            # Determine page range
            start_page, end_page = self._resolve_page_range(
                options.pages, total_pages
            )

            logger.info(
                "Parsing PDF: %s (pages %d-%d of %d)",
                pdf_path,
                start_page + 1,
                end_page + 1,
                total_pages,
            )

            # Pre-scan for watermarks if enabled
            known_watermarks: set[str] = set()
            if options.remove_watermark:
                known_watermarks = find_repeated_texts(doc)
                if known_watermarks:
                    logger.info(
                        "Detected potential watermarks: %s",
                        known_watermarks,
                    )

            # Process pages
            markdown_doc = MarkdownDocument()

            # Try to get document title from metadata
            metadata = doc.metadata or {}
            doc_title = metadata.get("title", "") or ""
            if doc_title:
                markdown_doc.title = doc_title

            for page_idx in range(start_page, end_page + 1):
                page = doc[page_idx]
                page_start = time.time()

                sections = self._process_page(
                    page=page,
                    page_idx=page_idx,
                    pdf_path=pdf_path,
                    options=options,
                    known_watermarks=known_watermarks,
                )

                markdown_doc.sections.extend(sections)

                elapsed = time.time() - page_start
                logger.debug("Page %d processed in %.1fs", page_idx + 1, elapsed)

            return markdown_doc.to_string()

        finally:
            doc.close()

    def _process_page(
        self,
        page: fitz.Page,
        page_idx: int,
        pdf_path: str,
        options: ParseOptions,
        known_watermarks: set[str],
    ) -> list[MarkdownSection]:
        """Process a single PDF page through the pipeline.

        Args:
            page: PyMuPDF page object.
            page_idx: 0-based page index.
            pdf_path: Path to PDF (needed for pdfplumber table extraction).
            options: Parsing options.
            known_watermarks: Known watermark texts for filtering.

        Returns:
            List of MarkdownSection objects for this page.
        """
        sections: list[MarkdownSection] = []

        # Step 1: Detect page type
        page_info = detect_page_type(page)
        logger.debug(
            "Page %d type: %s (chars=%d, images=%d)",
            page_idx + 1,
            page_info.page_type.value,
            page_info.text_char_count,
            page_info.image_count,
        )

        # Step 2: Extract content based on page type
        if page_info.page_type == PageType.TEXT:
            sections.extend(
                self._extract_text_page(page, page_idx, options, known_watermarks)
            )
        elif page_info.page_type == PageType.SCANNED:
            sections.extend(
                self._extract_scanned_page(page, page_idx, options, known_watermarks)
            )
        elif page_info.page_type == PageType.MIXED:
            # For mixed pages: extract text layer + OCR the image regions
            sections.extend(
                self._extract_text_page(page, page_idx, options, known_watermarks)
            )
            # Also run OCR to catch text in images
            ocr_sections = self._extract_scanned_page(
                page, page_idx, options, known_watermarks
            )
            # Only add OCR results if they contain substantial new content
            existing_text = " ".join(s.content for s in sections)
            for s in ocr_sections:
                if s.content.strip() and s.content.strip() not in existing_text:
                    sections.append(s)

        # Step 3: Extract tables
        if options.extract_tables:
            table_sections = self._extract_tables(pdf_path, page_idx)
            sections.extend(table_sections)

        return sections

    def _extract_text_page(
        self,
        page: fitz.Page,
        page_idx: int,
        options: ParseOptions,
        known_watermarks: set[str],
    ) -> list[MarkdownSection]:
        """Extract text from a text-based page."""
        # Get structured content
        page_content = extract_page_content(page)

        # Detect and handle watermarks
        if options.remove_watermark and known_watermarks:
            watermark_info = detect_text_watermark(
                page,
                median_font_size=page_content.median_font_size,
                known_watermarks=known_watermarks,
            )
            if watermark_info.has_text_watermark:
                logger.debug(
                    "Page %d: filtering text watermarks", page_idx + 1
                )

        # Convert to Markdown
        sections = format_page_content(page_content, page_number=page_idx)

        # Filter watermark text from content
        if options.remove_watermark and known_watermarks:
            for section in sections:
                section.content = filter_watermark_text(
                    section.content, known_watermarks
                )

        # Remove empty sections after filtering
        sections = [s for s in sections if s.content.strip()]

        return sections

    def _extract_scanned_page(
        self,
        page: fitz.Page,
        page_idx: int,
        options: ParseOptions,
        known_watermarks: set[str],
    ) -> list[MarkdownSection]:
        """Extract text from a scanned page using OCR."""
        try:
            # Render page to image
            image = render_page_to_image(page, dpi=options.dpi)

            # Preprocess image
            processed_image = preprocess_for_ocr(image, denoise=True)

            # Reduce image watermark if enabled
            if options.remove_watermark:
                ocr_image = reduce_image_watermark(processed_image)
            else:
                ocr_image = processed_image

            # Detect language from a sample region
            languages = self._ocr_dispatcher.detect_language_from_sample(image)

            # Run OCR
            result = self._ocr_dispatcher.recognize(
                ocr_image,
                languages=languages,
                preferred_engine=options.ocr_engine,
            )

            if not result.text.strip():
                logger.debug("Page %d: OCR returned empty result", page_idx + 1)
                return []

            # Filter watermarks from OCR text
            text = result.text
            if options.remove_watermark and known_watermarks:
                text = filter_watermark_text(text, known_watermarks)

            # Convert to Markdown
            sections = format_ocr_text(text, page_number=page_idx)
            return sections

        except RuntimeError as e:
            logger.error("OCR failed on page %d: %s", page_idx + 1, e)
            return [
                MarkdownSection(
                    content=f"*[OCR failed on this page: {e}]*",
                    section_type="text",
                    page_number=page_idx,
                )
            ]

    def _extract_tables(
        self,
        pdf_path: str,
        page_idx: int,
    ) -> list[MarkdownSection]:
        """Extract tables from a page."""
        try:
            tables = extract_tables_from_page(pdf_path, page_idx)
            sections: list[MarkdownSection] = []

            for table in tables:
                md = table.to_markdown()
                if md:
                    sections.append(
                        format_table_markdown(md, page_number=page_idx)
                    )

            return sections
        except Exception as e:
            logger.warning(
                "Table extraction failed on page %d: %s", page_idx + 1, e
            )
            return []

    @staticmethod
    def _resolve_page_range(
        pages: tuple[int, int] | None,
        total_pages: int,
    ) -> tuple[int, int]:
        """Resolve page range from 1-based user input to 0-based indices.

        Args:
            pages: User-specified (start, end) 1-based inclusive, or None.
            total_pages: Total number of pages in the document.

        Returns:
            Tuple of (start, end) 0-based inclusive indices.
        """
        if pages is None:
            return 0, total_pages - 1

        start, end = pages
        # Convert to 0-based
        start = max(0, start - 1)
        end = min(total_pages - 1, end - 1)

        if start > end:
            start, end = end, start

        return start, end


def _format_file_size(size_bytes: int) -> str:
    """Format file size in human-readable form."""
    for unit in ["B", "KB", "MB", "GB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"
