"""Figures in the tables of saved files, looked up on the PDF page each row cites.

Real-machine case: a table gave "United States 2.0 / 2.1 (p.26)" where page 26 of the report reads
"United States 2.3 2.3 2.3"; the page was right, the quotations all agreed, and nothing looked at
the cells. A row that names a page ("p. N" in one of its cells) is compared with the line of the
same heading on that page.

Only a clear contradiction is a finding: the page has a line that begins with the row's heading and
goes straight on with figures, and the row's figures do not stand in that line in their order.

Where no such line is found (real-machine case: "油需要｜mb/d｜CPS 2050｜114｜p.41｜「114 million barrels
per day…」" against an English report, fifteen rows "not compared"), the row is looked at without its
heading (``support``): by the quotation in the row where there is one, otherwise by its figures and
units. A figure that is neither on the page nor in a quotation that is on the page is a finding of
its own kind (the page has no such number); it is said, and nothing is written into the file for it.
"""
from __future__ import annotations

import io
import re
from decimal import Decimal, InvalidOperation

MAX_ROWS = 80          # rows looked at in one piece of work
MAX_PDF_FIGURES = 10   # figures of the PDF's line that are shown
MISMATCH = '（PDF 値と不一致: p.{page} では {values}）'
_MARKED = '（PDF 値と不一致'

_PAGE = re.compile(r'(?<![A-Za-z0-9])pp?\.?\s*(\d{1,4})(?![\d,.]\d)', re.I)
_NUMBER = re.compile(r'(?<![A-Za-z0-9.,])[-−–]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?![A-Za-z0-9]|[.,]\d)')
_BRACKETS = re.compile(r'[（(\[［][^）)\]］]*[）)\]］]')
_QUOTATION = re.compile(r'[「『"“]([^「」『』"“”\n]{12,400})[」』"”]')
_QUOTE_COLUMN = re.compile(r'引用|原文|quot', re.I)
_UNIT = re.compile(r'[A-Za-zµμ%][A-Za-z0-9µμ%/²³.\-]{0,11}(?: [A-Za-z0-9²³]{1,6})?')
_THOUSANDS = re.compile(r'(?<=\d)[ \u00a0\u202f,](?=\d{3}(?!\d))')
UNIT_REACH = (30, 60)  # characters before and after a figure on the page within which its unit counts as beside it

# Headings of rows in Japanese and how the same heading reads in an English report.
LABELS = {
    '世界': ('World Output', 'World', 'Global'), '世界全体': ('World Output', 'World'), '世界経済': ('World Output', 'World'),
    '先進国': ('Advanced Economies',), '先進国・地域': ('Advanced Economies',), '先進経済': ('Advanced Economies',),
    '新興国': ('Emerging Market and Developing Economies',), '新興国・途上国': ('Emerging Market and Developing Economies',),
    '新興市場国・発展途上国': ('Emerging Market and Developing Economies',),
    '新興市場国と発展途上国': ('Emerging Market and Developing Economies',),
    '米国': ('United States',), 'アメリカ': ('United States',), 'ユーロ圏': ('Euro Area',), 'ドイツ': ('Germany',),
    'フランス': ('France',), 'イタリア': ('Italy',), 'スペイン': ('Spain',), '日本': ('Japan',),
    '英国': ('United Kingdom',), 'イギリス': ('United Kingdom',), 'カナダ': ('Canada',), '中国': ('China',),
    'インド': ('India',), 'ロシア': ('Russia',), 'ブラジル': ('Brazil',), 'メキシコ': ('Mexico',),
    'サウジアラビア': ('Saudi Arabia',), 'ナイジェリア': ('Nigeria',), '南アフリカ': ('South Africa',),
    '韓国': ('Korea',), 'インドネシア': ('Indonesia',), 'トルコ': ('Türkiye', 'Turkey'), 'オーストラリア': ('Australia',),
    'アジア新興国': ('Emerging and Developing Asia',), '欧州新興国': ('Emerging and Developing Europe',),
    '中東・中央アジア': ('Middle East and Central Asia',), 'サブサハラ・アフリカ': ('Sub-Saharan Africa',),
    'サハラ以南アフリカ': ('Sub-Saharan Africa',), 'ラテンアメリカ・カリブ': ('Latin America and the Caribbean',),
    '中南米・カリブ': ('Latin America and the Caribbean',), '世界貿易量': ('World Trade Volume',),
    '石油': ('Oil',), '天然ガス': ('Natural gas',), '石炭': ('Coal',), '原子力': ('Nuclear',), '電力': ('Electricity',),
    '再生可能エネルギー': ('Renewables',), '太陽光': ('Solar PV',), '風力': ('Wind',),
}


def figures(text) -> list:
    """The figures in a text as numbers; a bare year is not a figure."""
    found = []
    for match in _NUMBER.finditer(str(text)):
        token = match.group(0).replace('−', '-').replace('–', '-').replace(',', '')
        try:
            value = Decimal(token)
        except InvalidOperation:
            continue
        if '.' not in token and 1900 <= value <= 2100:
            continue
        found.append(value)
    return found


def _show(values) -> str:
    return ' '.join(str(value) for value in values)   # as written: 2.0 stays 2.0


def headings(label) -> list:
    """How a row's heading may read in the PDF: itself where it is in Latin letters, and its known English forms."""
    plain = ' '.join(_BRACKETS.sub(' ', str(label)).split()).strip(' :：*※')
    found = list(LABELS.get(plain.replace(' ', ''), ()))
    if re.search(r'[A-Za-z]{3}', plain) and plain not in found:
        found.insert(0, plain)
    return found


def tables_of(data: bytes, suffix: str) -> list:
    """The tables of a Word document or of slides: each a list of rows, each row a list of cell texts."""
    if suffix == '.docx':
        from docx import Document
        return [[[cell.text for cell in dict.fromkeys(row.cells)] for row in table.rows]
                for table in Document(io.BytesIO(data)).tables]
    from pptx import Presentation
    return [[[cell.text for cell in row.cells] for row in shape.table.rows]
            for slide in Presentation(io.BytesIO(data)).slides for shape in slide.shapes if shape.has_table]


def cited_rows(table) -> list:
    """The rows of one table that name a page: [(heading, figures, page, detail)].

    The figures are those of the row's own cells; a cell that holds a quotation (in quotation marks, or
    under a header that says so) is not one of them. ``detail`` has those quotations and the units the
    row names (cells without a figure in Latin letters, and what follows a figure in its cell).
    """
    rows = []
    quoting = {index for index, text in enumerate(table[0] if table else []) if _QUOTE_COLUMN.search(text)}
    for cells in table:
        cited = [(index, _PAGE.search(text)) for index, text in enumerate(cells) if index not in quoting
                 and not _QUOTATION.search(text)]
        cited = [(index, match) for index, match in cited if match]
        if not cited or len(cells) < 2:
            continue
        index, match = cited[0]
        label = next((text for place, text in enumerate(cells) if place != index and text.strip()), '')
        values, quotes, units = [], [], []
        for place, text in enumerate(cells):
            if place == index or text == label or not text.strip():
                continue
            quoted = [found.group(1).strip() for found in _QUOTATION.finditer(text)]
            if place in quoting or quoted:
                quotes += quoted or [text.strip().strip('「」『』"“”')]
                continue
            plain = _THOUSANDS.sub('', _BRACKETS.sub(' ', text))   # "40 000" in a cell is one number
            here = figures(plain)
            values += here
            rest = _NUMBER.sub(' ', plain).replace('％', '%').strip() if here or not re.search(r'\d', plain) else ''
            unit = _UNIT.fullmatch(rest)
            if unit and len(units) < 4:
                units.append(rest)
        if label.strip() and values:
            rows.append((label.strip(), values, int(match.group(1)), {'quotes': quotes[:3], 'units': units}))
    return rows


def _fold(text) -> str:
    return ' '.join(str(text).replace('’', "'").replace('‐', '-').replace('‑', '-').casefold().split())


def _quoted(quote, folded_page) -> bool:
    """The quotation stands on the page: each part of it between omission marks, in order."""
    parts = [part.strip(' .,;:') for part in re.split(r'…+|\.{3,}|\[\.\.\.\]', _fold(quote))]
    parts = [part for part in parts if len(part) >= 6]
    position = 0
    for part in parts:
        position = folded_page.find(part, position)
        if position < 0:
            return False
        position += len(part)
    return bool(parts)


def support(values, detail, page_text):
    """A row without its heading: ('ok' | 'present' | 'absent' | 'unknown', 'quote' | 'unit' | '', figures not found, all in the quotation).

    ok: a quotation of the row stands on the page and each figure is in it or on the page; or, without
    a quotation, each figure stands on the page with a unit of the row beside it. present: the figures
    are on the page, and nothing ties them to the row. absent: a figure is neither on the page nor in a
    quotation that is. Thousands written with a space or a comma are read as one number.
    """
    if not values or not page_text:
        return 'unknown', '', [], False
    on_page, folded = set(figures(page_text)) | set(figures(_THOUSANDS.sub('', page_text))), _fold(page_text)
    standing = [quote for quote in detail.get('quotes') or [] if _quoted(quote, folded)]
    in_quotes = {value for quote in standing for value in figures(quote) + figures(_THOUSANDS.sub('', quote))}
    missing = [value for value in values if value not in on_page and value not in in_quotes]
    if missing:
        return 'absent', '', missing, False
    if standing:
        return 'ok', 'quote', [], all(value in in_quotes for value in values)
    units = [unit.casefold() for unit in detail.get('units') or []]
    if units and not detail.get('quotes'):
        texts = [page_text.casefold(), _THOUSANDS.sub('', page_text).casefold()]

        def beside(value):
            for low in texts:
                for found in _NUMBER.finditer(low):
                    if figures(found.group(0)) != [value]:
                        continue
                    around = (low[max(0, found.start() - UNIT_REACH[0]):found.start()] + ' '
                              + low[found.end():found.end() + UNIT_REACH[1]])
                    if any(re.search(r'(?<![a-z0-9])' + re.escape(unit) + r'(?![a-z0-9])', around) for unit in units):
                        return True
            return False
        if all(beside(value) for value in values):
            return 'ok', 'unit', [], False
    return 'present', '', [], False


def _lines_after(text, start):
    """The rest of the line at ``start``, and the lines after it."""
    rest = text[start:].split('\n')
    return rest[0], rest[1:]


def compare(label, values, page_text):
    """('ok' | 'mismatch' | 'unknown', the heading as the PDF has it, the figures of its line)."""
    folded, verdict = page_text.casefold(), ('unknown', '', [])
    for heading in headings(label):
        for match in re.finditer(r'(?<![A-Za-z])' + re.escape(heading.casefold()) + r'(?![A-Za-z])', folded):
            line, following = _lines_after(page_text, match.end())
            line = re.sub(r'^\d{1,2}(?=\s)', '', line)   # a note mark set against the heading ("India2 6.6 …")
            first = _NUMBER.search(line)
            # A line of a table: the heading, then at once its figures (dots, a colon or a note mark between them at most).
            if not first or re.sub(r'[\s.…·:：,\d/]', '', line[:first.start()]):
                continue
            found = figures(line)
            for extra in following[:2]:      # a row that the PDF's text breaks over two lines
                if len(found) >= len(values) or not re.match(r'\s*[-−–]?\d', extra):
                    break
                found += figures(extra)
            joined = figures(_THOUSANDS.sub('', line))   # thousands set apart by a space: "5 600" is one number
            if _within(values, found) or _within(values, joined):
                return 'ok', heading, (found if _within(values, found) else joined)[:MAX_PDF_FIGURES]
            if len(found) >= len(values) and verdict[0] == 'unknown':
                verdict = ('mismatch', heading, found[:MAX_PDF_FIGURES])
    return verdict


def differing(tables_by_file) -> list:
    """Headings that two files give different figures for: [(heading, [(file, figures), (file, figures)])].

    The same heading in two files, in tables that are about the same thing as far as can be told. Where
    the header rows of both tables give years over their columns and share one, the figures under each
    common year are compared, and the heading is said with the year ("米国 2026"). Otherwise, where both
    rows name the same page: figures of which neither list stands, in order, within the other. Another
    measure under the same heading can still be among them: it is said as a difference to look at, not
    as an error.
    """
    seen, found = {}, []
    for name, tables in tables_by_file.items():
        for table in tables:
            columns = {index: match.group(0) for index, text in enumerate(table[0] if table else [])
                       if (match := re.search(r'(?<!\d)(?:19|20)\d{2}(?!\d)', text))}
            for cells in table[1:]:
                label = next((text.strip() for text in cells if text.strip()), '')
                key = ' '.join(_BRACKETS.sub(' ', label).split()).casefold()
                page = next((int(match.group(1)) for match in map(_PAGE.search, cells) if match), None)
                values = [value for text in cells if text.strip() != label
                          for value in figures(_PAGE.sub(' ', _BRACKETS.sub(' ', text)))]
                if not key or not values or re.fullmatch(r'[\d\s.,%-]*', key):
                    continue
                yearly = {year: found_here[0] for index, year in columns.items() if index < len(cells)
                          and (found_here := figures(_PAGE.sub(' ', _BRACKETS.sub(' ', cells[index]))))}
                seen.setdefault(key, {}).setdefault(name, (label, values, page, yearly))
    for rows in seen.values():
        names = list(rows)
        for first in range(len(names)):
            for second in range(first + 1, len(names)):
                (label, a, page_a, years_a), (_, b, page_b, years_b) = rows[names[first]], rows[names[second]]
                common = sorted(set(years_a) & set(years_b))
                if common:
                    found.extend((f'{label} {year}', [(names[first], [years_a[year]]), (names[second], [years_b[year]])])
                                 for year in common if years_a[year] != years_b[year])
                elif page_a is not None and page_a == page_b and not _within(a, b) and not _within(b, a):
                    found.append((label, [(names[first], a), (names[second], b)]))
    return found


def _within(short, long) -> bool:
    position = 0
    for value in short:
        try:
            position = long.index(value, position) + 1
        except ValueError:
            return False
    return True


def mark(data: bytes, suffix: str, items) -> bytes | None:
    """The file with each (heading, page, figures of the PDF) row marked behind its page reference; None if nothing changed."""
    if suffix == '.docx':
        from docx import Document
        document = Document(io.BytesIO(data))
        rows = [list(dict.fromkeys(row.cells)) for table in document.tables for row in table.rows]
        first = lambda cell: cell.paragraphs[0]  # noqa: E731
    else:
        from pptx import Presentation
        document = Presentation(io.BytesIO(data))
        rows = [list(row.cells) for slide in document.slides for shape in slide.shapes if shape.has_table
                for row in shape.table.rows]
        first = lambda cell: cell.text_frame.paragraphs[0]  # noqa: E731
    changed = False
    for cells in rows:
        texts = [cell.text for cell in cells]
        for label, page, values in items:
            cited = next((index for index, text in enumerate(texts)
                          if (found := _PAGE.search(text)) and int(found.group(1)) == page), None)
            if cited is None or label not in [text.strip() for text in texts] or _MARKED in texts[cited]:
                continue
            paragraph = first(cells[cited])
            note = MISMATCH.format(page=page, values=_show(values))
            if paragraph.runs:
                paragraph.runs[-1].text += note
            else:
                paragraph.add_run().text = note
            changed = True
            break
    if not changed:
        return None
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


show = _show
