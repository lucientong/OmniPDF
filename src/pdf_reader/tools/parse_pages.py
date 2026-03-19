"""parse_pdf_pages MCP tool implementation.

Parses a specific page range of a PDF file and returns the content as Markdown.
Designed for large PDFs where processing all pages at once is too slow or
memory-intensive. AI clients can use get_pdf_info to determine total pages,
then call this tool in batches.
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


def register_parse_pages_tool(mcp: FastMCP) -> None:
    """Register the parse_pdf_pages tool with the MCP server."""

    @mcp.tool(
        name="parse_pdf_pages",
        description=(
            "Parse specific pages of a PDF file and return content as Markdown. "
            "Use this for large PDFs to process in batches. "
            "Page numbers are 1-based and inclusive. "
            "Example: start_page=1, end_page=5 processes pages 1 through 5. "
            "Tip: Call get_pdf_info first to check total pages and page types."
        ),
    )
    def parse_pdf_pages(
        pdf_path: str,
        start_page: int,
        end_page: int,
        ocr_engine: str | None = None,
        remove_watermark: bool = True,
        password: str | None = None,
    ) -> str:
        """Parse specific page range of a PDF.

        Args:
            pdf_path: Absolute path to the PDF file.
            start_page: Starting page number (1-based, inclusive).
            end_page: Ending page number (1-based, inclusive).
            ocr_engine: Force a specific OCR engine ("paddle" or "tesseract").
                        If not specified, automatically selects based on content language.
            remove_watermark: Whether to detect and remove watermarks. Default: True.
            password: Password for encrypted PDFs (optional).

        Returns:
            Markdown-formatted content of the specified pages.
        """
        # Validate page range
        if start_page < 1:
            return "**Error:** start_page must be >= 1."
        if end_page < start_page:
            return "**Error:** end_page must be >= start_page."

        try:
            pipeline = _get_pipeline()
            options = ParseOptions(
                ocr_engine=ocr_engine,
                remove_watermark=remove_watermark,
                password=password,
                pages=(start_page, end_page),
            )
            result = pipeline.parse(pdf_path, options=options)

            if not result.strip():
                return (
                    f"*[No content could be extracted from pages "
                    f"{start_page}-{end_page}.]*"
                )

            return result

        except FileNotFoundError as e:
            return f"**Error:** {e}"
        except PermissionError as e:
            return f"**Error:** {e}"
        except RuntimeError as e:
            return f"**Error:** {e}"
        except Exception as e:
            logger.exception("Error parsing PDF pages: %s", e)
            return f"**Error:** Failed to parse PDF pages: {e}"
