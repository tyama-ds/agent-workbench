"""The skill that comes with the application: the procedure for making and finishing a deck.

- it is the application's own text, listed apart from the skills of the read folders, and needs no folder setting;
- once slides are part of a piece of work, every agent has its text, and the human is told so once;
- what it shows as examples is what pptx_write takes: every example is written here, in every theme.
"""
import asyncio
import json
import re
import sys
from pathlib import Path

import pytest
from pptx import Presentation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workbench import drawing, skills, slides
from workbench.harness import PathHarness, ToolExecutor
from workbench.skills import SkillCatalog

SKILL = skills.BUILTIN_ROOT / 'slide-craft' / 'SKILL.md'
MARK = '--- skill $slide-craft ---'


def examples():
    return [json.loads(block) for block in re.findall(r'```json\n(.*?)```', SKILL.read_text(encoding='utf-8'), re.S)]


def test_the_slide_skill_comes_with_the_application():
    (listed,) = skills.builtin()
    assert listed['name'] == skills.SLIDE_SKILL == 'slide-craft' and listed['builtin'] is True and 'content' not in listed
    assert listed['id'] == skills.builtin_id('slide-craft') and re.fullmatch('[0-9a-f]{64}', listed['sha256'])
    assert 'スライド' in listed['description'] and listed['base_directory'] == ''
    item = skills.builtin_skill('slide-craft')
    data = SKILL.read_bytes()
    assert not data.startswith(b'\xef\xbb\xbf') and b'\r' not in data and item['content'] == data.decode('utf-8')
    # Its text goes into every agent's instructions of a slide work: it stays a few pages, not a book.
    body = skills.body(item['content'])
    assert not body.startswith('---') and body.startswith('# ') and 2000 < len(body) < 8000 and len(data) < 16 * 1024
    assert skills.builtin_skill('nothing-like-this') is None
    # It tells nobody to do what the application does not allow, and names no address.
    assert not re.search(r'https?://|\bcurl\b|パスワード|APIキー', body)


def test_the_skills_of_the_folders_are_listed_as_before(tmp_path):
    empty = SkillCatalog(PathHarness([], []))
    assert empty.public() == {'skills': [], 'errors': []} and empty.prompt() == ''          # nothing new for work without slides
    ident = skills.builtin_id('slide-craft')
    read = empty.read(ident)
    assert read['name'] == 'slide-craft' and '## 4. キャンバスの型' in read['content']
    with pytest.raises(ValueError):
        empty.read('0' * 64)
    # A request can name it like any other skill.
    assert empty.named('スライドは $slide-craft に従って作ってください。') == ([ident], [])
    assert MARK.replace(' ---', '') in empty.named_prompt([ident], []) and 'none: built in' in empty.named_prompt([ident], [])
    # A skill of a read folder with the same name: which one is meant is not guessed, as with any two of one name.
    path = tmp_path / 'skills' / 'mine' / 'SKILL.md'
    path.parent.mkdir(parents=True)
    path.write_text('---\nname: slide-craft\ndescription: My own way.\n---\nMY OWN WAY', encoding='utf-8')
    both = SkillCatalog(PathHarness([str(tmp_path)], []))
    assert [item['name'] for item in both.public()['skills']] == ['slide-craft'] and both.named('$slide-craft') == ([], [])


@pytest.mark.parametrize('theme', sorted(slides.THEMES))
def test_every_example_of_the_skill_is_a_slide_pptx_write_takes(tmp_path, theme):
    found = examples()
    assert len(found) == 4 and all('title' in slide and 'shapes' in slide for slide in found)
    tools = ToolExecutor(PathHarness([str(tmp_path)], [str(tmp_path)]))
    result = tools._execute('pptx_write', {'path': str(tmp_path / 'deck.pptx'), 'expected_sha256': 'missing', 'theme': theme,
                                           'slides': [{'title': '業務改革の提案', 'layout': 'cover', 'subtitle': '2026年12月'}, *found]})
    # As finished as the skill asks a deck to be: nothing wrong, nothing made smaller, nothing left to polish.
    assert result['slides_written'] == 5 and not {'to_fix', 'adjusted', 'to_polish'} & set(result), result
    assert len(Presentation(tmp_path / 'deck.pptx').slides) == 5


def test_what_the_skill_names_exists():
    text = SKILL.read_text(encoding='utf-8')
    table = text.split('## 3.')[1].split('## 4.')[0]
    named = set(re.findall(r'`([a-z_]+)`', table))
    known = set(slides.LAYOUTS) | set(drawing.DIAGRAMS) | {'flow'}
    assert {'kpi', 'chart', 'table', 'two_column', 'image', 'steps', 'timeline', 'tree', 'matrix'} <= named <= known
    for word in ('pptx_write', 'pptx_edit', 'pptx_view', 'to_fix', 'to_polish', 'adjusted', 'arrange'):
        assert f'`{word}`' in text
    for theme in slides.THEMES:
        assert theme in text
    colours = re.search(r'色名（([a-z0-9, ]+)）', text).group(1).split(', ')
    palette = slides.THEMES['paper']
    assert colours and all(colour in palette for colour in colours)
    icons_used = {shape['name'] for slide in examples() for row in slide['shapes'] for column in row.get('shapes', [])
                  for shape in column.get('shapes', []) if shape.get('type') == 'icon'}
    from workbench import icons
    assert icons_used and icons_used <= set(icons.NAMES)


async def test_agents_have_the_skill_once_slides_are_part_of_the_work(tmp_path):
    from test_engine import ScriptClient, configured, reply, settled, start
    systems = []

    class Listing(ScriptClient):
        async def complete(self, profile, messages, tools, system, limits, *, conversation_id=None):
            systems.append(str(system))
            return await super().complete(profile, messages, tools, system, limits, conversation_id=conversation_id)

    client = Listing([])
    engine, work = configured(tmp_path, client)

    def said(run):
        return [event for event in engine.events if event.get('run_id') == run['id'] and event['kind'] == 'skill'
                and '内蔵スキル $slide-craft' in event['text']]
    try:
        # Work that is not about slides: nothing of the skill, and no tool to read skills with.
        client.responses += [reply(calls=[('finish_work', {'summary': '答えました。'})])]
        run, pm = await asyncio.wait_for(start(engine, max_workers=0, task='1 足す 1 は？'), 20)
        await settled(engine)
        assert MARK not in systems[-1] and not said(run) and run['skills'] == {'skills': [], 'errors': []}
        assert 'read_skill' not in {tool['name'] for tool in engine._model_tools(run, pm)}

        # A request for slides: the text is there from the first call, and the human is told once.
        path = str(work / 'deck.pptx')
        client.responses += [reply(calls=[('pptx_write', {'path': path, 'expected_sha256': 'missing', 'theme': 'paper', 'slides': examples()})]),
                             reply(calls=[('finish_work', {'summary': 'スライドを作りました。'})])]
        before = len(systems)
        run, pm = await asyncio.wait_for(start(engine, max_workers=0, task='業務改革の提案スライドを作ってください'), 20)
        await settled(engine)
        assert run['status'] == 'done' and len(systems) - before == 2
        assert all(MARK in system and '## 5. 作って、確かめて、直す' in system and 'name: slide-craft' not in system for system in systems[before:])
        assert systems[before].count(MARK) == 1 and slides.SLIDES_POLICY.strip()[:40] in systems[before]
        assert len(said(run)) == 1
        assert len(Presentation(path).slides) == 4

        # Named in the request, it is with the named skills, and not a second time.
        client.responses += [reply(calls=[('finish_work', {'summary': '確認しました。'})])]
        before = len(systems)
        run, pm = await asyncio.wait_for(start(engine, max_workers=0, task='スライドは $slide-craft に従って作ってください'), 20)
        await settled(engine)
        assert systems[before].count('--- skill $slide-craft') == 1 and MARK not in systems[before] and not said(run)

        # The human names a slide skill of their own: that is the procedure for this deck, and the built-in one stays out.
        own = work / 'skills' / 'modern-slides' / 'SKILL.md'
        own.parent.mkdir(parents=True)
        own.write_text('---\nname: modern-slides\ndescription: 当社のスライドの作り方。\n---\nOUR_OWN_WAY', encoding='utf-8')
        other = work / 'skills' / 'report-docx' / 'SKILL.md'
        other.parent.mkdir(parents=True)
        other.write_text('---\nname: report-docx\ndescription: 報告書の書き方。\n---\nREPORT_WAY', encoding='utf-8')
        client.responses += [reply(calls=[('finish_work', {'summary': '確認しました。'})])]
        before = len(systems)
        run, pm = await asyncio.wait_for(start(engine, max_workers=0, task='$modern-slides の手順でスライドを作ってください'), 20)
        await settled(engine)
        assert 'OUR_OWN_WAY' in systems[before] and '$slide-craft' not in systems[before] and not said(run)
        # A named skill for something else does not stand in for it.
        client.responses += [reply(calls=[('finish_work', {'summary': '確認しました。'})])]
        before = len(systems)
        run, pm = await asyncio.wait_for(start(engine, max_workers=0, task='$report-docx の手順で報告書とスライドを作ってください'), 20)
        await settled(engine)
        assert 'REPORT_WAY' in systems[before] and MARK in systems[before] and len(said(run)) == 1

        # Work in which slides come up later (a pptx tool is used): from then on.
        client.responses += [reply(calls=[('pptx_write', {'path': str(work / 'later.pptx'), 'expected_sha256': 'missing', 'slides': examples()[:1]})]),
                             reply(calls=[('finish_work', {'summary': '作りました。'})])]
        before = len(systems)
        run, pm = await asyncio.wait_for(start(engine, max_workers=0, task='提案を1枚の資料にまとめてください'), 20)
        await settled(engine)
        assert MARK not in systems[before] and MARK in systems[before + 1] and len(said(run)) == 1
    finally:
        await asyncio.wait_for(engine.close(), 20)


async def test_the_settings_screen_lists_it_apart(tmp_path):
    from test_engine import ScriptClient, configured
    engine, _ = configured(tmp_path, ScriptClient([]))
    try:
        value = engine.skill_catalog()
        assert value['skills'] == [] and [item['name'] for item in value['builtin']] == ['slide-craft']
        assert all('content' not in item for item in value['builtin'])
    finally:
        await engine.close()
    page = (Path(__file__).resolve().parents[1] / 'static' / 'app.js').read_text(encoding='utf-8')
    assert 'value.builtin' in page and 'アプリ内蔵' in page
