---
name: md-convert
description: Convert markdown text/files into other formats. Use when the user asks to convert markdown to HTML, JSON, CSV, plain text, or table of contents, or wants to format/restructure a .md file. Trigger keywords: markdown to html, md to json, 转 HTML, 转 JSON, 转 CSV, markdown 转换, md 转 html, 提取表格.
license: MIT
---

# Markdown Converter

Convert Markdown text or `.md` files into other formats using the bundled
zero-dependency Python script.

## What it converts

| From Markdown | To                 |
| ------------- | ------------------ |
| `.md` / text  | HTML (`--format html`) |
| `.md` / text  | JSON block structure (`--format json`) |
| `.md` / text  | CSV tables (`--format csv`) |
| `.md` / text  | Plain text (`--format txt`) |
| `.md` / text  | Table of contents (`--format toc`) |

## Usage

Run the script from this skill's `scripts/` directory:

```bash
python scripts/md_convert.py <input.md> --format html --output out.html
```

### Supported arguments

- `<input>`: path to the markdown file, or `-` to read from stdin.
- `--format/-f`: one of `html`, `json`, `csv`, `txt`, `toc` (default `html`).
- `--output/-o`: output file path. If omitted, prints to stdout.
- `--title/-t`: optional `<title>` for the generated HTML page.

### Examples

```bash
# Markdown -> HTML, printed to stdout
python scripts/md_convert.py README.md -f html

# Markdown -> HTML file with a title
python scripts/md_convert.py README.md -f html -t "My Docs" -o docs.html

# Markdown -> JSON structure (debugging / tooling)
python scripts/md_convert.py README.md -f json

# Extract all tables to CSV
python scripts/md_convert.py README.md -f csv -o tables.csv

# Markdown -> plain text
python scripts/md_convert.py README.md -f txt

# Table of contents
python scripts/md_convert.py README.md -f toc

# Pipe text through stdin
type note.md | python scripts/md_convert.py - -f html
```

## Requirements

- Python 3.8+. **No third-party packages.** Only the standard library is used,
  so the script works on any machine with Python installed.

## Supported markdown features

- ATX headings (`#`..`######`) and Setext headings (`===`, `---`)
- Bold, italic, strikethrough, inline code, links, images
- Fenced code blocks (with language tag) and indented code blocks
- Unordered / ordered / nested lists
- Blockquotes
- Tables (GitHub-style)
- Thematic breaks (`---`, `***`, `___`)
- Auto-linked bare URLs in text output

## Output notes

- `html`: standalone HTML5 document with basic inline styling. Code blocks are
  `<pre><code class="language-*">`.
- `json`: list of block objects, each `{type, content, ...}` — machine-readable
  for tooling.
- `csv`: one CSV file per table found. If multiple tables exist, extra files are
  written as `<output>.2.csv`, `<output>.3.csv`, etc. Use `--stdout-csv` (or
  omit `--output`) to emit all tables separated by blank lines.
- `txt`: markdown stripped to readable plain text, lists and headings preserved.
- `toc`: nested list of headings with anchor links, ready to paste into a
  document.

## Behavior when converting

1. Read the input file (or stdin). Detect encoding via UTF-8 (fallback to
   locale).
2. Normalize line endings to `\n` and strip a UTF-8 BOM if present.
3. Parse into blocks and emit the requested format.
4. Write to `--output` or print to stdout.
