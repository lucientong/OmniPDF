"""get_pdf_info MCP tool implementation.

Returns PDF metadata and page-by-page analysis including:
- File info (size, page count, encryption status)
- Document metadata (title, author, dates)
- Per-page type classification (text/scanned/mixed)
- Watermark detection results
"""

from __future__ import annotations

import json
import logging

from mcp.server.fastmcp import FastMCP

from pdf_reader.core.pipeline import PDFPipeline

logger = logging.getLogger(__name__)

# Shared pipeline instance (lazy singleton)
_pipeline: PDFPipeline | None = None


def _get_pipeline() -> PDFPipeline:
    global _pipeline
    if _pipeline is None:
        _pipeline = PDFPipeline()
    return _pipeline


def register_get_info_tool(mcp: FastMCP) -> None:
    """Register the get_pdf_info tool with the MCP server."""

    @mcp.tool(
        name="get_pdf_info",
        description=(
            "Get PDF file metadata and page analysis. "
            "Returns file info (size, page count), document metadata "
            "(title, author), per-page type classification "
            "(text/scanned/mixed), and watermark detection results. "
            "Use this to understand a PDF before parsing it."
        ),
    )
    def get_pdf_info(
        pdf_path: str,
        password: str | None = None,
    ) -> str:
        """Get PDF metadata and page analysis.

        Args:
            pdf_path: Absolute path to the PDF file.
            password: Password for encrypted PDFs (optional).

        Returns:
            JSON string with PDF metadata and analysis.
        """
        try:
            pipeline = _get_pipeline()
            info = pipeline.get_info(pdf_path, password=password)
            return json.dumps(info.to_dict(), ensure_ascii=False, indent=2)
        except FileNotFoundError as e:
            return json.dumps({"error": str(e)}, ensure_ascii=False)
        except PermissionError as e:
            return json.dumps({"error": str(e)}, ensure_ascii=False)
        except Exception as e:
            logger.exception("Error getting PDF info: %s", e)
            return json.dumps(
                {"error": f"Failed to analyze PDF: {e}"},
                ensure_ascii=False,
            )
