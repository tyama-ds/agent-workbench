"""The figures of a table row that names a page are looked up on that page of the PDF.

Real-machine case: the document's table gave "米国 2.0 / 2.1", "ユーロ圏 1.2 / 1.1", "中国 4.8 / 4.2" and
"インド 6.6 / 6.2" with "p.26 [printed 10]" in the source column; page 26 of the report reads 2.3 / 2.3,
1.1 / 1.2, 4.5 / 4.0 and 7.0 / 7.0. The page was right and every quotation agreed; nothing looked at the cells.
The slides had the right figures, and a note file told to change them to the wrong ones.
"""
import io
import sys
from decimal import Decimal as D
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workbench import tablecheck
from pdf_fixture import make_pdf
from test_engine import configured, start

TABLE_PAGE = ('Table 1.1. Overview of the World Economic Outlook Projections\n'
              '(Percent change, unless noted otherwise)\n'
              'World Output 3.5 3.1 3.4 0.0 0.1\n'
              'Advanced Economies 2.0 2.1 1.8 0.1 0.0\n'
              'United States 2.3 2.3 2.3 0.3 0.2\n'
              'Euro Area 1.3 1.1 1.2 -0.1 0.0\n'
              'Japan 1.1 0.7 0.7 0.0 0.1\n'
              'China 5.0 4.5 4.0 0.1 -0.2\n'
              'India2 6.6 7.0 7.0 0.4 0.5\n'
              'In the United States, growth of 2.0 percent in 2025 gave way to 2.1 percent.')
REPORT = make_pdf(['World Economic Outlook', 'Executive summary. Global growth is projected at 3.1 percent.', TABLE_PAGE],
                  title='WEO (test)')
HEADER = ['国・地域', '2026', '2027', '出典']
WRONG = [HEADER, ['世界', '3.1', '3.4', 'p.3'], ['米国', '2.0', '2.1', 'p.3 [printed 10]'], ['ユーロ圏', '1.2', '1.1', 'p.3'],
         ['中国', '4.8', '4.2', 'p.3'], ['インド', '6.6', '6.2', 'p.3'], ['ベトナム', '6.0', '6.1', 'p.3'], ['注', '速報値', '', '']]
RIGHT = [HEADER, ['世界', '3.1', '3.4', 'p.3'], ['米国', '2.3', '2.3', 'p.3 [printed 10]'], ['ユーロ圏', '1.1', '1.2', 'p.3'],
         ['中国', '4.5', '4.0', 'p.3'], ['インド', '7.0', '7.0', 'p.3'], ['ベトナム', '0.7', '0.7', 'p.3']]


def test_a_row_is_compared_with_the_line_of_its_heading_on_the_page_it_names():
    compare, figures = tablecheck.compare, tablecheck.figures
    assert compare('米国', [D('2.0'), D('2.1')], TABLE_PAGE)[:2] == ('mismatch', 'United States')
    assert compare('米国', [D('2.3'), D('2.3')], TABLE_PAGE)[0] == 'ok'
    assert compare('ユーロ圏（予測）', [D('1.1'), D('1.2')], TABLE_PAGE)[0] == 'ok'            # a note in brackets is not the heading
    assert compare('ユーロ圏', [D('1.2'), D('1.1')], TABLE_PAGE)[0] == 'mismatch'              # the order is the order of the columns
    assert compare('インド', [D('7.0'), D('7.0')], TABLE_PAGE) == ('ok', 'India', [D('6.6'), D('7.0'), D('7.0'), D('0.4'), D('0.5')])
    assert compare('Japan', [D('0.7')], TABLE_PAGE)[0] == 'ok'                                # a heading in Latin letters as it is
    # Nothing is claimed where nothing is known: a heading the page does not have, or has only in running text.
    assert compare('ベトナム', [D('6.0')], TABLE_PAGE) == ('unknown', '', [])
    assert compare('Vietnam', [D('6.0')], TABLE_PAGE)[0] == 'unknown'
    assert compare('米国', [D('2.0'), D('2.1')], 'In the United States, growth of 2.0 percent gave way to 2.4 percent.')[0] == 'unknown'
    assert compare('米国', [D('2.3'), D('2.3'), D('2.3'), D('0.3'), D('0.2'), D('9.9')], TABLE_PAGE)[0] == 'unknown'   # more figures than the line has
    # A row the PDF's text breaks over two lines.
    assert compare('中国', [D('4.5'), D('4.0')], 'China 5.0\n4.5 4.0 0.1')[0] == 'ok'
    # Figures: signs, thousands, per cent; a bare year is not one.
    assert figures('2026年: 2.3% / −0.1、1,234.5') == [D('2.3'), D('-0.1'), D('1234.5')]
    assert figures('2030 年に 5,600 bcm') == [D('5600')] and figures('第3章') == [D('3')]
    # Which rows are looked at: those that name a page, with a heading and figures.
    assert [row[:3] for row in tablecheck.cited_rows(WRONG)] == [
        ('世界', [D('3.1'), D('3.4')], 3), ('米国', [D('2.0'), D('2.1')], 3), ('ユーロ圏', [D('1.2'), D('1.1')], 3),
        ('中国', [D('4.8'), D('4.2')], 3), ('インド', [D('6.6'), D('6.2')], 3), ('ベトナム', [D('6.0'), D('6.1')], 3)]
    # Thousands set apart by a space, in the PDF's line and in a cell, are one number.
    assert compare('Oil', [D('3100'), D('3200')], 'Oil 3 100 3 200 3 300')[0] == 'ok'
    assert tablecheck.cited_rows([['項目', '値', '出典'], ['石炭', '40 000 Mtce', 'p.48']]) == [
        ('石炭', [D('40000')], 48, {'quotes': [], 'units': ['Mtce']})]
    assert tablecheck.cited_rows([['国', '2026'], ['米国', '2.3']]) == []                       # no page named: not looked at


def test_two_files_that_give_other_figures_for_one_heading_are_told_apart_from_other_measures():
    slides = [['', '2026', '2027'], ['米国', '2.3', '2.3'], ['中国', '4.5', '4.0']]
    document = [['国', '2026', '2027', '出典'], ['米国', '2.0', '2.1', 'p.26'], ['中国', '4.5', '4.0', 'p.26']]
    found = tablecheck.differing({'summary.docx': [document], 'slides.pptx': [slides]})
    assert found == [('米国 2026', [('summary.docx', [D('2.0')]), ('slides.pptx', [D('2.3')])]),
                     ('米国 2027', [('summary.docx', [D('2.1')]), ('slides.pptx', [D('2.3')])])]
    # One file shows fewer years, or one more: the years both show are compared.
    assert tablecheck.differing({'a.docx': [document], 'b.pptx': [[['', '2026'], ['米国', '2.0'], ['中国', '4.5']]]}) == []
    wider = [['国', '2025年', '2026年', '2027年'], ['米国', '2.0', '2.3', '2.1'], ['中国', '5.0', '4.5', '4.0']]
    assert tablecheck.differing({'a.docx': [document], 'b.pptx': [wider]}) == [
        ('米国 2026', [('a.docx', [D('2.0')]), ('b.pptx', [D('2.3')])])]
    # Tables that are not about the same years, and name no common page, are not compared (another measure).
    inflation = [['国', '2024', '2025'], ['米国', '3.0', '2.7']]
    assert tablecheck.differing({'a.docx': [document], 'b.pptx': [inflation]}) == []
    # No years over the columns: rows that name the same page are compared as they stand.
    plain = [['国', '今年', '来年', '出典'], ['米国', '2.0', '2.1', 'p.26']]
    assert tablecheck.differing({'a.docx': [plain], 'b.pptx': [[['国', 'a', 'b', '出典'], ['米国', '2.3', '2.3', 'p.26']]]}) == [
        ('米国', [('a.docx', [D('2.0'), D('2.1')]), ('b.pptx', [D('2.3'), D('2.3')])])]
    assert tablecheck.differing({'a.docx': [document]}) == [] and tablecheck.differing({}) == []


async def saved(engine, run, pm, work, rows, slide_rows=None):
    await engine.execute_tool(run, pm, 'docx_write', {'path': str(work / 'summary.docx'), 'expected_sha256': 'missing',
                                                       'paragraphs': ['世界経済見通しの要約'], 'tables': [rows]})
    if slide_rows:
        await engine.execute_tool(run, pm, 'pptx_write', {'path': str(work / 'slides.pptx'), 'expected_sha256': 'missing',
                                                           'slides': [{'title': '成長率', 'table': slide_rows}]})


BOTH, ONE = '要約を summary.docx に、スライドを slides.pptx に保存して', '要約を summary.docx に保存して'


async def working(tmp_path, task=BOTH, report=REPORT):
    engine, work = configured(tmp_path, None)
    engine.kick = lambda agent: None
    (work / 'weo.pdf').write_bytes(report)
    run, pm = await start(engine, max_workers=0, review=False, task=task)
    pm.pending.clear()
    await engine.execute_tool(run, pm, 'pdf_read', {'path': str(work / 'weo.pdf'), 'first_page': 1, 'last_page': 3})
    return engine, work, run, pm


async def test_rows_that_the_cited_page_does_not_bear_out_are_sent_back_once_and_then_marked(tmp_path):
    from docx import Document
    engine, work, run, pm = await working(tmp_path)
    try:
        await saved(engine, run, pm, work, WRONG, [['', '2026', '2027'], ['米国', '2.3', '2.3'], ['中国', '4.5', '4.0']])
        back = await engine.execute_tool(run, pm, 'finish_work', {'summary': '完成しました。'})
        assert back['ok'] is False and back['code'] == 'table_values_review'
        text = back['error']
        assert '- summary.docx の表「米国」: 2.0 2.1（p.3） → PDF の p.3 では United States 2.3 2.3 2.3 0.3 0.2' in text
        for label, heading in (('ユーロ圏', 'Euro Area 1.3 1.1 1.2'), ('中国', 'China 5.0 4.5 4.0'), ('インド', 'India 6.6 7.0 7.0')):
            assert f'「{label}」' in text and heading in text
        assert '「世界」' not in text                                           # agrees
        # No line of that heading, and the figures are not on the page at all: said, as another kind of finding.
        assert '- summary.docx の表「ベトナム」: 6.0 6.1（p.3） → p.3 に 6.0 6.1 が見つかりません' in text
        assert 'neither on that page of the PDF nor in a quotation of the row' in text
        assert '「米国 2026」: summary.docx は 2.0 ／ slides.pptx は 2.3' in text and '「中国 2027」: summary.docx は 4.2 ／ slides.pptx は 4.0' in text
        assert 'Do not finish yet' in text and 'never one file with a wrong figure of another' in text
        said = [row['text'] for row in engine.events if row['kind'] == 'review']
        assert said == ['表の数値の照合: PDF と一致しない行 4 件、そのページに数値が見つからない行 1 件、'
                        'ファイル間で食い違う項目 4 件があるため、PM に差し戻しました（1 回）']
        # Finished again without correcting: the rows are marked in the file, and the result says which.
        done = await engine.execute_tool(run, pm, 'finish_work', {'summary': '完成しました。'})
        assert done.get('ok') is not False
        assert 'ページ番号のある行 6 件' in done['summary'] and '一致 1 件、不一致 4 件、そのページに数値が見つからない行 1 件。' in done['summary']
        assert 'ファイルには印を付けていません' in done['summary']
        assert 'アプリが次のファイルの該当行に「（PDF 値と不一致: …）」を付けました' in done['summary']
        assert '同じ見出しの行の数値が、ファイルの間で異なります' in done['summary']
        table = Document(io.BytesIO((work / 'summary.docx').read_bytes())).tables[0]
        cells = {row.cells[0].text: row.cells[3].text for row in table.rows}
        assert cells['米国'] == 'p.3 [printed 10]（PDF 値と不一致: p.3 では 2.3 2.3 2.3 0.3 0.2）'
        assert cells['インド'].endswith('（PDF 値と不一致: p.3 では 6.6 7.0 7.0 0.4 0.5）')
        assert cells['世界'] == 'p.3' and cells['ベトナム'] == 'p.3'             # a row that agrees is left alone; so is one whose figures the page lacks
        assert len([row for row in engine.events if row['kind'] == 'review']) == 1
    finally:
        await engine.close()


async def test_corrected_rows_end_without_a_mark(tmp_path):
    from docx import Document
    engine, work, run, pm = await working(tmp_path, ONE)
    try:
        await saved(engine, run, pm, work, WRONG)
        back = await engine.execute_tool(run, pm, 'finish_work', {'summary': '完成しました。'})
        assert back['code'] == 'table_values_review'
        read = await engine.execute_tool(run, pm, 'docx_read', {'path': str(work / 'summary.docx')})
        await engine.execute_tool(run, pm, 'docx_write', {'path': str(work / 'summary.docx'), 'expected_sha256': read['sha256'],
                                                           'paragraphs': ['世界経済見通しの要約'], 'tables': [RIGHT]})
        pm.pending.clear()
        done = await engine.execute_tool(run, pm, 'finish_work', {'summary': '表を PDF に合わせて直しました。'})
        assert done.get('ok') is not False
        assert '一致 5 件、不一致 0 件、数値がそのページにあることだけ確認 1 件（行の見出し・引用・単位では照合できない行）。' in done['summary']
        assert '一致しません' not in done['summary'] and '付けました' not in done['summary']
        table = Document(io.BytesIO((work / 'summary.docx').read_bytes())).tables[0]
        assert all('不一致' not in cell.text for row in table.rows for cell in row.cells)
    finally:
        await engine.close()


async def test_a_table_that_agrees_or_names_no_page_holds_nobody_back(tmp_path):
    engine, work, run, pm = await working(tmp_path)
    try:
        await saved(engine, run, pm, work, RIGHT, [['', '2026', '2027'], ['米国', '2.3', '2.3']])
        done = await engine.execute_tool(run, pm, 'finish_work', {'summary': '完成しました。'})
        assert done.get('ok') is not False and '一致 5 件、不一致 0 件' in done['summary'] and '異なります' not in done['summary']
    finally:
        await engine.close()
    (tmp_path / 'second').mkdir()
    engine, work, run, pm = await working(tmp_path / 'second', ONE)
    try:
        await saved(engine, run, pm, work, [['国', '2026'], ['米国', '2.0']])          # no page named in any row
        done = await engine.execute_tool(run, pm, 'finish_work', {'summary': '完成しました。'})
        assert done.get('ok') is not False and 'ページ番号のある行' not in done['summary']
    finally:
        await engine.close()


async def test_files_the_request_does_not_name_are_listed_in_the_result(tmp_path):
    """Real-machine case: two note files lay beside the document and the slides; nothing in the result named them."""
    from workbench.engine import FILE_OPERATION_POLICY
    assert 'Do not save working notes' in FILE_OPERATION_POLICY and '*_fixnote.txt' in FILE_OPERATION_POLICY
    engine, work, run, pm = await working(tmp_path)
    try:
        right = [['', '2026', '2027', '出典'], ['米国', '2.3', '2.3', 'p.3']]
        await saved(engine, run, pm, work, right, [['', '2026', '2027'], ['米国', '2.3', '2.3']])
        assert engine._unrequested_files(run) == [] and engine._unrequested_footer(run) == ''
        for name in ('summary_fixnote.txt', 'slides_fixed.txt'):
            await engine.execute_tool(run, pm, 'write_text', {'path': str(work / name), 'text': 'note', 'expected_sha256': 'missing'})
        # A PDF saved as downloaded (pdf_save keeps this record) is a copy of the source, not a note.
        run.setdefault('_pdf_saved', {})['0' * 64] = str(work / 'copy.pdf')
        engine._outputs_saved(run, str(work / 'copy.pdf'))
        done = await engine.execute_tool(run, pm, 'finish_work', {'summary': '完成しました。'})
        assert done.get('ok') is not False
        assert ('【アプリの確認】依頼外のファイル: 依頼文に名前のないファイルが、成果物と同じフォルダーに 2 件保存されています: '
                'summary_fixnote.txt、slides_fixed.txt。') in done['summary']
        assert 'copy.pdf' not in done['summary'].split('依頼外のファイル')[1].split('。')[0]
    finally:
        await engine.close()


async def test_a_work_whose_request_names_no_file_lists_none(tmp_path):
    engine, work, run, pm = await working(tmp_path, task='Summarize the report in a note.')
    try:
        await engine.execute_tool(run, pm, 'write_text', {'path': str(work / 'note.txt'), 'text': 'note', 'expected_sha256': 'missing'})
        assert engine._unrequested_footer(run) == ''
    finally:
        await engine.close()


ENERGY_PAGE = ('Oil demand in the Current Policies Scenario\n'
               'Global oil demand rises to 114 million barrels per day by 2050 in the CPS, with no peak before then.\n'
               'Natural gas demand reaches 5 600 bcm in 2050, and electricity demand 40 000 TWh.\n'
               'Renewables provide 40% of generation by 2035.')
ENERGY = make_pdf(['World Energy Outlook', 'Executive summary.', ENERGY_PAGE], title='WEO energy (test)')
ENERGY_HEADER = ['項目', '単位', 'シナリオ・年', '値', '出典', '原文']
ENERGY_ROWS = [ENERGY_HEADER,
               ['油需要', 'mb/d', 'CPS 2050', '114', 'p.3', '「114 million barrels per day by 2050 in the CPS…」'],
               ['ガス需要', 'bcm', 'CPS 2050', '5,600', 'p.3', ''],
               ['電力需要', 'TWh', 'CPS 2050', '40 000', 'p.3', ''],
               ['再エネ比率', '%', '2035', '40', 'p.3', ''],
               ['石炭需要', 'Mtce', 'CPS 2050', '5 600', 'p.3', '']]


def test_a_row_whose_heading_the_page_does_not_have_is_looked_at_by_its_quotation_or_its_figures_and_units():
    """Real-machine case: fifteen rows like "油需要｜mb/d｜CPS 2050｜114｜p.41｜「114 million barrels per day…」"
    against an English report: all "not compared", because the heading is Japanese."""
    rows = {row[0]: row for row in tablecheck.cited_rows(ENERGY_ROWS)}
    assert rows['油需要'][1:] == ([D('114')], 3, {'quotes': ['114 million barrels per day by 2050 in the CPS…'], 'units': ['mb/d']})
    assert rows['ガス需要'][1] == [D('5600')] and rows['電力需要'][1] == [D('40000')]      # the scenario's year is not a figure
    support = lambda name, page=ENERGY_PAGE: tablecheck.support(rows[name][1], rows[name][3], page)   # noqa: E731
    assert tablecheck.compare('油需要', rows['油需要'][1], ENERGY_PAGE)[0] == 'unknown'
    # The quotation stands on the page (up to its omission mark) and holds the figure.
    assert support('油需要') == ('ok', 'quote', [], True)
    # No quotation: the figure stands on the page with the row's unit beside it ("5 600 bcm" is one number).
    assert support('ガス需要') == ('ok', 'unit', [], False) and support('電力需要') == ('ok', 'unit', [], False)
    assert support('再エネ比率') == ('ok', 'unit', [], False)
    # The figure is on the page, but not with that unit: only that much is known.
    assert support('石炭需要') == ('present', '', [], False)
    # The figure is not on the page: neither as a number nor in the quotation.
    wrong = dict(rows['油需要'][3], quotes=['120 million barrels per day by 2050 in the CPS'])
    assert tablecheck.support([D('120')], wrong, ENERGY_PAGE) == ('absent', '', [D('120')], False)
    assert tablecheck.support([D('999')], {'quotes': [], 'units': ['TWh']}, ENERGY_PAGE) == ('absent', '', [D('999')], False)
    # A quotation that stands on the page, and a figure of the row that is elsewhere on the page.
    assert tablecheck.support([D('40')], rows['油需要'][3], ENERGY_PAGE) == ('ok', 'quote', [], False)
    assert tablecheck.support([D('114')], rows['油需要'][3], '') == ('unknown', '', [], False)
    # A cell under a header that says "原文" is a quotation without quotation marks; its figures are not the row's.
    plain = tablecheck.cited_rows([ENERGY_HEADER, ['油需要', 'mb/d', 'CPS 2050', '114', 'p.3', 'rises to 114 million barrels per day by 2050']])
    assert plain[0][1] == [D('114')] and plain[0][3]['quotes'] == ['rises to 114 million barrels per day by 2050']


async def test_rows_with_japanese_headings_are_compared_by_quotation_and_unit(tmp_path):
    engine, work, run, pm = await working(tmp_path, ONE, ENERGY)
    try:
        await saved(engine, run, pm, work, ENERGY_ROWS)
        done = await engine.execute_tool(run, pm, 'finish_work', {'summary': '完成しました。'})
        assert done.get('ok') is not False
        assert ('ページ番号のある行 5 件を、この作業で読んだ PDF のそのページと照合しました: 一致 4 件（うち 4 件は、行の見出しではなく、'
                '行の引用、または数値と単位で照合）、不一致 0 件、数値がそのページにあることだけ確認 1 件') in done['summary']
        assert '見つかりません' not in done['summary'] and not [row for row in engine.events if row['kind'] == 'review']
    finally:
        await engine.close()
    (tmp_path / 'second').mkdir()
    engine, work, run, pm = await working(tmp_path / 'second', ONE, ENERGY)
    try:
        rows = [ENERGY_HEADER, ['油需要', 'mb/d', 'CPS 2050', '120', 'p.3', '「114 million barrels per day by 2050 in the CPS…」'],
                ['ガス需要', 'bcm', 'CPS 2050', '5,600', 'p.2', '']]
        await saved(engine, run, pm, work, rows)
        back = await engine.execute_tool(run, pm, 'finish_work', {'summary': '完成しました。'})
        assert back['ok'] is False and back['code'] == 'table_values_review'
        assert '- summary.docx の表「油需要」: 120（p.3） → p.3 に 120 が見つかりません' in back['error']
        assert '- summary.docx の表「ガス需要」: 5600（p.2） → p.2 に 5600 が見つかりません' in back['error']       # the wrong page
        done = await engine.execute_tool(run, pm, 'finish_work', {'summary': '完成しました。'})
        assert done.get('ok') is not False and 'そのページに数値が見つからない行 2 件' in done['summary']
        assert '付けました' not in done['summary']                                    # nothing is written into the file for it
    finally:
        await engine.close()
