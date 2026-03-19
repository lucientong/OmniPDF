"""parse_pdf MCP tool implementation.

Parses an entire PDF file and returns the content as Markdown.
Supports text-based PDFs, scanned PDFs (via OCR), watermark removal,
and table extraction.
"""

from __future__ import annotations

import logging

from mcp.server.fastmcp import FastMCP

from pdf_reader.core.pipeline import PDFPipeline, ParseOptions

logger = logging.getLogger(__name__)

# Shared pipeline instance (lazy singleton)
_pipeline: PDFPipeline | None = None


def _get_pipeline() -> PDFPipeline:
    global _pipeline
    if _pipeline is None:
        _pipeline = PDFPipeline()
    return _pipeline


def register_parse_pdf_tool(mcp: FastMCP) -> None:
    """Register the parse_pdf tool with the MCP server."""

    @mcp.tool(
        name="parse_pdf",
        description=(
            "Parse an entire PDF file and return its content as Markdown. "
            "Automatically detects page types (text/scanned/mixed) and applies "
            "the appropriate extraction strategy. For scanned pages, uses OCR "
            "with automatic language detection (Chinese/English). "
            "Supports watermark removal and table extraction. "
            "For large PDFs (>20 pages), consider using parse_pdf_pages "
            "to process in batches."
        ),
    )
    def parse_pdf(
        pdf_path: str,
        ocr_engine: str | None = None,
        remove_watermark: bool = True,
        password: str | None = None,
    ) -> str:
        """Parse entire PDF and return Markdown content.

        Args:
            pdf_path: Absolute path to the PDF file.
            ocr_engine: Force a specific OCR engine ("paddle" or "tesseract").
                        If not specified, automatically selects based on content language.
            remove_watermark: Whether to detect and remove watermarks. Default: True.
            password: Password for encrypted PDFs (optional).

        Returns:
            Markdown-formatted content of the PDF.
        """
        try:
            pipeline = _get_pipeline()
            options = ParseOptions(
                ocr_engine=ocr_engine,
                remove_watermark=remove_watermark,
                password=password,
            )
            result = pipeline.parse(pdf_path, options=options)

            if not result.strip():
                return "*[No content could be extracted from this PDF.]*"

            return result

        except FileNotFoundError as e:
            return f"**Error:** {e}"
        except PermissionError as e:
            return f"**Error:** {e}"
        except RuntimeError as e:
            return f"**Error:** {e}"
        except Exception as e:
            logger.exception("Error parsing PDF: %s", e)
            return f"**Error:** Failed to parse PDF: {e}"
