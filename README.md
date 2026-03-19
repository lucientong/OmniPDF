# OmniPDF

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10+-green.svg)](https://python.org)

AI-powered PDF parsing tool with OCR, watermark removal, and table extraction. Outputs structured Markdown.

Works as both an **MCP Server** (for AI assistants like Claude, Cursor, CodeBuddy) and a **CLI tool** for direct use.

**[中文文档](README_zh.md)**

## ✨ Features

- 🔍 **Smart Page Detection** — Automatically identifies text / scanned / mixed pages and applies the optimal strategy
- 🌐 **Multi-Engine OCR** — PaddleOCR (Chinese-first) + Tesseract (English), auto-selected based on language
- 💧 **Watermark Removal** — Text watermark filtering and image watermark reduction
- 📊 **Table Extraction** — Auto-detect and convert to Markdown tables
- 📄 **Structured Markdown** — Preserves headings, paragraphs, lists, inline formatting
- 🔒 **Encrypted PDF** — Password-protected PDF support
- 📖 **Page-Range Parsing** — Process large files in batches
- 🖥️ **Dual Mode** — MCP Server for AI clients + CLI for manual use

## 📦 Quick Start

### One-Line Install

```bash
# Install with pip
pip install -e ".[all]"

# Or with uv (recommended for speed)
uv pip install -e ".[all]"
```

### Minimal Install (No OCR)

```bash
pip install -e .
```

### Install Specific OCR Engine

```bash
# PaddleOCR — best for Chinese / mixed Chinese-English
pip install -e ".[paddle]"

# Tesseract — lightweight, good for English
pip install -e ".[tesseract]"
```

### System Dependencies

**Tesseract** (optional, only if using Tesseract OCR):

```bash
# macOS
brew install tesseract tesseract-lang

# Ubuntu / Debian
sudo apt-get install tesseract-ocr tesseract-ocr-chi-sim

# Windows — download from https://github.com/UB-Mannheim/tesseract/wiki
```

> 💡 PaddleOCR requires no system dependencies — pip install is all you need.

## 🔧 MCP Server Setup

Add this to your AI client's MCP configuration:

```json
{
  "mcpServers": {
    "pdf-reader": {
      "command": "pdf-reader-mcp"
    }
  }
}
```

Or using Python module path:

```json
{
  "mcpServers": {
    "pdf-reader": {
      "command": "/path/to/project/.venv/bin/python",
      "args": ["-m", "pdf_reader"]
    }
  }
}
```

### MCP Tools

| Tool | Description |
|------|-------------|
| `get_pdf_info` | Get PDF metadata, page types, and watermark detection |
| `parse_pdf` | Parse entire PDF → Markdown |
| `parse_pdf_pages` | Parse specific page range → Markdown |

## 🖥️ CLI Usage

```bash
# Parse a PDF to Markdown (stdout)
pdf-reader-cli parse document.pdf

# Save to file
pdf-reader-cli parse document.pdf -o output.md

# Output as JSON (includes metadata)
pdf-reader-cli parse document.pdf -f json -o output.json

# Output as plain text
pdf-reader-cli parse document.pdf -f text

# Parse specific pages
pdf-reader-cli parse document.pdf --pages 1-5

# Force OCR engine
pdf-reader-cli parse document.pdf --engine paddle

# Get PDF info
pdf-reader-cli info document.pdf

# Batch process a directory
pdf-reader-cli batch ./pdfs/ --output-dir ./output/
pdf-reader-cli batch ./pdfs/ -f json -r  # recursive, JSON output
```

### CLI Commands

| Command | Description |
|---------|-------------|
| `parse <file>` | Parse a single PDF |
| `info <file>` | Show PDF metadata and page analysis |
| `batch <dir>` | Batch-process all PDFs in a directory |

### Common Options

| Option | Description |
|--------|-------------|
| `-f, --format` | Output format: `markdown` (default), `json`, `text` |
| `-o, --output` | Write to file instead of stdout |
| `--pages` | Page range, e.g. `1-5` or `3` |
| `--engine` | Force OCR engine: `paddle` or `tesseract` |
| `--no-watermark` | Disable watermark removal |
| `--password` | Password for encrypted PDFs |
| `-r, --recursive` | (batch) Search subdirectories |
| `--output-dir` | (batch) Output directory |

## 🏗️ Architecture

```
                   ┌──────────────┐    ┌──────────────┐
                   │  MCP Server  │    │   CLI Tool   │
                   │  (stdio)     │    │  (argparse)  │
                   └──────┬───────┘    └──────┬───────┘
                          │                   │
                          └─────────┬─────────┘
                                    │
                           ┌────────▼────────┐
                           │   PDFPipeline   │
                           └────────┬────────┘
                                    │
              ┌─────────┬───────────┼───────────┬──────────┐
              ▼         ▼           ▼           ▼          ▼
        ┌──────────┐ ┌──────┐ ┌──────────┐ ┌────────┐ ┌──────┐
        │ Detector │ │ Text │ │   OCR    │ │  Table │ │  MD  │
        │ (type)   │ │Extr. │ │Dispatcher│ │ Extr.  │ │ Fmt. │
        └──────────┘ └──────┘ └────┬─────┘ └────────┘ └──────┘
                                   │
                          ┌────────┴────────┐
                          ▼                 ▼
                    ┌──────────┐      ┌──────────┐
                    │ PaddleOCR│      │Tesseract │
                    │ (中文优先)│      │ (English)│
                    └──────────┘      └──────────┘
```

### OCR Engine Auto-Selection

| Detected Language | Primary Engine | Fallback |
|-------------------|---------------|----------|
| Chinese | PaddleOCR | Tesseract |
| English | Tesseract | PaddleOCR |
| Mixed (CN+EN) | PaddleOCR | Tesseract |

## 🧪 Testing

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run fast tests (unit + quick integration)
pytest -m "not slow"

# Run all tests (including full PDF parsing — may take minutes)
pytest

# Run with verbose output
pytest -v --tb=short
```

## 📁 Project Structure

```
OmniPDF/
├── pyproject.toml                    # Project config & dependencies
├── README.md                         # English documentation
├── README_zh.md                      # Chinese documentation
├── src/pdf_reader/
│   ├── server.py                     # MCP Server entry point
│   ├── cli.py                        # CLI entry point
│   ├── tools/                        # MCP tool handlers
│   ├── core/                         # Core parsing logic
│   │   ├── pipeline.py               # Main parsing pipeline
│   │   ├── detector.py               # Page type detection
│   │   ├── extractor.py              # Text extraction (PyMuPDF)
│   │   ├── watermark.py              # Watermark detection & removal
│   │   ├── table.py                  # Table extraction (pdfplumber)
│   │   └── ocr/                      # Multi-engine OCR
│   │       ├── dispatcher.py         # Engine auto-selection
│   │       ├── paddle_engine.py      # PaddleOCR
│   │       └── tesseract_engine.py   # Tesseract
│   └── utils/                        # Utilities
│       ├── image.py                  # Image preprocessing
│       └── markdown.py               # Markdown formatting
├── tests/                            # Test suite
│   ├── fixtures/                     # Test PDF files
│   ├── test_detector.py
│   ├── test_extractor.py
│   ├── test_watermark.py
│   ├── test_markdown.py
│   ├── test_table.py
│   ├── test_pipeline.py
│   └── test_cli.py
└── docs/
    └── docling-evaluation.md         # Docling technology evaluation
```

## ⚠️ Notes

1. **PaddleOCR is large** (~1 GB with models) — first use auto-downloads models
2. **OCR speed**: Initial model load ~3-5s, then ~1-2s per page
3. **Watermark detection is heuristic** — not 100% accurate, disable with `--no-watermark`
4. **For large files**: Use `get_pdf_info` / `info` first, then `parse_pdf_pages` / `parse --pages` in batches

## 📄 License

[MIT](LICENSE)
