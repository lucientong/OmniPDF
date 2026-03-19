"""Table extraction module using pdfplumber.

Extracts tables from PDF pages and converts them to Markdown format.
Handles edge cases like merged cells, empty cells, and nested tables.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import pdfplumber

logger = logging.getLogger(__name__)


@dataclass
class ExtractedTable:
    """A table extracted from a PDF page."""

    rows: list[list[str]] = field(default_factory=list)
    bbox: tuple[float, float, float, float] = (0, 0, 0, 0)
    page_number: int = 0

    @property
    def is_valid(self) -> bool:
        """Check if the table has meaningful content."""
        if not self.rows or len(self.rows) < 2:
            return False
        # Check if table has at least some non-empty cells
        non_empty = sum(
            1 for row in self.rows for cell in row if cell and cell.strip()
        )
        total = sum(len(row) for row in self.rows)
        return total > 0 and non_empty / total > 0.1

    def to_markdown(self) -> str:
        """Convert the table to Markdown format."""
        if not self.rows:
            return ""

        # Normalize column count (pad shorter rows)
        max_cols = max(len(row) for row in self.rows)
        normalized_rows = [
            row + [""] * (max_cols - len(row)) for row in self.rows
        ]

        # Clean cell content
        cleaned_rows = [
            [_clean_cell(cell) for cell in row] for row in normalized_rows
        ]

        # Calculate column widths for alignment
        col_widths = [3] * max_cols  # Minimum width of 3
        for row in cleaned_rows:
            for i, cell in enumerate(row):
                col_widths[i] = max(col_widths[i], len(cell))

        # Build Markdown table
        lines: list[str] = []

        # Header row (first row)
        header = "| " + " | ".join(
            cell.ljust(col_widths[i]) for i, cell in enumerate(cleaned_rows[0])
        ) + " |"
        lines.append(header)

        # Separator row
        separator = "| " + " | ".join(
            "-" * col_widths[i] for i in range(max_cols)
        ) + " |"
        lines.append(separator)

        # Data rows
        for row in cleaned_rows[1:]:
            data_row = "| " + " | ".join(
                cell.ljust(col_widths[i]) for i, cell in enumerate(row)
            ) + " |"
            lines.append(data_row)

        return "\n".join(lines)


def extract_tables_from_page(
    pdf_path: str,
    page_number: int,
) -> list[ExtractedTable]:
    """Extract all tables from a specific PDF page.

    Args:
        pdf_path: Path to the PDF file.
        page_number: 0-based page index.

    Returns:
        List of ExtractedTable objects found on the page.
    """
    tables: list[ExtractedTable] = []

    try:
        with pdfplumber.open(pdf_path) as pdf:
            if page_number >= len(pdf.pages):
                logger.warning(
                    "Page %d out of range (total: %d)", page_number, len(pdf.pages)
                )
                return tables

            page = pdf.pages[page_number]

            # Extract tables with settings optimized for various table styles
            found_tables = page.extract_tables(
                table_settings={
                    "vertical_strategy": "lines_strict",
                    "horizontal_strategy": "lines_strict",
                    "snap_tolerance": 5,
                    "join_tolerance": 5,
                }
            )

            if not found_tables:
                # Retry with more lenient settings
                found_tables = page.extract_tables(
                    table_settings={
                        "vertical_strategy": "text",
                        "horizontal_strategy": "text",
                        "snap_tolerance": 8,
                        "join_tolerance": 8,
                    }
                )

            for table_data in found_tables or []:
                rows = _process_table_data(table_data)
                if rows:
                    extracted = ExtractedTable(
                        rows=rows,
                        page_number=page_number,
                    )
                    if extracted.is_valid:
                        tables.append(extracted)

            # Also get table bounding boxes for context
            table_areas = page.find_tables()
            for i, area in enumerate(table_areas):
                if i < len(tables):
                    tables[i].bbox = area.bbox

    except Exception as e:
        logger.warning("Failed to extract tables from page %d: %s", page_number, e)

    return tables


def get_table_regions(
    pdf_path: str,
    page_number: int,
) -> list[tuple[float, float, float, float]]:
    """Get bounding boxes of table regions on a page.

    Useful for excluding table areas from regular text extraction
    to avoid duplicate content.

    Args:
        pdf_path: Path to the PDF file.
        page_number: 0-based page index.

    Returns:
        List of bounding boxes (x0, y0, x1, y1) for table regions.
    """
    try:
        with pdfplumber.open(pdf_path) as pdf:
            if page_number >= len(pdf.pages):
                return []

            page = pdf.pages[page_number]
            table_areas = page.find_tables()
            return [area.bbox for area in table_areas]

    except Exception as e:
        logger.warning("Failed to find table regions on page %d: %s", page_number, e)
        return []


def _process_table_data(table_data: list[list]) -> list[list[str]]:
    """Process raw table data from pdfplumber.

    Handles None cells, multiline cells, and cleanup.

    Args:
        table_data: Raw table data from pdfplumber.

    Returns:
        Cleaned list of rows, each containing string cells.
    """
    if not table_data:
        return []

    rows: list[list[str]] = []
    for row in table_data:
        if row is None:
            continue
        cleaned_row = []
        for cell in row:
            if cell is None:
                cleaned_row.append("")
            else:
                # Clean up multiline cells
                cell_text = str(cell).strip()
                cell_text = cell_text.replace("\n", " ")
                cleaned_row.append(cell_text)
        rows.append(cleaned_row)

    return rows


def _clean_cell(cell: str) -> str:
    """Clean a table cell for Markdown output.

    Escapes pipe characters and removes excess whitespace.
    """
    if not cell:
        return ""
    # Escape pipe characters (used as Markdown table delimiter)
    cleaned = cell.replace("|", "\\|")
    # Collapse whitespace
    cleaned = " ".join(cleaned.split())
    return cleaned
