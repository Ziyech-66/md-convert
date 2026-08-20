# md-convert

> **中文简介**：一个零依赖的 Markdown 格式转换工具，一条命令即可把 Markdown 转为 HTML、JSON、CSV、纯文本或目录，还可用作 opencode 技能，让 AI 直接调用。无需安装任何第三方库，只要有 Python 3.8+ 就能运行。

Convert Markdown to HTML, JSON, CSV, plain text, or a table of contents — with a
single zero-dependency Python script. Works on any machine with Python 3.8+.

Also usable as an [opencode skill](#opencode-skill): drop the repo into your
skills directory and an AI assistant can call it whenever you ask to convert
Markdown files.

## Features

- **5 output formats** — HTML, JSON, CSV, plain text, TOC
- **No dependencies** — pure Python standard library, no `pip install`
- **Cross-platform** — Windows / macOS / Linux
- **Robust parsing** — headings, nested lists, blockquotes, fenced/indented
  code, GitHub-style tables, inline styling, links, images, thematic breaks

## Quick start

```bash
# Markdown -> HTML (stdout)
python md_convert.py README.md -f html

# Markdown -> standalone HTML page with a title
python md_convert.py README.md -f html -t "My Docs" -o docs.html

# Markdown -> JSON structure (for tooling)
python md_convert.py README.md -f json

# Extract all tables to CSV
python md_convert.py README.md -f csv -o tables.csv

# Markdown -> plain text
python md_convert.py README.md -f txt

# Table of contents with anchor links
python md_convert.py README.md -f toc

# Read from stdin
cat note.md | python md_convert.py - -f html
```

## Usage

```
usage: md_convert.py [-h] [-f {html,json,csv,txt,toc}] [-o OUTPUT] [-t TITLE]
                     [input]

positional arguments:
  input                 input markdown file, or "-" to read from stdin

options:
  -f, --format          output format (default: html)
  -o, --output          output file (default: stdout)
  -t, --title           document title used in the generated HTML page
```

## Output formats

| Format  | Description |
| ------- | ----------- |
| `html`  | Standalone HTML5 document with built-in light styling |
| `json`  | Machine-readable block structure (`type`, `text`, `level`, `items`...) |
| `csv`   | Every table as CSV; multiple tables become `out.csv`, `out.2.csv`, ... |
| `txt`   | Readable plain text, lists/headings preserved |
| `toc`   | Nested markdown list of headings with GitHub-style anchor links |

## Supported Markdown

- ATX (`#`..`######`) and Setext headings
- Bold, italic, strikethrough, inline code, links, images, autolinks
- Fenced code blocks with language tag and indented code blocks
- Nested ordered/unordered lists
- Blockquotes (including nested content)
- GitHub-style tables
- Thematic breaks (`---`, `***`, `___`)
- UTF-8 with BOM handling; falls back to latin-1 for legacy files

## Installation

No installation required. Download `md_convert.py` and run it.

To use it as an opencode skill, clone this repo into your skills directory:

```bash
# global skills
git clone https://github.com/Ziyech-66/md-convert ~/.config/opencode/skills/md-convert

# or project skills
git clone https://github.com/Ziyech-66/md-convert .opencode/skills/md-convert
```

The skill loader picks up `SKILL.md` automatically — just restart opencode.

## License

[MIT](LICENSE)