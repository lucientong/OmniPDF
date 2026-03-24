"""Tests for pdf_reader.cli — CLI argument parsing and subcommands."""

from __future__ import annotations

import json
import os
import tempfile

import pytest

from pdf_reader.cli import (
    _parse_pages_arg,
    _strip_markdown,
    cmd_batch,
    cmd_info,
    cmd_parse,
    create_parser,
    format_output,
)


# ── Argument parser ───────────────────────────────────────────


class TestCreateParser:
    def test_parse_subcommand(self):
        parser = create_parser()
        args = parser.parse_args(["parse", "test.pdf"])
        assert args.command == "parse"
        assert args.pdf_path == "test.pdf"
        assert args.format == "markdown"

    def test_parse_with_options(self):
        parser = create_parser()
        args = parser.parse_args([
            "parse", "test.pdf",
            "-f", "json",
            "-o", "out.json",
            "--pages", "1-5",
            "--engine", "paddle",
            "--no-watermark",
            "--password", "secret",
        ])
        assert args.format == "json"
        assert args.output == "out.json"
        assert args.pages == "1-5"
        assert args.engine == "paddle"
        assert args.no_watermark is True
        assert args.password == "secret"

    def test_info_subcommand(self):
        parser = create_parser()
        args = parser.parse_args(["info", "test.pdf"])
        assert args.command == "info"
        assert args.pdf_path == "test.pdf"

    def test_batch_subcommand(self):
        parser = create_parser()
        args = parser.parse_args(["batch", "/tmp/pdfs", "-r", "--output-dir", "/tmp/out"])
        assert args.command == "batch"
        assert args.directory == "/tmp/pdfs"
        assert args.recursive is True
        assert args.output_dir == "/tmp/out"

    def test_no_command(self):
        parser = create_parser()
        args = parser.parse_args([])
        assert args.command is None

    def test_version_flag(self):
        parser = create_parser()
        with pytest.raises(SystemExit) as exc_info:
            parser.parse_args(["--version"])
        assert exc_info.value.code == 0


# ── _parse_pages_arg ──────────────────────────────────────────


class TestParsePagesArg:
    def test_range(self):
        assert _parse_pages_arg("1-5") == (1, 5)

    def test_single_page(self):
        assert _parse_pages_arg("3") == (3, 3)

    def test_inverted_range_swapped(self):
        assert _parse_pages_arg("5-2") == (2, 5)

    def test_whitespace_stripped(self):
        assert _parse_pages_arg("  2-4  ") == (2, 4)

    def test_invalid_format(self):
        import argparse
        with pytest.raises(argparse.ArgumentTypeError):
            _parse_pages_arg("abc")

    def test_zero_page_rejected(self):
        import argparse
        with pytest.raises(argparse.ArgumentTypeError):
            _parse_pages_arg("0-5")


# ── format_output ─────────────────────────────────────────────


class TestFormatOutput:
    def test_markdown_passthrough(self):
        md = "# Title\n\nHello"
        assert format_output(md, "markdown") == md

    def test_json_output(self):
        md = "# Title"
        result = format_output(md, "json", metadata={"total_pages": 5})
        parsed = json.loads(result)
        assert parsed["content"] == md
        assert parsed["metadata"]["total_pages"] == 5

    def test_json_without_metadata(self):
        result = format_output("Hello", "json")
        parsed = json.loads(result)
        assert parsed["content"] == "Hello"
        assert "metadata" not in parsed

    def test_text_strips_markdown(self):
        md = "## Heading\n\n**bold** and *italic*"
        result = format_output(md, "text")
        assert "#" not in result
        assert "**" not in result
        assert "*" not in result or "italic" in result


# ── _strip_markdown ───────────────────────────────────────────


class TestStripMarkdown:
    def test_removes_headings(self):
        assert _strip_markdown("## Title") == "Title"

    def test_removes_bold(self):
        assert _strip_markdown("**bold**") == "bold"

    def test_removes_italic(self):
        assert _strip_markdown("*italic*") == "italic"

    def test_removes_list_markers(self):
        assert _strip_markdown("- item") == "item"

    def test_preserves_plain_text(self):
        assert _strip_markdown("Normal text") == "Normal text"


# ── cmd_parse integration ────────────────────────────────────

from tests.conftest import requires_any_ocr


class TestCmdParse:
    def test_file_not_found(self):
        parser = create_parser()
        args = parser.parse_args(["parse", "/nonexistent/file.pdf"])
        result = cmd_parse(args)
        assert result == 1

    def test_parse_text_pdf_to_stdout(self, text_pdf_path, capsys):
        """Fast test with generated text PDF — no OCR needed."""
        parser = create_parser()
        args = parser.parse_args(["parse", str(text_pdf_path)])
        result = cmd_parse(args)
        assert result == 0
        captured = capsys.readouterr()
        assert len(captured.out) > 100
        assert "project" in captured.out.lower() or "overview" in captured.out.lower()

    def test_parse_text_pdf_json_format(self, text_pdf_path, capsys):
        """JSON output format with generated text PDF."""
        parser = create_parser()
        args = parser.parse_args(["parse", str(text_pdf_path), "-f", "json"])
        result = cmd_parse(args)
        assert result == 0
        captured = capsys.readouterr()
        parsed = json.loads(captured.out)
        assert "content" in parsed
        assert "metadata" in parsed
        assert parsed["metadata"]["total_pages"] == 2

    def test_parse_text_pdf_text_format(self, text_pdf_path, capsys):
        """Text output format (stripped markdown) with generated text PDF."""
        parser = create_parser()
        args = parser.parse_args(["parse", str(text_pdf_path), "-f", "text"])
        result = cmd_parse(args)
        assert result == 0
        captured = capsys.readouterr()
        assert len(captured.out) > 50
        # Text format should not contain markdown syntax
        assert "##" not in captured.out

    def test_parse_text_pdf_to_file(self, text_pdf_path):
        """Output to file with generated text PDF."""
        with tempfile.NamedTemporaryFile(suffix=".md", delete=False) as f:
            out_path = f.name
        try:
            parser = create_parser()
            args = parser.parse_args(["parse", str(text_pdf_path), "-o", out_path])
            result = cmd_parse(args)
            assert result == 0
            assert os.path.getsize(out_path) > 100
        finally:
            os.unlink(out_path)

    @pytest.mark.slow
    @requires_any_ocr
    def test_parse_chinese_scanned_pdf_to_stdout(self, chinese_pdf_path, capsys):
        """Parse scanned Chinese PDF via CLI — requires OCR."""
        parser = create_parser()
        args = parser.parse_args(["parse", str(chinese_pdf_path)])
        result = cmd_parse(args)
        assert result == 0
        captured = capsys.readouterr()
        assert len(captured.out) > 100
        # Should contain recognizable API doc content
        assert any(kw in captured.out for kw in ["API", "POST", "SKU", "产品"]), (
            f"Expected API keywords in CLI output:\n{captured.out[:300]}"
        )

    @pytest.mark.slow
    @requires_any_ocr
    def test_parse_scanned_to_output_file(self, chinese_pdf_path):
        """Parse scanned PDF and write to file via CLI."""
        with tempfile.NamedTemporaryFile(suffix=".md", delete=False) as f:
            out_path = f.name
        try:
            parser = create_parser()
            args = parser.parse_args(["parse", str(chinese_pdf_path), "-o", out_path])
            result = cmd_parse(args)
            assert result == 0
            file_size = os.path.getsize(out_path)
            assert file_size > 100, f"Output file too small: {file_size} bytes"
        finally:
            os.unlink(out_path)

    @pytest.mark.slow
    @requires_any_ocr
    def test_parse_scanned_json_format(self, chinese_pdf_path, capsys):
        """Parse scanned PDF as JSON via CLI."""
        parser = create_parser()
        args = parser.parse_args(["parse", str(chinese_pdf_path), "-f", "json"])
        result = cmd_parse(args)
        assert result == 0
        captured = capsys.readouterr()
        parsed = json.loads(captured.out)
        assert "content" in parsed
        assert "metadata" in parsed
        assert len(parsed["content"]) > 100


# ── cmd_info integration ─────────────────────────────────────


class TestCmdInfo:
    def test_info_text_pdf(self, text_pdf_path, capsys):
        """Fast info test with generated text PDF."""
        parser = create_parser()
        args = parser.parse_args(["info", str(text_pdf_path)])
        result = cmd_info(args)
        assert result == 0
        captured = capsys.readouterr()
        info = json.loads(captured.out)
        assert info["total_pages"] == 2
        assert info["page_types"]["text"] == 2

    @pytest.mark.slow
    def test_info_chinese_pdf(self, chinese_pdf_path, capsys):
        parser = create_parser()
        args = parser.parse_args(["info", str(chinese_pdf_path)])
        result = cmd_info(args)
        assert result == 0
        captured = capsys.readouterr()
        info = json.loads(captured.out)
        assert info["total_pages"] == 1
        assert info["page_types"]["scanned"] == 1

    def test_info_file_not_found(self):
        parser = create_parser()
        args = parser.parse_args(["info", "/nonexistent/file.pdf"])
        result = cmd_info(args)
        assert result == 1


# ── cmd_batch integration ────────────────────────────────────


class TestCmdBatch:
    def test_batch_directory_not_found(self):
        parser = create_parser()
        args = parser.parse_args(["batch", "/nonexistent/dir"])
        result = cmd_batch(args)
        assert result == 1

    @pytest.mark.slow
    @requires_any_ocr
    def test_batch_fixtures_dir(self, fixtures_dir):
        with tempfile.TemporaryDirectory() as out_dir:
            parser = create_parser()
            args = parser.parse_args([
                "batch", str(fixtures_dir),
                "--output-dir", out_dir,
            ])
            result = cmd_batch(args)
            assert result == 0
            # Should have produced at least one .md file per PDF
            output_files = [f for f in os.listdir(out_dir) if f.endswith(".md")]
            assert len(output_files) >= 3, (
                f"Expected >=3 .md files (one per PDF), got: {output_files}"
            )

    @pytest.mark.slow
    @requires_any_ocr
    def test_batch_json_format(self, fixtures_dir):
        with tempfile.TemporaryDirectory() as out_dir:
            parser = create_parser()
            args = parser.parse_args([
                "batch", str(fixtures_dir),
                "-f", "json",
                "--output-dir", out_dir,
            ])
            result = cmd_batch(args)
            assert result == 0
            output_files = [f for f in os.listdir(out_dir) if f.endswith(".json")]
            assert len(output_files) >= 3
