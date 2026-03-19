# OmniPDF

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10+-green.svg)](https://python.org)

AI 驱动的 PDF 解析工具，支持 OCR、水印去除和表格提取，输出结构化 Markdown。

同时提供 **MCP Server**（适配 Claude、Cursor、CodeBuddy 等 AI 助手）和 **CLI 命令行工具**。

**[English Documentation](README.md)**

## ✨ 特性

- 🔍 **智能页面检测** — 自动识别文本型 / 扫描件 / 混合型页面，采用最优策略
- 🌐 **多引擎 OCR 自动调度** — PaddleOCR（中文优先）+ Tesseract（英文），根据语言自动选择
- 💧 **水印检测与去除** — 支持文本水印过滤和图片水印减弱
- 📊 **表格提取** — 自动识别并转换为 Markdown 表格
- 📄 **结构化 Markdown 输出** — 保留标题层级、段落、列表、行内格式
- 🔒 **加密 PDF 支持** — 支持密码保护的 PDF
- 📖 **分页处理** — 大文件可分批处理，避免超时
- 🖥️ **双模式** — MCP Server 供 AI 客户端使用 + CLI 命令行直接使用

## 📦 快速开始

### 一键安装

```bash
# pip 安装
pip install -e ".[all]"

# 或使用 uv（推荐，速度更快）
uv pip install -e ".[all]"
```

### 最小安装（不含 OCR）

```bash
pip install -e .
```

### 按需安装 OCR 引擎

```bash
# PaddleOCR — 中文/中英混合效果最佳
pip install -e ".[paddle]"

# Tesseract — 轻量级，英文效果好
pip install -e ".[tesseract]"
```

### 系统依赖

**Tesseract**（可选，仅使用 Tesseract OCR 时需要）：

```bash
# macOS
brew install tesseract tesseract-lang

# Ubuntu / Debian
sudo apt-get install tesseract-ocr tesseract-ocr-chi-sim

# Windows — 从 https://github.com/UB-Mannheim/tesseract/wiki 下载
```

> 💡 PaddleOCR 不需要系统级依赖，pip 安装即可。推荐中文场景优先使用。

## 🔧 MCP 配置

将以下配置添加到 AI 客户端的 MCP 配置文件中：

```json
{
  "mcpServers": {
    "pdf-reader": {
      "command": "pdf-reader-mcp"
    }
  }
}
```

或使用 Python 模块方式：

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

### MCP 工具

| 工具 | 说明 |
|------|------|
| `get_pdf_info` | 获取 PDF 元信息、页面类型、水印检测结果 |
| `parse_pdf` | 解析整个 PDF → Markdown |
| `parse_pdf_pages` | 解析指定页码范围 → Markdown |

## 🖥️ CLI 命令行使用

```bash
# 解析 PDF 输出 Markdown（标准输出）
pdf-reader-cli parse document.pdf

# 保存到文件
pdf-reader-cli parse document.pdf -o output.md

# JSON 格式输出（含元信息）
pdf-reader-cli parse document.pdf -f json -o output.json

# 纯文本格式输出
pdf-reader-cli parse document.pdf -f text

# 解析指定页码
pdf-reader-cli parse document.pdf --pages 1-5

# 指定 OCR 引擎
pdf-reader-cli parse document.pdf --engine paddle

# 获取 PDF 信息
pdf-reader-cli info document.pdf

# 批量处理目录
pdf-reader-cli batch ./pdfs/ --output-dir ./output/
pdf-reader-cli batch ./pdfs/ -f json -r  # 递归、JSON 输出
```

### CLI 命令

| 命令 | 说明 |
|------|------|
| `parse <file>` | 解析单个 PDF |
| `info <file>` | 查看 PDF 元信息和页面分析 |
| `batch <dir>` | 批量处理目录下所有 PDF |

### 常用选项

| 选项 | 说明 |
|------|------|
| `-f, --format` | 输出格式：`markdown`（默认）、`json`、`text` |
| `-o, --output` | 输出到文件而非标准输出 |
| `--pages` | 页码范围，如 `1-5` 或 `3` |
| `--engine` | 指定 OCR 引擎：`paddle` 或 `tesseract` |
| `--no-watermark` | 禁用水印去除 |
| `--password` | 加密 PDF 的密码 |
| `-r, --recursive` | （batch）递归搜索子目录 |
| `--output-dir` | （batch）输出目录 |

## 🏗️ 架构

```
                   ┌──────────────┐    ┌──────────────┐
                   │  MCP Server  │    │   CLI 工具    │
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
        │ 类型检测  │ │ 文本  │ │  OCR    │ │ 表格   │ │  MD  │
        │ Detector │ │ 提取  │ │ 调度器   │ │ 提取   │ │ 格式 │
        └──────────┘ └──────┘ └────┬─────┘ └────────┘ └──────┘
                                   │
                          ┌────────┴────────┐
                          ▼                 ▼
                    ┌──────────┐      ┌──────────┐
                    │ PaddleOCR│      │Tesseract │
                    │ (中文优先)│      │ (英文)    │
                    └──────────┘      └──────────┘
```

### OCR 引擎自动调度

| 检测语言 | 优先引擎 | 备选引擎 |
|----------|----------|----------|
| 中文 | PaddleOCR | Tesseract |
| 英文 | Tesseract | PaddleOCR |
| 中英混合 | PaddleOCR | Tesseract |

## 🧪 测试

```bash
# 安装开发依赖
pip install -e ".[dev]"

# 运行快速测试（单元测试 + 快速集成测试）
pytest -m "not slow"

# 运行全部测试（包括完整 PDF 解析，可能需要数分钟）
pytest

# 详细输出
pytest -v --tb=short
```

## 📁 项目结构

```
OmniPDF/
├── pyproject.toml                    # 项目配置与依赖
├── README.md                         # 英文文档
├── README_zh.md                      # 中文文档
├── src/pdf_reader/
│   ├── server.py                     # MCP Server 入口
│   ├── cli.py                        # CLI 命令行入口
│   ├── tools/                        # MCP 工具处理器
│   ├── core/                         # 核心解析逻辑
│   │   ├── pipeline.py               # 解析 Pipeline 调度
│   │   ├── detector.py               # 页面类型检测
│   │   ├── extractor.py              # 文本提取（PyMuPDF）
│   │   ├── watermark.py              # 水印检测与去除
│   │   ├── table.py                  # 表格提取（pdfplumber）
│   │   └── ocr/                      # 多引擎 OCR
│   │       ├── dispatcher.py         # 引擎自动调度
│   │       ├── paddle_engine.py      # PaddleOCR
│   │       └── tesseract_engine.py   # Tesseract
│   └── utils/                        # 工具模块
│       ├── image.py                  # 图像预处理
│       └── markdown.py               # Markdown 格式化
├── tests/                            # 测试套件
│   ├── fixtures/                     # 测试 PDF 文件
│   ├── test_detector.py
│   ├── test_extractor.py
│   ├── test_watermark.py
│   ├── test_markdown.py
│   ├── test_table.py
│   ├── test_pipeline.py
│   └── test_cli.py
```

## ⚠️ 注意事项

1. **PaddleOCR 体积较大**（~1GB 含模型），首次使用会自动下载模型
2. **OCR 速度**：首次加载模型约 3-5 秒，后续每页约 1-2 秒
3. **水印检测是启发式方案**，不保证 100% 准确，可通过 `--no-watermark` 关闭
4. **大文件建议分页处理**：先用 `info` 获取总页数，再用 `parse --pages` 分批

## 📄 许可证

[MIT](LICENSE)
