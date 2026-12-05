"""Changing part of a deck that is already written.

A deck used to be changed by writing all of it again: to move one box, every slide went through the model once
more. Here one slide is replaced, added, removed or moved, and one shape of a slide is changed, while the other
slides stay as they are.

To do that the file keeps what each slide was written from (the slide's description as ``pptx_write`` took it)
and the deck's design, in a custom XML part of the package. A slide is built again from its description only
while it is still what that description gave: a print of its shapes (their places, texts and colours) is kept
beside the description, and a slide that was changed by other means (in PowerPoint, or by a text edit) no longer
matches. Such a slide, and every slide of a file that was not written here, is changed directly.

Slides are numbered from 0 here, as ``pptx_read`` numbers them, and every number in one call means the deck as
it was before that call.
"""
from __future__ import annotations

import copy
import hashlib
import json
from xml.etree import ElementTree
from xml.sax.saxutils import escape

from . import drawing, slides

NAMESPACE = 'urn:agent-workbench:deck:1'
MAX_STORED = 3_000_000        # characters of descriptions a file keeps; above that only the design is kept
MAX_SLIDES = 150
_PRINTED = {'off': ('x', 'y'), 'ext': ('cx', 'cy'), 'chOff': ('x', 'y'), 'chExt': ('cx', 'cy'), 'xfrm': ('rot', 'flipH', 'flipV'),
            'srgbClr': ('val',), 'alpha': ('val',), 'prstGeom': ('prst',), 'pt': ('x', 'y'), 'ln': ('w',), 'rPr': ('sz',)}
_EMBED = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed'
_DESIGN_KEYS = ('theme', 'colors', 'fonts', 'aspect', 'template')
FORMS = ('{slide, replace: {a slide as in pptx_write}}, {slide, set: {title, body, ...}} (the fields to change), '
         '{slide, delete: true}, {slide, move_before: n}, {insert_before: n, slides: [...]}, '
         '{slide, shape: "id", set: {x, y, w, h, text, fill, ...}}, {slide, shape: "id", delete: true}, '
         '{slide, add: [shapes]}, {slide, arrange: [steps]}, and the text edit {slide, shape, paragraph, text}')


class EditError(ValueError):
    """A change that cannot be made; the text is for the model."""


# --- what the file remembers --------------------------------------------------------------------

def fingerprint(slide):
    """A print of what a slide shows: places, sizes, texts and colours of its shapes, and its notes."""
    digest = hashlib.sha256()
    for element in slide._element.cSld.iter():
        tag = element.tag.rsplit('}', 1)[-1] if isinstance(element.tag, str) else ''
        if tag == 't':
            digest.update(b't|' + (element.text or '').encode('utf-8') + b'\n')
        elif tag == 'blip':
            # Which picture it is: one that was exchanged since is no longer what the description names.
            try:
                digest.update(b'blip|' + slide.part.related_part(element.get(_EMBED)).sha1.encode('ascii') + b'\n')
            except Exception:                              # linked, not held, or not a picture the library knows
                digest.update(b'blip|?\n')
        elif tag in _PRINTED:
            values = [element.get(key) or '' for key in _PRINTED[tag]]
            digest.update((tag + '|' + '|'.join('' if value == '0' else value for value in values) + '\n').encode('utf-8'))
    if slide.has_notes_slide:
        digest.update(b'notes|' + (slide.notes_slide.notes_text_frame.text or '').encode('utf-8'))
    return digest.hexdigest()


def _store(presentation):
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    for relation in presentation.part.rels.values():
        if relation.reltype == RT.CUSTOM_XML and not relation.is_external:
            blob = relation.target_part.blob or b''
            if NAMESPACE.encode('ascii') in blob[:400]:
                return relation.target_part
    return None


def recall(presentation):
    """{'design': the deck's design as pptx_write took it or None, 'slides': {slide id: {'spec', 'print'}}}."""
    empty = {'design': None, 'slides': {}}
    part = _store(presentation)
    if part is None or b'<!' in part.blob:
        return empty
    try:
        root = ElementTree.fromstring(part.blob)
        data = json.loads(root.text or '')
    except (ElementTree.ParseError, ValueError):
        return empty
    if not isinstance(data, dict) or data.get('v') != 1 or not isinstance(data.get('slides'), dict):
        return empty
    design = data.get('design')
    kept = {}
    for key, record in data['slides'].items():
        if (isinstance(key, str) and key.isdigit() and isinstance(record, dict) and isinstance(record.get('spec'), dict)
                and isinstance(record.get('print'), str)):
            kept[int(key)] = {'spec': record['spec'], 'print': record['print']}
    return {'design': design if isinstance(design, dict) and not set(design) - set(_DESIGN_KEYS) else None, 'slides': kept}


def remember(presentation, design, records):
    """Keep the design and each slide's description in the file. ``records``: {slide id: {'spec', 'print'}}."""
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.opc.package import Part
    from pptx.opc.packuri import PackURI
    data = {'v': 1, 'design': design, 'slides': {str(key): value for key, value in records.items()}}
    text = json.dumps(data, ensure_ascii=True, separators=(',', ':'))
    if len(text) > MAX_STORED:
        text = json.dumps({'v': 1, 'design': design, 'slides': {}}, ensure_ascii=True, separators=(',', ':'))
    blob = f'<awb:deck xmlns:awb="{NAMESPACE}">{escape(text)}</awb:deck>'.encode('ascii')
    part = _store(presentation)
    if part is not None:
        part._blob = blob
        return
    package = presentation.part.package
    part = Part(PackURI(package.next_partname('/customXml/item%d.xml')), 'application/xml', package, blob)
    presentation.part.relate_to(part, RT.CUSTOM_XML)


def after_build(presentation, args, sources):
    """Called by pptx_write: ``sources`` pairs each description with the slides it gave."""
    records = {}
    for raw, made in sources:
        if len(made) == 1:     # a list that went on over several slides is not one slide's description
            records[made[0].slide_id] = {'spec': raw, 'print': fingerprint(made[0])}
    # Of a template only the fact is kept: its masters and layouts are in the file, and where it came from is nobody's business.
    design = {'template': True} if args.get('template') else {key: copy.deepcopy(args[key]) for key in _DESIGN_KEYS if key in args}
    remember(presentation, design, records)


def held(presentation, memory=None):
    """{slide id: description} for the slides that are still what their description gave."""
    memory = recall(presentation) if memory is None else memory
    return {slide.slide_id: memory['slides'][slide.slide_id]['spec'] for slide in presentation.slides
            if slide.slide_id in memory['slides'] and memory['slides'][slide.slide_id]['print'] == fingerprint(slide)}


def spec_of(presentation, index):
    """The description a slide was written from, for a model to change and hand back."""
    count = len(presentation.slides)
    if type(index) is not int or not 0 <= index < count:
        raise EditError(f'spec must be the number of a slide from 0 to {count - 1}, as pptx_read numbers them')
    slide = presentation.slides[index]
    found = held(presentation).get(slide.slide_id)
    if found is None:
        raise EditError(f'the file holds no description for slide {index}: it was not written by pptx_write here, it was one of several '
                        'slides a long list went on over, or it was changed since. Read it with pptx_read and, to change it, '
                        'write it anew with pptx_edit {slide, replace: {...}}')
    return found


# --- the changes --------------------------------------------------------------------------------

def _where(index):
    return f'slide {index} (counted from 0)'


def _walk(items, ident):
    """The list that holds the shape with this id, and its place in it (shapes and the nodes of a flow)."""
    for number, item in enumerate(items if isinstance(items, list) else ()):
        if not isinstance(item, dict):
            continue
        if item.get('id') == ident:
            return items, number
        for key in ('shapes', 'nodes'):
            found = _walk(item.get(key), ident)
            if found:
                return found
    return None


def _out_of_line(raw, ident):
    """Take a shape out of the slide's arrange steps; a step that is left with nothing to do goes too. True: it was in one."""
    steps, found, kept = raw.get('arrange'), False, []
    if not isinstance(steps, list):
        return False
    for step in steps:
        if isinstance(step, dict) and isinstance(step.get('shapes'), list) and (ident in step['shapes'] or step.get('to') == ident):
            found = True
            if step.get('to') == ident:
                continue
            step = {**step, 'shapes': [name for name in step['shapes'] if name != ident]}
            least = 1 if 'to' in step else 3 if 'distribute' in step and 'gap' not in step else 2
            if len(step['shapes']) < least:
                continue
        kept.append(step)
    if kept:
        raw['arrange'] = kept
    else:
        raw.pop('arrange', None)
    return found


def _arrange(changes, index, steps):
    """Put shapes of a canvas slide in line. A slide with its description keeps the steps and is drawn again; on any
    other slide the shapes are moved as they stand, named by their names."""
    slide, where = changes.slide(index), _where(index)
    raw = changes.held.get(slide.slide_id)
    if raw is not None and isinstance(raw.get('shapes'), list) and isinstance(steps, list):
        raw = copy.deepcopy(raw)
        raw['arrange'] = [*(raw.get('arrange') or []), *steps]
        changes.replace(index, raw)
        return
    from pptx.oxml.ns import qn
    from pptx.util import Emu
    emu = drawing.EMU
    named = {}
    for shape in slide.shapes:
        if shape.name and shape._element.tag != qn('p:cxnSp'):
            named[shape.name] = None if shape.name in named else shape       # a name two shapes carry names neither
    named = {name: shape for name, shape in named.items() if shape is not None}
    boxes = {name: [shape.left / emu, shape.top / emu, shape.width / emu, shape.height / emu] for name, shape in named.items()}
    before = {name: list(box) for name, box in boxes.items()}
    high = changes.presentation.slide_height / emu
    try:
        # Units are those of the canvas: the slide is 900 high, whatever its size in inches.
        scaled = {name: [value * 7.5 / high for value in box] for name, box in boxes.items()}
        drawing.arrange_boxes(scaled, steps, (0.0, 0.0, changes.presentation.slide_width / emu * 7.5 / high, 7.5))
    except drawing.DrawingError as exc:
        raise EditError(f'{where}: {exc}') from None
    left = 0
    for name, box in scaled.items():
        box = [value * high / 7.5 for value in box]
        if all(abs(a - b) < 1e-6 for a, b in zip(box, before[name])):
            continue
        shape = named[name]
        shape.left, shape.top, shape.width, shape.height = (Emu(round(value * emu)) for value in box)
        left += _follow(slide, shape)
    changes.held.pop(slide.slide_id, None)
    if left:
        changes.notes.append(f'{where}: {left} connector(s) joined to a moved shape could not be led after it; check them (pptx_view)')


def _prune(items):
    """Take out a group, row, column or grid that was left without shapes: it has nothing to draw."""
    for item in list(items):
        if isinstance(item, dict) and isinstance(item.get('shapes'), list):
            _prune(item['shapes'])
            if not item['shapes']:
                items.remove(item)


def _unlink(items, ident, dropped):
    """Take out what joined the removed shape: connectors to it, and the edges of a flow that name it."""
    for item in list(items if isinstance(items, list) else ()):
        if not isinstance(item, dict):
            continue
        if item.get('type') == 'connector' and ident in (item.get('from'), item.get('to')):
            items.remove(item)
            dropped.append('a connector')
            continue
        if isinstance(item.get('edges'), list):
            kept = [edge for edge in item['edges'] if not (isinstance(edge, (list, tuple)) and ident in edge[:2])
                    and not (isinstance(edge, dict) and ident in (edge.get('from'), edge.get('to')))]
            if len(kept) != len(item['edges']):
                dropped.append(f'{len(item["edges"]) - len(kept)} edge(s) of a flow')
                item['edges'] = kept
        _unlink(item.get('shapes'), ident, dropped)


class _Changes:
    def __init__(self, presentation, build_deck):
        self.presentation, self.build_deck = presentation, build_deck
        self.memory = recall(presentation)
        self.held = held(presentation, self.memory)          # slide id -> description, while it still holds
        self.original = list(presentation.slides)            # numbers mean the deck before this call
        self.ids = [slide.slide_id for slide in self.original]
        self.gone, self.rebuilt, self.deck = set(), {}, None  # rebuilt: original slide id -> the slides that took its place
        self.adjusted, self.to_fix, self.to_polish, self.notes, self.counts = [], [], [], [], {}
        self.text_edits = 0

    # -- finding things
    def slide(self, index, label='slide'):
        if type(index) is not int or not 0 <= index < len(self.original):
            raise EditError(f'{label} must be the number of a slide from 0 to {len(self.original) - 1}, as pptx_read numbers them '
                            '(the numbers of the deck before this call)')
        if self.ids[index] in self.gone:
            raise EditError(f'slide {index} was deleted earlier in this call')
        # A slide that was replaced in this call is now its (first) replacement.
        made = self.rebuilt.get(self.ids[index])
        return made[0] if made else self.original[index]

    def entry(self, slide):
        for entry in self.presentation.slides._sldIdLst:
            if entry.id == slide.slide_id:
                return entry
        raise EditError('a slide of this call is no longer in the deck')

    def count(self, what):
        self.counts[what] = self.counts.get(what, 0) + 1

    # -- building
    def builder(self):
        if self.deck is None:
            self.deck = self.build_deck(self.presentation, self.memory['design'])
        return self.deck

    def build(self, raw, index, before):
        """Draw one description and put its slide(s) before the list entry ``before`` (None: at the end)."""
        deck = self.builder()
        where = _where(index)
        item = slides.slide(raw, index, where=where)
        marks = len(deck.adjusted), len(deck.to_fix), len(deck.to_polish)
        made = deck.add(item, where=where)
        self.adjusted += deck.adjusted[marks[0]:]
        self.to_fix += deck.to_fix[marks[1]:]
        self.to_polish += deck.to_polish[marks[2]:]
        entries = self.presentation.slides._sldIdLst
        for slide in made:
            entry = self.entry(slide)
            entries.remove(entry)
            if before is None:
                entries.append(entry)
            else:
                before.addprevious(entry)
        if len(made) == 1:
            self.held[made[0].slide_id] = deck.stored(raw)
        else:
            self.notes.append(f'{where}: its list went on over {len(made)} slides')
        return made

    def drop(self, slide):
        entry = self.entry(slide)
        self.held.pop(entry.id, None)
        slides.forget_slide(self.presentation, entry)
        self.presentation.part.drop_rel(entry.rId)
        entry.getparent().remove(entry)
        # The library names a new slide's part by the number of slides; with one taken out, that name may be in use.
        # Naming the parts in their order again keeps every name single.
        self.presentation.part.rename_slide_parts([item.rId for item in self.presentation.slides._sldIdLst])

    def replace(self, index, raw):
        slide = self.slide(index)
        made = self.build(raw, index, self.entry(slide))
        self.drop(slide)
        self.rebuilt[self.ids[index]] = made

    def description(self, index, what):
        slide = self.slide(index)
        raw = self.held.get(slide.slide_id)
        if raw is None:
            raise EditError(f'{_where(index)}: {what} needs the description the slide was written from, and the file holds none for it '
                            '(it was not written by pptx_write here, or it was changed since). Write the slide anew with '
                            '{slide, replace: {...}}')
        return copy.deepcopy(raw)


def _object(value, label):
    if not isinstance(value, dict) or not value:
        raise EditError(f'{label} must be an object')
    return value


def _fields(changes, index, values):
    raw = changes.description(index, 'set')
    for key, value in _object(values, 'set').items():
        if value is None:
            raw.pop(key, None)
        else:
            raw[key] = value
    changes.replace(index, raw)
    changes.count('slides_changed')


def _shape_by_description(changes, index, ident, operation):
    """Change a shape in the slide's description and draw the slide again, so that what joins it follows. False: not possible."""
    slide = changes.slide(index)
    raw = changes.held.get(slide.slide_id)
    if raw is None or not isinstance(ident, str) or not isinstance(raw.get('shapes'), list):
        return False
    raw = copy.deepcopy(raw)
    found = _walk(raw['shapes'], ident)
    if found is None:
        return False
    items, number = found
    if 'set' in operation:
        values = _object(operation['set'], 'set')
        for key, value in values.items():
            if value is None:
                items[number].pop(key, None)
            else:
                items[number][key] = value
        if set(values) & {'x', 'y', 'w', 'h'} and _out_of_line(raw, ident):
            # The place said now is the one that counts: the shape leaves the steps that put it in line before.
            changes.notes.append(f'{_where(index)}: "{ident}" was taken out of the slide\'s arrange steps, so that it stays where you put it')
    else:
        del items[number]
        dropped = []
        _unlink(raw['shapes'], ident, dropped)
        _prune(raw['shapes'])
        _out_of_line(raw, ident)
        if dropped:
            changes.adjusted.append(f'{_where(index)}: removed with "{ident}", because they joined it: ' + ', '.join(dropped))
        if not raw['shapes']:
            raise EditError(f'{_where(index)}: "{ident}" is the last shape of this slide; delete the slide instead')
    changes.replace(index, raw)
    return True


def _find_shape(slide, ident, where):
    shapes = list(slide.shapes)
    if type(ident) is int:
        if not 0 <= ident < len(shapes):
            raise EditError(f'{where}: shape must be a number from 0 to {len(shapes) - 1}, as pptx_read numbers them, or the id of a shape')
        return shapes[ident]
    if not isinstance(ident, str) or not ident:
        raise EditError(f'{where}: shape must be the id of a shape, or its number as pptx_read gives it')
    named = [shape for shape in shapes if shape.name == ident]
    if len(named) != 1:
        names = ', '.join(sorted({shape.name for shape in shapes if shape.name})[:20]) or 'none'
        raise EditError(f'{where}: ' + ('more than one shape is' if named else 'no shape is') + f' named "{ident[:40]}" (names on this slide: {names}); '
                        'give its number as pptx_read lists it')
    return named[0]


_DIRECT = ('x', 'y', 'w', 'h', 'rotation', 'text', 'fill', 'line', 'line_width')


def _shape_directly(changes, index, ident, operation):
    """Change the shape as it stands in the file: its place, size, turn, text and colours."""
    from pptx.dml.color import RGBColor
    from pptx.oxml.ns import qn
    from pptx.util import Pt
    slide, where = changes.slide(index), _where(index)
    shape = _find_shape(slide, ident, where)
    changes.held.pop(slide.slide_id, None)   # the slide is no longer what its description gave
    if 'delete' in operation:
        joined = [line for line, _ in _joined(slide, shape)]
        shape._element.getparent().remove(shape._element)
        for line in joined:                                   # a connector that was fixed to it goes with it
            if line.getparent() is not None:
                line.getparent().remove(line)
        if joined:
            changes.adjusted.append(f'{where}: {len(joined)} connector(s) that joined the deleted shape were removed with it')
        return
    values = _object(operation['set'], 'set')
    unknown = set(values) - set(_DIRECT)
    if unknown:
        raise EditError(f'{where}: this shape can be given ' + ', '.join(_DIRECT) + '; not ' + ', '.join(sorted(map(str, unknown))[:8])
                        + '. For anything else write the slide anew with {slide, replace: {...}}')
    unit = changes.presentation.slide_height / 900            # EMU in one canvas unit
    connector = shape._element.tag == qn('p:cxnSp')
    for key, attribute in (('x', 'left'), ('y', 'top'), ('w', 'width'), ('h', 'height')):
        if key in values:
            if connector:
                raise EditError(f'{where}: a connector goes where its two shapes are; move those, or write the slide anew')
            number = drawing._number(values[key], f'{where} {key}', -4000 if key in 'xy' else 1, 4000)
            setattr(shape, attribute, round(number * unit))
    if 'rotation' in values:
        shape.rotation = drawing._number(values['rotation'], f'{where} rotation', -360, 360) % 360
    palette = None
    try:
        colors = changes.builder().colors                # the deck's own: its theme's, or those of its template
        palette = {key: colors[key] for key in drawing.THEME_KEYS}
    except slides.SlideError:
        pass                                             # a file whose design cannot be read takes plain colours only
    for key in ('fill', 'line'):
        if key in values:
            found = drawing.color(values[key], f'{where} {key}', palette) if isinstance(values[key], str) else False
            if found is False:
                raise EditError(f'{where}: {key} must be a colour such as "2563EB" or "none" here; for a gradient write the slide anew')
            target = shape.line.fill if key == 'line' else getattr(shape, 'fill', None)
            if target is None:
                raise EditError(f'{where}: this shape has no {key}')
            if found is None:
                target.background()
            else:
                target.solid()
                target.fore_color.rgb = RGBColor.from_string(found[0])
    if 'line_width' in values:
        shape.line.width = Pt(drawing._number(values['line_width'], f'{where} line_width', .25, 40))
    if 'text' in values:
        _set_text(shape, values['text'], where)
    if set(values) & {'x', 'y', 'w', 'h'}:
        left = _follow(slide, shape)
        if left:
            changes.notes.append(f'{where}: {left} connector(s) joined to the moved shape could not be led after it; check them (pptx_view) '
                                 'or write the slide anew')


def _joined(slide, shape):
    """The connectors fixed to a shape: (connector element, 'a:stCxn' or 'a:endCxn')."""
    from pptx.oxml.ns import qn
    number, found = str(shape.shape_id), []
    for line in slide._element.iter(qn('p:cxnSp')):
        for name in ('a:stCxn', 'a:endCxn'):
            if any(end.get('id') == number for end in line.iter(qn(name))):
                found.append((line, name))
    return found


def _follow(slide, shape):
    """Lead the ends of connectors that are fixed to a moved shape to its new place. Returns how many could not be led."""
    from pptx.oxml.ns import qn
    sides = {'rect': (0, 1, 2, 3), 'roundRect': (0, 1, 2, 3), 'diamond': (0, 1, 2, 3), 'ellipse': (0, 2, 4, 6)}
    geometry = shape._element.find(qn('p:spPr'))
    preset = geometry.find(qn('a:prstGeom')) if geometry is not None else None
    known = sides.get(preset.get('prst')) if preset is not None else None
    lines = {id(connector._element): connector for connector in slide.shapes if connector._element.tag == qn('p:cxnSp')}
    left = 0
    for element, name in _joined(slide, shape):
        connector = lines.get(id(element))
        frame = element.find(qn('p:spPr')).find(qn('a:xfrm'))
        end = next(element.iter(qn(name)))
        if connector is None or known is None or shape.rotation or frame.get('rot') or end.get('idx') not in map(str, known):
            left += 1
            continue
        side = known.index(int(end.get('idx')))                # top, left, bottom, right
        x = shape.left + (shape.width // 2 if side in (0, 2) else 0 if side == 1 else shape.width)
        y = shape.top + (shape.height // 2 if side in (1, 3) else 0 if side == 0 else shape.height)
        if name == 'a:stCxn':
            connector.begin_x, connector.begin_y = x, y
        else:
            connector.end_x, connector.end_y = x, y
    return left


def _set_text(shape, value, where):
    from .harness import _paragraph_text
    lines = drawing._lines(value, f'{where} text') or ['']
    if not shape.has_text_frame:
        raise EditError(f'{where}: this shape carries no text (a table, a chart, a group or a line); write the slide anew')
    body = shape.text_frame._txBody
    paragraphs = list(shape.text_frame.paragraphs)
    for number, line in enumerate(lines):
        if number >= len(paragraphs):
            added = copy.deepcopy(paragraphs[-1]._p)      # set like the paragraph before it
            body.append(added)
            paragraphs = list(shape.text_frame.paragraphs)
        _paragraph_text(paragraphs[number], line)
    for paragraph in paragraphs[len(lines):]:
        body.remove(paragraph._p)


def _add_shapes(changes, index, items):
    slide, where = changes.slide(index), _where(index)
    raw = changes.held.get(slide.slide_id)
    if raw is not None and isinstance(raw.get('shapes'), list) and isinstance(items, list):
        raw = copy.deepcopy(raw)
        raw['shapes'] += items
        changes.replace(index, raw)
        return
    deck = changes.builder()
    try:
        prims, adjusted, to_fix = drawing.canvas(items, deck.colors, deck.width, deck.height, 0.0, deck.picture)
    except drawing.DrawingError as exc:
        raise EditError(f'{where}: {exc}') from None
    drawing.write(deck, slide.shapes, prims)
    changes.held.pop(slide.slide_id, None)
    changes.adjusted += [f'{where}: {note}' for note in adjusted]
    changes.to_fix += [f'{where}: {note}' for note in to_fix]
    changes.notes.append(f'{where}: the shapes were added on top of what the slide holds; connectors can join only the shapes added together')


def _text_edit(changes, operation):
    from .harness import HarnessError, _integer, _paragraph_text
    slide = changes.slide(_integer(operation['slide'], 'slide', 0, len(changes.original) - 1))
    shape = slide.shapes[_integer(operation['shape'], 'shape', 0, len(slide.shapes) - 1)]
    if not shape.has_text_frame:
        raise HarnessError('Selected shape has no text frame')
    paragraphs = shape.text_frame.paragraphs
    _paragraph_text(paragraphs[_integer(operation['paragraph'], 'paragraph', 0, len(paragraphs) - 1)], operation['text'])
    changes.held.pop(slide.slide_id, None)
    changes.text_edits += 1


def apply(presentation, operations, build_deck):
    """Make the changes in their order. Returns what to report beside the saved file."""
    changes = _Changes(presentation, build_deck)
    for operation in operations:
        keys = frozenset(operation)
        try:
            if keys == {'slide', 'shape', 'paragraph', 'text'}:
                _text_edit(changes, operation)
            elif keys == {'slide', 'replace'}:
                changes.replace(_index(changes, operation), _object(operation['replace'], 'replace'))
                changes.count('slides_replaced')
            elif keys == {'slide', 'set'}:
                _fields(changes, _index(changes, operation), operation['set'])
            elif keys == {'slide', 'delete'} and operation['delete'] is True:
                index = _index(changes, operation)
                for slide in changes.rebuilt.get(changes.ids[index]) or [changes.slide(index)]:
                    changes.drop(slide)
                changes.gone.add(changes.ids[index])
                changes.count('slides_deleted')
            elif keys == {'slide', 'move_before'}:
                index = _index(changes, operation)
                anchor = _anchor(changes, operation['move_before'], 'move_before')
                made = changes.rebuilt.get(changes.ids[index]) or [changes.slide(index)]
                for slide in made:
                    entry = changes.entry(slide)
                    if entry is anchor:
                        continue
                    entry.getparent().remove(entry)
                    if anchor is None:
                        presentation.slides._sldIdLst.append(entry)
                    else:
                        anchor.addprevious(entry)
                changes.count('slides_moved')
            elif keys == {'insert_before', 'slides'}:
                anchor = _anchor(changes, operation['insert_before'], 'insert_before')
                new = operation['slides']
                if not isinstance(new, list) or not 1 <= len(new) <= 100:
                    raise EditError('slides must be a list of 1 to 100 slides, each as in pptx_write')
                for raw in new:
                    changes.build(_object(raw, 'each slide'), len(presentation.slides), anchor)
                    changes.count('slides_inserted')
            elif keys in ({'slide', 'shape', 'set'}, {'slide', 'shape', 'delete'}) and operation.get('delete', True) is True:
                index = _index(changes, operation)
                if not _shape_by_description(changes, index, operation['shape'], operation):
                    _shape_directly(changes, index, operation['shape'], operation)
                changes.count('shapes_changed' if 'set' in operation else 'shapes_deleted')
            elif keys == {'slide', 'arrange'}:
                _arrange(changes, _index(changes, operation), operation['arrange'])
                changes.count('slides_arranged')
            elif keys == {'slide', 'add'}:
                _add_shapes(changes, _index(changes, operation), operation['add'])
                changes.count('shapes_added')
            else:
                from .harness import HarnessError
                raise HarnessError('Unsupported PPTX edit operation: ' + json.dumps(sorted(map(str, keys)))[:120]
                                   + '. An operation is one of: ' + FORMS)
        except (slides.SlideError, drawing.DrawingError) as exc:
            raise EditError(str(exc)) from None
        if len(presentation.slides) > MAX_SLIDES:
            raise EditError(f'the deck would hold more than {MAX_SLIDES} slides')
    if not len(presentation.slides):
        raise EditError('a deck needs at least one slide; this call would delete them all')
    presentation.part.rename_slide_parts([item.rId for item in presentation.slides._sldIdLst])
    records = {slide.slide_id: {'spec': changes.held[slide.slide_id], 'print': fingerprint(slide)}
               for slide in presentation.slides if slide.slide_id in changes.held}
    remember(presentation, changes.memory['design'], records)
    result = {'slides': len(presentation.slides), **changes.counts}
    if changes.text_edits:
        result['formatting_note'] = 'Edited paragraphs retain first-run formatting; complex layout is not redesigned.'
    for key, notes in (('adjusted', changes.adjusted), ('to_fix', changes.to_fix), ('to_polish', changes.to_polish), ('notes', changes.notes)):
        if notes:
            result[key] = list(dict.fromkeys(notes))[:40]
    return result


def _index(changes, operation):
    changes.slide(operation['slide'])
    return operation['slide']


def _anchor(changes, value, label):
    """The list entry a slide is put before; None for the end (the number just past the last slide)."""
    count = len(changes.original)
    if type(value) is int and value == count:
        return None
    if type(value) is not int or not 0 <= value < count:
        raise EditError(f'{label} must be the number of a slide from 0 to {count - 1} as pptx_read numbers them, or {count} for the end of the deck')
    return changes.entry(changes.slide(value, label))
