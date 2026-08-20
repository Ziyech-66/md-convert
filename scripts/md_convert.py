#!/usr/bin/env python3
"""md_convert - zero-dependency Markdown converter.

Converts Markdown text/files into:
  html  - standalone HTML5 document
  json  - machine-readable block structure
  csv   - tables extracted as CSV
  txt   - plain readable text
  toc   - nested table of contents with anchor links

Requires only the Python standard library (Python 3.8+). No pip install.
"""

import argparse
import csv
import io
import json
import re
import sys

# ---------------------------------------------------------------------------
# Block-level patterns
# ---------------------------------------------------------------------------

FENCE_RE = re.compile(r'^ {0,3}(?P<fence>`{3,}|~{3,})(?P<lang>[^\s`~]*)\s*$')
CLOSE_FENCE_RE = re.compile(r'^ {0,3}(?P<fence>`{3,}|~{3,})\s*$')
ATX_RE = re.compile(
    r'^ {0,3}(#{1,6})(?:[ \t]+(?P<text>.*?))?[ \t]*#*[ \t]*$'
)
SETEXT_RE = re.compile(r'^ {0,3}(=+|-+)[ \t]*$')
HR_RE = re.compile(
    r'^ {0,3}(?:-{3,}|\*{3,}|_{3,}|(?:- ?){3,}|(?:\* ?){3,}|(?:_ ?){3,})[ \t]*$'
)
QUOTE_RE = re.compile(r'^ {0,3}>[ \t]?(?P<content>.*)$')
LIST_ITEM_RE = re.compile(
    r'^(?P<indent>[ ]*)(?P<marker>(?:[-+*]|\d{1,9}[.)]))(?P<ws>[ \t]+)(?P<content>.*)$'
)
TABLE_SEP_RE = re.compile(r'^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$')


def leading_ws_len(s):
    return len(s) - len(s.lstrip(' '))


def is_indented(s):
    return s.startswith('    ') or s.startswith('\t')


# ---------------------------------------------------------------------------
# Inline -> HTML
# ---------------------------------------------------------------------------

INLINE_RE = re.compile(
    r'(?P<escape>\\([\\`*_{}\[\]<>#+\-.!|~]))'
    r'|(?P<code>`+)(?P<codesrc>.*?)(?P=code)'
    r'|(?P<autolink><(?:https?://[^\s<>]+|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})>)'
    r'|(?P<image>!\[(?P<ialt>[^\]]*)\]\((?P<iurl>[^)\s]+)(?:\s+"(?P<ititle>[^"]*)")?\))'
    r'|(?P<link>\[(?P<ltext>[^\]]*)\]\((?P<lurl>[^)\s]+)(?:\s+"(?P<ltitle>[^"]*)")?\))'
    r'|(?P<strike>~~(?P<stext>.+?)~~)'
    r'|(?P<bold>\*\*(?P<btext>.+?)\*\*|__(?P<btext2>.+?)__)'
    r'|(?P<em>\*(?P<etext>.+?)\*|_(?P<etext2>.+?)_)'
)


def html_escape(s):
    return (s.replace('&', '&amp;').replace('<', '&lt;')
             .replace('>', '&gt;').replace('"', '&quot;'))


def inline_to_html(text):
    out = []
    pos = 0
    for m in INLINE_RE.finditer(text):
        if m.start() > pos:
            out.append(html_escape(text[pos:m.start()]))
        g = m.lastgroup
        if g == 'escape':
            out.append(html_escape(m.group('escape')))
        elif g in ('code', 'codesrc'):
            out.append('<code>' + html_escape(m.group('codesrc')) + '</code>')
        elif g == 'autolink':
            url = m.group('autolink')
            if url.startswith('http'):
                out.append('<a href="%s">%s</a>' % (html_escape(url), html_escape(url)))
            else:
                out.append('<a href="mailto:%s">%s</a>' % (html_escape(url), html_escape(url)))
        elif g == 'image':
            alt = m.group('ialt')
            src = m.group('iurl')
            title = m.group('ititle')
            extra = ' title="%s"' % html_escape(title) if title else ''
            out.append('<img alt="%s" src="%s"%s>' % (html_escape(alt), html_escape(src), extra))
        elif g == 'link':
            inner = inline_to_html(m.group('ltext'))
            href = m.group('lurl')
            title = m.group('ltitle')
            extra = ' title="%s"' % html_escape(title) if title else ''
            out.append('<a href="%s"%s>%s</a>' % (html_escape(href), extra, inner))
        elif g == 'strike':
            out.append('<del>' + inline_to_html(m.group('stext')) + '</del>')
        elif g == 'bold':
            inner = m.group('btext') or m.group('btext2')
            out.append('<strong>' + inline_to_html(inner) + '</strong>')
        elif g == 'em':
            inner = m.group('etext') or m.group('etext2')
            out.append('<em>' + inline_to_html(inner) + '</em>')
        pos = m.end()
    if pos < len(text):
        out.append(html_escape(text[pos:]))
    return ''.join(out)


# ---------------------------------------------------------------------------
# Inline -> plain text
# ---------------------------------------------------------------------------

INLINE_TEXT_RE = re.compile(
    r'!\[(?P<alt>[^\]]*)\]\([^)]+\)'
    r'|\[(?P<ltext>[^\]]*)\]\([^)]+\)'
    r'|`(?P<code>[^`]*)`'
    r'|<(https?://[^\s<>]+)>'
    r'|(?P<bold>\*\*|__)'
    r'|(?P<em>\*|_)'
    r'|(?P<strike>~~)'
)
ESCAPE_RE = re.compile(r'\\([\\`*_{}\[\]<>#+\-.!|~])')


def inline_to_text(text):
    text = ESCAPE_RE.sub(r'\1', text)
    return INLINE_TEXT_RE.sub(
        lambda m: m.group('alt') if m.group('alt') is not None
        else (m.group('ltext') if m.group('ltext') is not None
              else (m.group('code') if m.group('code') is not None
                    else (m.group(0) if m.lastgroup == 'url' else ''))),
        text
    )


# ---------------------------------------------------------------------------
# Block parsing
# ---------------------------------------------------------------------------

def split_row(line):
    s = line.strip()
    if s.startswith('|'):
        s = s[1:]
    if s.endswith('|') and not s.endswith('\\|'):
        s = s[:-1]
    cells = re.split(r'(?<!\\)\|', s)
    return [c.strip().replace('\\|', '|') for c in cells]


def parse_item(lines, i, base_indent):
    m = LIST_ITEM_RE.match(lines[i])
    marker = m.group('marker')
    content_indent = base_indent + len(marker) + len(m.group('ws'))
    first = m.group('content')
    i += 1
    n = len(lines)
    body = [first] if first else []
    while i < n:
        line = lines[i]
        if not line.strip():
            j = i
            while j < n and not lines[j].strip():
                j += 1
            if j < n and leading_ws_len(lines[j]) > base_indent:
                body.append('')
                i += 1
                continue
            break
        indent = leading_ws_len(line)
        if indent > base_indent:
            body.append(line)
            i += 1
        elif indent == base_indent:
            if LIST_ITEM_RE.match(line):
                break
            body.append(line)
            i += 1
        else:
            break
    dedented = []
    for ln in body:
        if not ln.strip():
            dedented.append('')
        else:
            ws = leading_ws_len(ln)
            dedented.append(ln[min(ws, content_indent):])
    blocks = parse_blocks(dedented)
    item = {'content': None, 'blocks': blocks}
    if blocks and blocks[0]['type'] == 'paragraph':
        item['content'] = blocks[0]['content']
        item['blocks'] = blocks[1:]
    return item, i


def collect_list(lines, i):
    m0 = LIST_ITEM_RE.match(lines[i])
    base_indent = leading_ws_len(lines[i])
    ordered = m0.group('marker')[0].isdigit()
    start = int(m0.group('marker')[:-1]) if ordered else None
    items = []
    n = len(lines)
    while i < n:
        if not lines[i].strip():
            j = i
            while j < n and not lines[j].strip():
                j += 1
            if j < n:
                m = LIST_ITEM_RE.match(lines[j])
                if m and leading_ws_len(lines[j]) == base_indent \
                        and m.group('marker')[0].isdigit() == ordered:
                    i = j
                    continue
            break
        m = LIST_ITEM_RE.match(lines[i])
        if not m or leading_ws_len(lines[i]) != base_indent \
                or m.group('marker')[0].isdigit() != ordered:
            break
        item, i = parse_item(lines, i, base_indent)
        items.append(item)
    return {'type': 'list', 'ordered': ordered, 'start': start, 'items': items}, i


def parse_blocks(lines):
    blocks = []
    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue

        if is_indented(line):
            content = []
            while i < n:
                cur = lines[i]
                if not cur.strip():
                    content.append('')
                    i += 1
                    if i < n and lines[i].strip() and not is_indented(lines[i]):
                        break
                    continue
                if is_indented(cur):
                    content.append(cur[4:] if cur.startswith('    ') else cur[1:])
                    i += 1
                else:
                    break
            blocks.append({'type': 'code', 'language': '',
                           'content': '\n'.join(content).rstrip('\n')})
            continue

        fm = FENCE_RE.match(line)
        if fm:
            fence = fm.group('fence')
            lang = fm.group('lang')
            i += 1
            content = []
            while i < n:
                cm = CLOSE_FENCE_RE.match(lines[i])
                if cm and cm.group('fence')[0] == fence[0] \
                        and len(cm.group('fence')) >= len(fence):
                    break
                content.append(lines[i])
                i += 1
            i += 1
            blocks.append({'type': 'code', 'language': lang,
                           'content': '\n'.join(content)})
            continue

        am = ATX_RE.match(line)
        if am:
            blocks.append({'type': 'heading', 'level': len(am.group(1)),
                           'content': (am.group('text') or '').strip()})
            i += 1
            continue

        if HR_RE.match(stripped):
            blocks.append({'type': 'hr'})
            i += 1
            continue

        if stripped.startswith('>'):
            quote_lines = []
            while i < n:
                cur = lines[i]
                cs = cur.strip()
                if not cs:
                    j = i
                    while j < n and not lines[j].strip():
                        j += 1
                    if j < n and lines[j].strip().startswith('>'):
                        quote_lines.append('')
                        i += 1
                        continue
                    break
                if not cs.startswith('>'):
                    break
                qm = QUOTE_RE.match(cur)
                quote_lines.append(qm.group('content') if qm else '')
                i += 1
            blocks.append({'type': 'quote', 'blocks': parse_blocks(quote_lines)})
            continue

        if LIST_ITEM_RE.match(line):
            lst, i = collect_list(lines, i)
            blocks.append(lst)
            continue

        if '|' in line and i + 1 < n and '-' in lines[i + 1] \
                and TABLE_SEP_RE.match(lines[i + 1]):
            headers = split_row(line)
            i += 2
            rows = []
            while i < n and lines[i].strip() and '|' in lines[i]:
                rows.append(split_row(lines[i]))
                i += 1
            blocks.append({'type': 'table', 'headers': headers, 'rows': rows})
            continue

        para = [line]
        i += 1
        while i < n and lines[i].strip():
            sm = SETEXT_RE.match(lines[i].strip())
            if sm:
                text = ' '.join(x.strip() for x in para)
                blocks.append({'type': 'heading',
                               'level': 1 if sm.group(1)[0] == '=' else 2,
                               'content': text})
                i += 1
                break
            cur = lines[i]
            if (is_indented(cur) or FENCE_RE.match(cur) or ATX_RE.match(cur)
                    or HR_RE.match(cur.strip()) or cur.strip().startswith('>')
                    or LIST_ITEM_RE.match(cur)):
                blocks.append({'type': 'paragraph',
                               'content': ' '.join(x.strip() for x in para)})
                break
            para.append(cur)
            i += 1
        else:
            blocks.append({'type': 'paragraph',
                           'content': ' '.join(x.strip() for x in para)})
    return blocks


# ---------------------------------------------------------------------------
# Renderers
# ---------------------------------------------------------------------------

def render_html(blocks):
    parts = []
    for b in blocks:
        t = b['type']
        if t == 'heading':
            lv = b['level']
            parts.append('<h%d>%s</h%d>' % (lv, inline_to_html(b['content']), lv))
        elif t == 'paragraph':
            parts.append('<p>%s</p>' % inline_to_html(b['content']))
        elif t == 'code':
            lang = b['language']
            cls = ' class="language-%s"' % html_escape(lang) if lang else ''
            parts.append('<pre><code%s>%s</code></pre>' % (cls, html_escape(b['content'])))
        elif t == 'hr':
            parts.append('<hr>')
        elif t == 'quote':
            parts.append('<blockquote>\n' + render_html(b['blocks']) + '\n</blockquote>')
        elif t == 'table':
            head = ''.join('<th>%s</th>' % inline_to_html(h) for h in b['headers'])
            rows = []
            for r in b['rows']:
                rows.append('<tr>' + ''.join('<td>%s</td>' % inline_to_html(c) for c in r) + '</tr>')
            parts.append('<table>\n<thead><tr>%s</tr></thead>\n<tbody>\n%s\n</tbody>\n</table>'
                         % (head, '\n'.join(rows)))
        elif t == 'list':
            tag = 'ol' if b['ordered'] else 'ul'
            start = ' start="%d"' % b['start'] if b['ordered'] and b.get('start', 1) != 1 else ''
            lis = []
            for it in b['items']:
                inner = ''
                if it['content']:
                    inner += '<p>%s</p>' % inline_to_html(it['content'])
                if it['blocks']:
                    inner += render_html(it['blocks'])
                lis.append('<li>%s</li>' % inner)
            parts.append('<%s%s>\n%s\n</%s>' % (tag, start, '\n'.join(lis), tag))
    return '\n'.join(parts)


def build_html_page(blocks, title=None):
    body = render_html(blocks)
    title = title or 'Markdown'
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n'
        '<meta charset="utf-8">\n<meta name="viewport" '
        'content="width=device-width, initial-scale=1">\n'
        '<title>%s</title>\n'
        '<style>\n'
        'body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,'
        'Helvetica,Arial,sans-serif;max-width:860px;margin:2rem auto;'
        'padding:0 1rem;line-height:1.6;color:#1f2328}\n'
        'code{background:#f6f8fa;padding:.15em .35em;border-radius:4px;'
        'font-size:.9em}\n'
        'pre{background:#f6f8fa;padding:1rem;border-radius:6px;overflow:auto}\n'
        'pre code{background:none;padding:0}\n'
        'table{border-collapse:collapse;margin:1rem 0;width:100%%}\n'
        'th,td{border:1px solid #d0d7de;padding:.4rem .6rem;text-align:left}\n'
        'th{background:#f6f8fa}\n'
        'blockquote{border-left:4px solid #d0d7de;margin:.5rem 0;'
        'padding-left:1rem;color:#57606a}\n'
        'img{max-width:100%%}\n'
        '</style>\n</head>\n<body>\n%s\n</body>\n</html>\n'
        % (html_escape(title), body)
    )


def render_txt(blocks):
    parts = []
    for b in blocks:
        t = b['type']
        if t == 'heading':
            parts.append('%s %s' % ('#' * b['level'], inline_to_text(b['content'])))
        elif t == 'paragraph':
            parts.append(inline_to_text(b['content']))
        elif t == 'code':
            if b['language']:
                block = '```%s\n%s\n```' % (b['language'], b['content'])
            else:
                block = '```\n%s\n```' % b['content']
            parts.append(block)
        elif t == 'hr':
            parts.append('---')
        elif t == 'quote':
            inner = render_txt(b['blocks'])
            parts.append('\n'.join('> ' + ln if ln else '>' for ln in inner.split('\n')))
        elif t == 'table':
            width = max(len(b['headers']), max((len(r) for r in b['rows']), default=0))
            colw = [0] * width
            for row in [b['headers']] + b['rows']:
                for idx, cell in enumerate(row):
                    colw[idx] = max(colw[idx], len(cell))
            def fmt(row):
                return '| ' + ' | '.join(cell.ljust(colw[i]) for i, cell in enumerate(row)) + ' |'
            sep = '| ' + ' | '.join('-' * w for w in colw) + ' |'
            lines = [fmt(b['headers']), sep]
            lines.extend(fmt(r) for r in b['rows'])
            parts.append('\n'.join(lines))
        elif t == 'list':
            parts.append(_render_txt_list(b, 0))
    return '\n\n'.join(p for p in parts if p)


def _render_txt_list(lst, depth):
    lines = []
    pad = '  ' * depth
    for idx, it in enumerate(lst['items']):
        bullet = ('%d.' % (lst['start'] + idx)) if lst['ordered'] else '-'
        if it['content']:
            lines.append('%s%s %s' % (pad, bullet, inline_to_text(it['content'])))
        else:
            lines.append('%s%s' % (pad, bullet))
        for sub in it['blocks']:
            if sub['type'] == 'list':
                lines.append(_render_txt_list(sub, depth + 1))
            else:
                lines.append(pad + '  ' + render_txt([sub]))
    return '\n'.join(lines)


def anchor_for(text):
    slug = re.sub(r'[^\w\u4e00-\u9fff -]', '', text.lower())
    slug = re.sub(r'[ -]+', '-', slug).strip('-')
    return slug or 'section'


def render_toc(blocks):
    headings = []
    for b in blocks:
        if b['type'] == 'heading':
            headings.append((b['level'], b['content']))
    if not headings:
        return ''
    min_level = min(lv for lv, _ in headings)
    lines = []
    for lv, text in headings:
        depth = lv - min_level
        lines.append('%s- [%s](#%s)' % ('  ' * depth, text, anchor_for(text)))
    return '\n'.join(lines)


def collect_tables(blocks):
    tables = []
    for b in blocks:
        if b['type'] == 'table':
            tables.append(b)
        elif 'blocks' in b:
            tables.extend(collect_tables(b['blocks']))
        elif b['type'] == 'list':
            for it in b['items']:
                tables.extend(collect_tables(it['blocks']))
    return tables


def to_json(blocks):
    out = []
    for b in blocks:
        t = b['type']
        if t == 'heading':
            out.append({'type': 'heading', 'level': b['level'], 'text': b['content']})
        elif t == 'paragraph':
            out.append({'type': 'paragraph', 'text': b['content']})
        elif t == 'code':
            out.append({'type': 'code', 'language': b['language'], 'text': b['content']})
        elif t == 'hr':
            out.append({'type': 'hr'})
        elif t == 'quote':
            out.append({'type': 'quote', 'children': to_json(b['blocks'])})
        elif t == 'table':
            out.append({'type': 'table', 'headers': b['headers'], 'rows': b['rows']})
        elif t == 'list':
            items = []
            for it in b['items']:
                item = {}
                if it['content']:
                    item['text'] = it['content']
                if it['blocks']:
                    item['children'] = to_json(it['blocks'])
                items.append(item)
            node = {'type': 'list', 'ordered': b['ordered'], 'items': items}
            if b.get('start') is not None and b['start'] != 1:
                node['start'] = b['start']
            out.append(node)
    return out


def write_csv_table(table, out):
    w = csv.writer(out, lineterminator='\n')
    w.writerow(table['headers'])
    for r in table['rows']:
        w.writerow(r)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def read_input(path):
    if path == '-':
        data = sys.stdin.buffer.read()
    else:
        with open(path, 'rb') as f:
            data = f.read()
    if data.startswith(b'\xef\xbb\xbf'):
        data = data[3:]
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        text = data.decode('latin-1')
    return text.replace('\r\n', '\n').replace('\r', '\n')


def main():
    ap = argparse.ArgumentParser(
        description='Convert markdown to html/json/csv/txt/toc '
                    '(zero-dependency, stdlib only).')
    ap.add_argument('input', nargs='?', default='-',
                    help='input markdown file, or "-" to read from stdin')
    ap.add_argument('-f', '--format', default='html',
                    choices=['html', 'json', 'csv', 'txt', 'toc'],
                    help='output format (default: html)')
    ap.add_argument('-o', '--output', default=None,
                    help='output file (default: stdout)')
    ap.add_argument('-t', '--title', default=None,
                    help='document title used in the generated HTML page')
    args = ap.parse_args()

    text = read_input(args.input)
    blocks = parse_blocks(text.split('\n'))
    fmt = args.format

    if fmt == 'html':
        data = build_html_page(blocks, args.title)
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(data)
        else:
            sys.stdout.write(data)
    elif fmt == 'json':
        data = json.dumps(to_json(blocks), ensure_ascii=False, indent=2)
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(data)
        else:
            sys.stdout.write(data)
    elif fmt == 'txt':
        data = render_txt(blocks) + '\n'
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(data)
        else:
            sys.stdout.write(data)
    elif fmt == 'toc':
        data = render_toc(blocks)
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(data)
        else:
            sys.stdout.write(data)
    elif fmt == 'csv':
        tables = collect_tables(blocks)
        if not tables:
            sys.stderr.write('No tables found in input.\n')
            return
        if args.output:
            base, dot, ext = args.output.rpartition('.')
            for idx, tbl in enumerate(tables, start=1):
                name = args.output if idx == 1 else '%s.%d.%s' % (base, idx, ext) if dot else '%s.%d' % (args.output, idx)
                with open(name, 'w', encoding='utf-8', newline='') as f:
                    write_csv_table(tbl, f)
        else:
            buf = io.StringIO()
            for idx, tbl in enumerate(tables):
                if idx:
                    buf.write('\n')
                write_csv_table(tbl, buf)
            sys.stdout.write(buf.getvalue())


if __name__ == '__main__':
    main()