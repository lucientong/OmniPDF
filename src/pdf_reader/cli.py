"""OmniPDF CLI — Command-line interface for PDF parsing.

Provides three subcommands:
  - parse: Parse a single PDF file to Markdown/JSON/Text
  - info:  Get PDF metadata and page analysis
  - batch: Batch-process all PDFs in a directory

Usage:
  pdf-reader-cli parse document.pdf
  pdf-reader-cli info document.pdf
  pdf-reader-cli batch ./pdfs/ --format json --output-dir ./output/
"""

from __future__ import annotations

import argparse
import glob
import json
import logging
import os
import re
import sys
import time

from pdf_reader import __version__
from pdf_reader.core.pipeline import PDFPipeline, ParseOptions, PDFInfo

logger = logging.getLogger(__name__)


# ── Output formatting ─────────────────────────────────────────


def format_output(
    markdown: str,
    fmt: str,
    metadata: dict | None = None,
) -> str:
    """Convert pipeline Markdown output to the requested format.

    Args:
        markdown: Markdown string from PDFPipeline.parse().
        fmt: Output format — ``"markdown"``, ``"json"``, or ``"text"``.
        metadata: Optional metadata dict to include in JSON output.

    Returns:
        Formatted output string.
    """
    if fmt == "markdown":
        return markdown

    if fmt == "json":
        payload: dict = {"content": markdown}
        if metadata:
            payload["metadata"] = metadata
        return json.dumps(payload, ensure_ascii=False, indent=2)

    if fmt == "text":
        return _strip_markdown(markdown)

    # Fallback (should not happen if argparse choices are correct)
    return markdown


def _strip_markdown(text: str) -> str:
    """Remove Markdown formatting, returning plain text."""
    # Remove headings markers
    text = re.sub(r"^#{1,6}\s+", "", text, flags=re.MULTILINE)
    # Remove bold/italic
    text = re.sub(r"\*{1,3}(.+?)\*{1,3}", r"\1", text)
    # Remove list markers we introduced
    text = re.sub(r"^- ", "", text, flags=re.MULTILINE)
    # Remove table separators
    text = re.sub(r"^\|[\s\-|]+\|$", "", text, flags=re.MULTILINE)
    # Clean up pipe-delimited table rows → tab-separated
    text = re.sub(
        r"^\|(.+)\|$",
        lambda m: "\t".join(c.strip() for c in m.group(1).split("|")),
        text,
        flags=re.MULTILINE,
    )
    # Collapse multiple blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ── Subcommands ───────────────────────────────────────────────


def cmd_parse(args: argparse.Namespace) -> int:
    """Execute the ``parse`` subcommand."""
    pdf_path = os.path.abspath(args.pdf_path)
    if not os.path.isfile(pdf_path):
        _err(f"File not found: {pdf_path}")
        return 1

    pipeline = PDFPipeline()
    options = ParseOptions(
        ocr_engine=args.engine,
        remove_watermark=not args.no_watermark,
        password=args.password,
        pages=_parse_pages_arg(args.pages) if args.pages else None,
    )

    try:
        _info(f"Parsing {pdf_path} ...")
        start = time.time()
        markdown = pipeline.parse(pdf_path, options=options)
        elapsed = time.time() - start
        _info(f"Done in {elapsed:.1f}s")

        if not markdown.strip():
            _err("No content could be extracted from this PDF.")
            return 1

        # Optionally fetch metadata for JSON output
        metadata = None
        if args.format == "json":
            info = pipeline.get_info(pdf_path, password=args.password)
            metadata = info.to_dict()

        output = format_output(markdown, args.format, metadata=metadata)
        _write_output(output, args.output)
        return 0

    except (FileNotFoundError, PermissionError, RuntimeError) as exc:
        _err(str(exc))
        return 1
    except Exception as exc:
        logger.exception("Unexpected error during parsing")
        _err(f"Unexpected error: {exc}")
        return 2


def cmd_info(args: argparse.Namespace) -> int:
    """Execute the ``info`` subcommand."""
    pdf_path = os.path.abspath(args.pdf_path)
    if not os.path.isfile(pdf_path):
        _err(f"File not found: {pdf_path}")
        return 1

    pipeline = PDFPipeline()
    try:
        info = pipeline.get_info(pdf_path, password=args.password)
        output = json.dumps(info.to_dict(), ensure_ascii=False, indent=2)
        _write_output(output, args.output)
        return 0
    except (FileNotFoundError, PermissionError) as exc:
        _err(str(exc))
        return 1
    except Exception as exc:
        logger.exception("Unexpected error getting PDF info")
        _err(f"Unexpected error: {exc}")
        return 2


def cmd_batch(args: argparse.Namespace) -> int:
    """Execute the ``batch`` subcommand."""
    src_dir = os.path.abspath(args.directory)
    if not os.path.isdir(src_dir):
        _err(f"Directory not found: {src_dir}")
        return 1

    pattern = os.path.join(src_dir, "**", "*.pdf") if args.recursive else os.path.join(src_dir, "*.pdf")
    pdf_files = sorted(glob.glob(pattern, recursive=args.recursive))

    if not pdf_files:
        _err(f"No PDF files found in {src_dir}")
        return 1

    _info(f"Found {len(pdf_files)} PDF file(s)")

    # Determine output directory
    output_dir = os.path.abspath(args.output_dir) if args.output_dir else None
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    ext_map = {"markdown": ".md", "json": ".json", "text": ".txt"}
    out_ext = ext_map.get(args.format, ".md")

    pipeline = PDFPipeline()
    options = ParseOptions(
        ocr_engine=args.engine,
        remove_watermark=not args.no_watermark,
    )

    success_count = 0
    fail_count = 0

    for idx, pdf_path in enumerate(pdf_files, 1):
        basename = os.path.splitext(os.path.basename(pdf_path))[0]
        _info(f"[{idx}/{len(pdf_files)}] Processing {os.path.basename(pdf_path)} ...")

        try:
            start = time.time()
            markdown = pipeline.parse(pdf_path, options=options)
            elapsed = time.time() - start

            metadata = None
            if args.format == "json":
                info = pipeline.get_info(pdf_path)
                metadata = info.to_dict()

            output = format_output(markdown, args.format, metadata=metadata)

            # Write to file
            if output_dir:
                out_path = os.path.join(output_dir, basename + out_ext)
            else:
                out_path = os.path.splitext(pdf_path)[0] + out_ext

            with open(out_path, "w", encoding="utf-8") as f:
                f.write(output)

            _info(f"  -> {out_path} ({elapsed:.1f}s)")
            success_count += 1

        except Exception as exc:
            _err(f"  Failed: {exc}")
            fail_count += 1

    _info(f"\nBatch complete: {success_count} succeeded, {fail_count} failed")
    return 0 if fail_count == 0 else 1


# ── Argument parser ───────────────────────────────────────────


def create_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser with subcommands."""
    parser = argparse.ArgumentParser(
        prog="pdf-reader-cli",
        description="OmniPDF — AI-powered PDF parsing tool with OCR, watermark removal, and table extraction.",
    )
    parser.add_argument(
        "-V", "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # ── parse ──────────────────────────────────────────────────
    p_parse = subparsers.add_parser(
        "parse",
        help="Parse a single PDF file",
        description="Parse a PDF and output Markdown, JSON, or plain text.",
    )
    p_parse.add_argument("pdf_path", help="Path to the PDF file")
    p_parse.add_argument(
        "-f", "--format",
        choices=["markdown", "json", "text"],
        default="markdown",
        help="Output format (default: markdown)",
    )
    p_parse.add_argument(
        "-o", "--output",
        default=None,
        help="Write output to file instead of stdout",
    )
    p_parse.add_argument(
        "--pages",
        default=None,
        help="Page range to parse, e.g. '1-5' or '3' (1-based)",
    )
    p_parse.add_argument(
        "--engine",
        choices=["paddle", "tesseract"],
        default=None,
        help="Force a specific OCR engine",
    )
    p_parse.add_argument(
        "--no-watermark",
        action="store_true",
        help="Disable watermark detection and removal",
    )
    p_parse.add_argument(
        "--password",
        default=None,
        help="Password for encrypted PDFs",
    )
    p_parse.set_defaults(func=cmd_parse)

    # ── info ───────────────────────────────────────────────────
    p_info = subparsers.add_parser(
        "info",
        help="Get PDF metadata and page analysis",
        description="Display PDF metadata, page types, and watermark info as JSON.",
    )
    p_info.add_argument("pdf_path", help="Path to the PDF file")
    p_info.add_argument(
        "-o", "--output",
        default=None,
        help="Write output to file instead of stdout",
    )
    p_info.add_argument(
        "--password",
        default=None,
        help="Password for encrypted PDFs",
    )
    p_info.set_defaults(func=cmd_info)

    # ── batch ──────────────────────────────────────────────────
    p_batch = subparsers.add_parser(
        "batch",
        help="Batch-process all PDFs in a directory",
        description="Convert all PDFs in a directory to the chosen format.",
    )
    p_batch.add_argument("directory", help="Directory containing PDF files")
    p_batch.add_argument(
        "-f", "--format",
        choices=["markdown", "json", "text"],
        default="markdown",
        help="Output format (default: markdown)",
    )
    p_batch.add_argument(
        "--output-dir",
        default=None,
        help="Output directory (default: same directory as source PDF)",
    )
    p_batch.add_argument(
        "-r", "--recursive",
        action="store_true",
        help="Recursively search for PDFs in subdirectories",
    )
    p_batch.add_argument(
        "--engine",
        choices=["paddle", "tesseract"],
        default=None,
        help="Force a specific OCR engine",
    )
    p_batch.add_argument(
        "--no-watermark",
        action="store_true",
        help="Disable watermark detection and removal",
    )
    p_batch.set_defaults(func=cmd_batch)

    return parser


# ── Helpers ───────────────────────────────────────────────────


def _parse_pages_arg(value: str) -> tuple[int, int]:
    """Parse a page range string like ``'1-5'`` or ``'3'``.

    Returns:
        Tuple ``(start, end)`` 1-based inclusive.

    Raises:
        argparse.ArgumentTypeError: On invalid format.
    """
    value = value.strip()
    if "-" in value:
        parts = value.split("-", 1)
        try:
            start, end = int(parts[0]), int(parts[1])
        except ValueError:
            raise argparse.ArgumentTypeError(
                f"Invalid page range: '{value}'. Use format like '1-5' or '3'."
            )
    else:
        try:
            start = end = int(value)
        except ValueError:
            raise argparse.ArgumentTypeError(
                f"Invalid page number: '{value}'. Use format like '1-5' or '3'."
            )

    if start < 1 or end < 1:
        raise argparse.ArgumentTypeError("Page numbers must be >= 1.")
    if start > end:
        start, end = end, start

    return (start, end)


def _write_output(content: str, output_path: str | None) -> None:
    """Write *content* to *output_path* or stdout."""
    if output_path:
        out = os.path.abspath(output_path)
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(content)
        _info(f"Output written to {out}")
    else:
        sys.stdout.write(content)
        if not content.endswith("\n"):
            sys.stdout.write("\n")


def _info(msg: str) -> None:
    """Print an informational message to stderr."""
    print(msg, file=sys.stderr)


def _err(msg: str) -> None:
    """Print an error message to stderr."""
    print(f"Error: {msg}", file=sys.stderr)


# ── Entry point ───────────────────────────────────────────────


def main() -> None:
    """CLI entry point — invoked by ``pdf-reader-cli`` console script."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        stream=sys.stderr,
    )

    parser = create_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help(sys.stderr)
        sys.exit(0)

    exit_code = args.func(args)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
