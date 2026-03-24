"""Tests for pdf_reader.core.table — table extraction & Markdown conversion."""

from __future__ import annotations

import pytest

from pdf_reader.core.table import (
    ExtractedTable,
    _clean_cell,
    _process_table_data,
    extract_tables_from_page,
)


# ── ExtractedTable.is_valid ───────────────────────────────────


class TestExtractedTableValidity:
    def test_valid_table(self):
        table = ExtractedTable(
            rows=[["Header1", "Header2"], ["A", "B"], ["C", "D"]],
        )
        assert table.is_valid is True

    def test_empty_table_invalid(self):
        table = ExtractedTable(rows=[])
        assert table.is_valid is False

    def test_single_row_invalid(self):
        table = ExtractedTable(rows=[["Only header"]])
        assert table.is_valid is False

    def test_mostly_empty_invalid(self):
        table = ExtractedTable(
            rows=[["", "", ""], ["", "", ""], ["", "", ""]],
        )
        assert table.is_valid is False

    def test_some_content_valid(self):
        table = ExtractedTable(
            rows=[["H1", "H2"], ["A", ""]],
        )
        assert table.is_valid is True


# ── ExtractedTable.to_markdown ────────────────────────────────


class TestExtractedTableToMarkdown:
    def test_basic_table(self):
        table = ExtractedTable(
            rows=[["Name", "Age"], ["Alice", "30"], ["Bob", "25"]],
        )
        md = table.to_markdown()
        assert "Name" in md
        assert "Alice" in md
        assert "|" in md
        lines = md.strip().split("\n")
        assert len(lines) == 4  # header + separator + 2 data rows

    def test_empty_rows(self):
        table = ExtractedTable(rows=[])
        assert table.to_markdown() == ""

    def test_uneven_columns_padded(self):
        table = ExtractedTable(
            rows=[["A", "B", "C"], ["1", "2"]],
        )
        md = table.to_markdown()
        # Should have 3 columns in all rows
        for line in md.strip().split("\n"):
            assert line.count("|") == 4  # | col1 | col2 | col3 |

    def test_pipe_in_cell_escaped(self):
        table = ExtractedTable(
            rows=[["Header"], ["val|ue"]],
        )
        md = table.to_markdown()
        assert "\\|" in md


# ── _clean_cell ───────────────────────────────────────────────


class TestCleanCell:
    def test_empty_cell(self):
        assert _clean_cell("") == ""

    def test_pipe_escaped(self):
        assert _clean_cell("a|b") == "a\\|b"

    def test_whitespace_collapsed(self):
        assert _clean_cell("  hello   world  ") == "hello world"

    def test_none_input(self):
        assert _clean_cell("") == ""


# ── _process_table_data ───────────────────────────────────────


class TestProcessTableData:
    def test_normal_data(self):
        rows = _process_table_data([["A", "B"], ["C", "D"]])
        assert rows == [["A", "B"], ["C", "D"]]

    def test_none_cells_replaced(self):
        rows = _process_table_data([["A", None], [None, "D"]])
        assert rows == [["A", ""], ["", "D"]]

    def test_none_row_skipped(self):
        rows = _process_table_data([["A"], None, ["B"]])
        assert len(rows) == 2

    def test_empty_input(self):
        assert _process_table_data([]) == []
        assert _process_table_data(None) == []

    def test_multiline_cell_flattened(self):
        rows = _process_table_data([["line1\nline2"]])
        assert rows == [["line1 line2"]]


# ── Integration: extract_tables_from_page ─────────────────────


class TestExtractTablesFromPage:
    def test_scanned_pdf_yields_no_tables(self, chinese_pdf_path):
        """Scanned (image-only) PDF has no table structures pdfplumber can detect."""
        tables = extract_tables_from_page(str(chinese_pdf_path), 0)
        assert isinstance(tables, list)
        # pdfplumber cannot detect tables in pure images — expect empty list
        assert len(tables) == 0, (
            f"Expected no tables from scanned PDF, got {len(tables)}"
        )

    def test_out_of_range_page(self, chinese_pdf_path):
        tables = extract_tables_from_page(str(chinese_pdf_path), 9999)
        assert tables == []

    def test_table_pdf_extraction(self, table_pdf_path):
        """Generated table PDF should produce extractable content or at least not crash."""
        tables = extract_tables_from_page(str(table_pdf_path), 0)
        assert isinstance(tables, list)
        # Even if pdfplumber doesn't find formal tables in the generated PDF
        # (since they're just aligned text), the function should not crash
        for t in tables:
            assert isinstance(t, ExtractedTable)
            if t.is_valid:
                md = t.to_markdown()
                assert "|" in md
