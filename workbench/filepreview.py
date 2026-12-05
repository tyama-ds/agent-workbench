"""What a saved file looks like, for the person at the screen.

The page shows a file the work saved without the program that belongs to it being started: a document as its
headings, paragraphs and tables, a workbook as its cells, a text as text, a picture as a picture, and a web page
(an "app" made of HTML) inside a frame that is shut off from everything else.

Everything here turns bytes into plain data for the page (texts and lists of texts) or, for a web page, into one
self-contained HTML text. Nothing is executed here, and nothing but the bytes handed in is read.
"""
from __future__ import annotations

import base64
import csv
import io
import os
import re
from urllib.parse import unquote

MAX_TEXT = 300_000            # characters of text one preview carries
MAX_BLOCKS = 2000             # paragraphs and tables of a document
MAX_ROWS, MAX_COLUMNS, MAX_SHEETS = 200, 30, 12
MAX_APP_BYTES = 3_000_000     # a web page with what it includes
TEXT_SUFFIXES = ('.txt', '.md', '.json', '.py', '.js', '.ts', '.css', '.xml', '.yaml', '.yml', '.ini', '.toml', '.log', '.sql',
                 '.sh', '.bat', '.ps1', '.svg', '.jsx', '.tsx', '.c', '.cpp', '.h', '.java', '.go', '.rs', '.rb', '.php', '.r')
TABLE_SUFFIXES = ('.csv', '.tsv')
APP_SUFFIXES = ('.html', '.htm')
PICTURE_SUFFIXES = ('.png', '.jpg', '.jpeg')
SUFFIXES = ('.pptx', '.docx', '.xlsx', *TEXT_SUFFIXES, *TABLE_SUFFIXES, *APP_SUFFIXES, *PICTURE_SUFFIXES)


class PreviewError(ValueError):
    """A file that cannot be shown; the text is for the person at the screen."""


def kind_of(name):
    """'slides', 'document', 'sheets', 'text', 'table', 'app', 'picture' or None, from the name of the file."""
    suffix = os.path.splitext(name.lower())[1]
    return ('slides' if suffix == '.pptx' else 'document' if suffix == '.docx' else 'sheets' if suffix == '.xlsx'
            else 'table' if suffix in TABLE_SUFFIXES else 'app' if suffix in APP_SUFFIXES
            else 'picture' if suffix in PICTURE_SUFFIXES else 'text' if suffix in TEXT_SUFFIXES else None)


def _decode(data):
    for encoding in ('utf-8-sig', 'cp932'):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode('utf-8', 'replace')


def _clip(text, room):
    """(text cut to the room that is left, whether it was cut)."""
    return (text, False) if len(text) <= room else (text[:max(0, room)], True)


def text(data):
    shown, cut = _clip(_decode(data), MAX_TEXT)
    return {'kind': 'text', 'text': shown, 'truncated': cut}


def table(data, name):
    source = _decode(data)
    rows, cut = [], False
    reader = csv.reader(io.StringIO(source, newline=''), delimiter='\t' if name.lower().endswith('.tsv') else ',')
    try:
        for row in reader:
            if len(rows) >= MAX_ROWS:
                cut = True
                break
            cut = cut or len(row) > MAX_COLUMNS
            rows.append([cell[:2000] for cell in row[:MAX_COLUMNS]])
    except csv.Error:
        return text(data)                      # not a table after all: shown as the text it is
    return {'kind': 'table', 'rows': rows, 'truncated': cut}


def document(data):
    """A DOCX in the order it reads: headings, paragraphs, list items and tables."""
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    try:
        source = Document(io.BytesIO(data))
    except Exception:                                  # whatever the library says about a file that is no document
        raise PreviewError('この文書は読み取れませんでした') from None
    blocks, room, cut = [], MAX_TEXT, False
    for child in source.element.body.iterchildren():
        if len(blocks) >= MAX_BLOCKS or room <= 0:
            cut = True
            break
        tag = child.tag.rsplit('}', 1)[-1]
        if tag == 'p':
            paragraph = Paragraph(child, source)
            words = paragraph.text
            if not words.strip():
                continue
            style = (paragraph.style.name if paragraph.style is not None else '') or ''
            level = re.fullmatch(r'(?:Heading|見出し)\s*([1-9])', style)
            words, clipped = _clip(words, room)
            cut, room = cut or clipped, room - len(words)
            if style == 'Title':
                blocks.append({'type': 'heading', 'level': 0, 'text': words})
            elif level:
                blocks.append({'type': 'heading', 'level': int(level.group(1)), 'text': words})
            elif style.startswith(('List', '箇条書き', '段落番号')):
                blocks.append({'type': 'item', 'text': words})
            else:
                blocks.append({'type': 'paragraph', 'text': words})
        elif tag == 'tbl':
            rows = []
            for row in Table(child, source).rows[:MAX_ROWS]:
                cells = [cell.text[:2000] for cell in row.cells[:MAX_COLUMNS]]
                room -= sum(len(cell) for cell in cells)
                rows.append(cells)
            if rows:
                blocks.append({'type': 'table', 'rows': rows})
    return {'kind': 'document', 'blocks': blocks, 'truncated': cut}


def sheets(data):
    """A workbook's cells as they are stored: a formula is shown as its text, nothing is worked out."""
    import openpyxl
    try:
        workbook = openpyxl.load_workbook(io.BytesIO(data), data_only=False, keep_links=False, read_only=True)
    except Exception:                                  # whatever the library says about a file that is no workbook
        raise PreviewError('このブックは読み取れませんでした') from None
    found, room, cut = [], MAX_TEXT, False
    try:
        for name in workbook.sheetnames[:MAX_SHEETS]:
            rows, more = [], False
            for number, row in enumerate(workbook[name].iter_rows(max_col=MAX_COLUMNS + 1, values_only=True)):
                if number >= MAX_ROWS or room <= 0:
                    more = True
                    break
                more = more or (len(row) > MAX_COLUMNS and row[MAX_COLUMNS] is not None)
                cells = ['' if value is None else str(value)[:2000] for value in row[:MAX_COLUMNS]]
                room -= sum(len(cell) for cell in cells)
                rows.append(cells)
            while rows and not any(rows[-1]):
                rows.pop()
            width = max((max((index + 1 for index, cell in enumerate(row) if cell), default=0) for row in rows), default=0)
            found.append({'name': name[:80], 'rows': [row[:width] for row in rows], 'truncated': more})
            cut = cut or more
        cut = cut or len(workbook.sheetnames) > MAX_SHEETS
    finally:
        workbook.close()
    return {'kind': 'sheets', 'sheets': found, 'truncated': cut}


def picture(data):
    """A PNG or JPEG the work saved (a chart, a screenshot), written anew as the page gets it."""
    from . import pictures
    try:
        found = pictures.prepare(data)
    except pictures.PictureError:
        raise PreviewError('この画像は表示できません（PNG か JPEG だけを表示できます）') from None
    form = 'png' if pictures.kind(found['blob']) == 'png' else 'jpeg'
    return {'kind': 'picture', 'format': form, 'width': found['width'], 'height': found['height'],
            'data': base64.b64encode(found['blob']).decode('ascii')}


# --- a web page made by the work ----------------------------------------------------------------

_SCRIPT = re.compile(r'<script\b([^>]*?)\bsrc\s*=\s*(["\'])(.*?)\2([^>]*)>\s*</script\s*>', re.I | re.S)
_LINK = re.compile(r'<link\b[^>]*>', re.I | re.S)
_IMG = re.compile(r'(<img\b[^>]*?\bsrc\s*=\s*)(["\'])(.*?)\2', re.I | re.S)
_ATTR = re.compile(r'\b(rel|href)\s*=\s*(["\'])(.*?)\2', re.I | re.S)
_OUTSIDE = re.compile(r'(?:[a-zA-Z][a-zA-Z0-9+.\-]*:|//|/|\\|#)')


def _local(reference):
    """The relative file a reference names, or None for one that points outside (a web address, a data: text, a root path)."""
    reference = reference.strip()
    if not reference or _OUTSIDE.match(reference) or '\x00' in reference or len(reference) > 500:
        return None
    return unquote(re.split(r'[?#]', reference, maxsplit=1)[0])


def app(data, sibling):
    """A web page with the files of the same work it names put inside it: one text that needs nothing fetched.

    ``sibling(relative path)`` gives the bytes of a file the work saved beside the page, or None. A script, a style
    sheet or a picture that is not such a file (anything on the web above all) is left as it is; the frame the
    page is shown in loads nothing, so it simply stays out. Returns (html, included names, names left out).
    """
    from . import pictures
    source = _decode(data)
    if len(source) > MAX_APP_BYTES:
        raise PreviewError('この HTML は大きすぎてプレビューできません')
    included, left_out, budget = [], [], [MAX_APP_BYTES - len(source)]

    def fetch(reference):
        name = _local(reference)
        if name is None:
            if reference.strip() and not reference.strip().lower().startswith(('data:', '#')):
                left_out.append(reference.strip()[:120])
            return None
        found = sibling(name)
        if found is None or len(found) > budget[0]:
            left_out.append(name[:120])
            return None
        budget[0] -= len(found)
        included.append(name[:120])
        return found

    def script(match):
        found = fetch(match.group(3))
        if found is None:
            return match.group(0)
        return f'<script{match.group(1)}{match.group(4)}>' + _decode(found).replace('</script', '<\\/script') + '</script>'

    def link(match):
        attributes = {name.lower(): value for name, _, value in _ATTR.findall(match.group(0))}
        if 'stylesheet' not in attributes.get('rel', '').lower().split() or 'href' not in attributes:
            return match.group(0)
        found = fetch(attributes['href'])
        if found is None:
            return match.group(0)
        return '<style>' + _decode(found).replace('</style', '<\\/style') + '</style>'

    def image(match):
        if match.group(3).strip().lower().startswith('data:'):
            return match.group(0)
        found = fetch(match.group(3))
        if found is None:
            return match.group(0)
        try:
            ready = pictures.prepare(found)
        except pictures.PictureError:
            included.pop()
            left_out.append(match.group(3).strip()[:120])
            return match.group(0)
        form = 'png' if pictures.kind(ready['blob']) == 'png' else 'jpeg'
        return f'{match.group(1)}"data:image/{form};base64,{base64.b64encode(ready["blob"]).decode("ascii")}"'

    source = _IMG.sub(image, _LINK.sub(link, _SCRIPT.sub(script, source)))
    return source, list(dict.fromkeys(included)), list(dict.fromkeys(left_out))[:20]


def app_policy(scripts):
    """The Content-Security-Policy of the frame a web page is shown in. The page gets an origin of its own that
    nothing else has (sandbox), fetches nothing (default-src 'none'), sends no form and opens no window. Its
    scripts run only when the person at the screen asked for that."""
    return ('sandbox allow-scripts; ' if scripts else 'sandbox; ') + (
        "default-src 'none'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; media-src data: blob:; "
        + ("script-src 'unsafe-inline'; " if scripts else '')
        + "form-action 'none'; base-uri 'none'; frame-ancestors 'self'")
