"""PDF Reader MCP Server.

Main entry point for the MCP Server. Registers all tools and starts
the stdio-based server for AI client communication.
"""

from __future__ import annotations

import logging
import sys

from mcp.server.fastmcp import FastMCP

from pdf_reader.tools.get_info import register_get_info_tool
from pdf_reader.tools.parse_pages import register_parse_pages_tool
from pdf_reader.tools.parse_pdf import register_parse_pdf_tool

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    stream=sys.stderr,  # MCP uses stdout for protocol, logs go to stderr
)
logger = logging.getLogger(__name__)

# Create the MCP server instance
mcp = FastMCP(
    "pdf-reader",
    instructions=(
        "AI-powered PDF parsing tool with OCR, watermark removal, "
        "and table extraction. Outputs structured Markdown."
    ),
)

# Register all tools
register_get_info_tool(mcp)
register_parse_pdf_tool(mcp)
register_parse_pages_tool(mcp)


def main() -> None:
    """Start the MCP server."""
    logger.info("Starting PDF Reader MCP Server...")
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
