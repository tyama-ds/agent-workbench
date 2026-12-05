"""A picture of one slide, drawn by the application itself.

PowerPoint is not started and nothing is sent anywhere: the slide's shapes are read from the file and drawn
with the image library the slide library already brings. The picture is for two readers. A person sees what
was made without opening the file, and a model that can look at pictures sees where its shapes ended up, which
it cannot tell from numbers alone.

It is an approximation. Text is set in a font found on this computer, so a line may break at another place than
in PowerPoint; a chart is drawn in a simple form; a picture inside the file is shown as a grey box (its bytes are
not decoded here). The outlines, places, colours and the order of the shapes are those of the file.
"""
from __future__ import annotations

import contextvars
import io
import math
import os
import unicodedata
from pathlib import Path

from . import decktheme

WIDTH = 1280                 # pixels of the picture's longer side
SMOOTH = 2                   # drawn this much larger and then made smaller, for smooth edges
MAX_DRAWN = 3000             # shapes of one slide that are drawn; the rest is left out and counted
DEFAULT_FILL, DEFAULT_LINE, DEFAULT_TEXT = '4F81BD', '385D8A', '000000'
SCHEME = decktheme.scheme_of(None)      # the colours a file is drawn in when its theme cannot be read
# Fonts by family, the first that is installed is used: (regular, bold or None). A family without a bold file is
# drawn bold by a thicker stroke, so that Japanese text never falls to a bold font that has no Japanese letters.
_FAMILIES = (('YuGothM.ttc', 'YuGothB.ttc'), ('meiryo.ttc', 'meiryob.ttc'), ('msgothic.ttc', None),
             ('NotoSansCJK-Regular.ttc', 'NotoSansCJK-Bold.ttc'), ('NotoSansCJKjp-Regular.otf', 'NotoSansCJKjp-Bold.otf'),
             ('NotoSansJP-Regular.otf', 'NotoSansJP-Bold.otf'), ('ipagp.ttf', None), ('ipag.ttf', None), ('TakaoPGothic.ttf', None),
             ('VL-PGothic-Regular.ttf', None), ('wqy-zenhei.ttc', None), ('Hiragino Sans GB.ttc', None), ('AppleGothic.ttf', None),
             ('DejaVuSans.ttf', 'DejaVuSans-Bold.ttf'), ('arial.ttf', 'arialbd.ttf'))
MAX_PICTURE_BYTES, MAX_PICTURE_PIXELS = 20_000_000, 40_000_000      # a picture inside the file that is larger stays a grey box
_fonts: dict = {}
_files: dict = {}
# What the slide being drawn inherits: the colours of its theme, the presentation it is part of, its number.
_scheme: contextvars.ContextVar = contextvars.ContextVar('scheme', default=None)
_deck: contextvars.ContextVar = contextvars.ContextVar('deck', default=None)
_number: contextvars.ContextVar = contextvars.ContextVar('number', default=None)


class ViewError(ValueError):
    """The slide cannot be pictured; the text is for the model and the person."""


# --- fonts ------------------------------------------------------------------------------------

def _font_file(bold):
    """The font file to draw with (the bold one of the same family, when it has one), or None. Looked up once."""
    if 'family' not in _files:
        if os.name == 'nt':
            folders = [Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts']
            if os.environ.get('LOCALAPPDATA'):
                folders.append(Path(os.environ['LOCALAPPDATA']) / 'Microsoft' / 'Windows' / 'Fonts')

            def find(name):
                return next((str(folder / name) for folder in folders if (folder / name).is_file()), None)
        else:
            index = {}
            for folder in ('/usr/share/fonts', '/usr/local/share/fonts', '/System/Library/Fonts', '/Library/Fonts', str(Path.home() / '.fonts')):
                for root, _, files in os.walk(folder):
                    for name in files:
                        index.setdefault(name, os.path.join(root, name))
                    if len(index) > 20000:
                        break
            find = index.get
        _files['family'] = next(((find(regular), find(bold_name) if bold_name else None) for regular, bold_name in _FAMILIES if find(regular)), (None, None))
    return _files['family'][1 if bold else 0]


def _font(pixels, bold=False):
    """(font, has its own bold): a font of this height. Without any installed font, the library's built-in one."""
    from PIL import ImageFont
    pixels = max(4, int(round(pixels)))
    key = (pixels, bold)
    if key not in _fonts:
        if len(_fonts) > 400:
            _fonts.clear()
        path, real = _font_file(bold), bold
        if path is None and bold:
            path, real = _font_file(False), False   # drawn bold by a thicker stroke
        try:
            _fonts[key] = (ImageFont.truetype(path, pixels) if path else ImageFont.load_default(pixels), real)
        except (OSError, TypeError, ValueError):
            _fonts[key] = (ImageFont.load_default(), False)
    return _fonts[key]


# --- colours ----------------------------------------------------------------------------------

def _rgb(value):
    return tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))


def _colour(holder):
    """(RRGGBB, opacity) of the colour element inside ``holder`` (a fill, a line's fill, a gradient stop), or None."""
    return decktheme.colour(holder, _scheme.get() or SCHEME)


def _fill(properties, styled):
    """None, {'color', 'alpha'} or {'stops', 'angle', 'radial'} from a shape's properties."""
    from pptx.oxml.ns import qn
    if properties is not None:
        if properties.find(qn('a:noFill')) is not None:
            return None
        solid = properties.find(qn('a:solidFill'))
        if solid is not None:
            found = _colour(solid)
            return {'color': found[0], 'alpha': found[1]} if found else None
        gradient = properties.find(qn('a:gradFill'))
        if gradient is not None:
            stops = []
            for stop in gradient.iter(qn('a:gs')):
                found = _colour(stop)
                try:
                    position = int(stop.get('pos') or 0) / 100000
                except ValueError:
                    position = 0.0
                if found:
                    stops.append((min(1.0, max(0.0, position)), found[0], found[1]))
            if len(stops) >= 2:
                line = gradient.find(qn('a:lin'))
                try:
                    angle = int(line.get('ang') or 0) / 60000 if line is not None else 90.0
                except ValueError:
                    angle = 90.0
                return {'stops': sorted(stops), 'angle': angle, 'radial': gradient.find(qn('a:path')) is not None}
            if stops:
                return {'color': stops[0][1], 'alpha': stops[0][2]}
        if properties.find(qn('a:pattFill')) is not None or properties.find(qn('a:blipFill')) is not None:
            return {'color': 'C0C0C0', 'alpha': 1.0}
    return {'color': DEFAULT_FILL, 'alpha': 1.0} if styled else None


def _line(properties, styled):
    """None or {'color', 'width' (EMU), 'dash', 'head', 'tail'} from a shape's properties."""
    from pptx.oxml.ns import qn
    line = properties.find(qn('a:ln')) if properties is not None else None
    if line is None:
        return {'color': DEFAULT_LINE, 'width': 9525, 'dash': 'solid', 'head': False, 'tail': False} if styled else None
    if line.find(qn('a:noFill')) is not None:
        return None
    found = _colour(line.find(qn('a:solidFill')))
    if found is None and not styled:
        found = ('000000', 1.0) if line.get('w') else None
    if found is None and not styled:
        return None
    try:
        width = int(line.get('w') or 9525)
    except ValueError:
        width = 9525
    dash = line.find(qn('a:prstDash'))
    kind = (dash.get('val') if dash is not None else 'solid') or 'solid'
    ends = [line.find(qn(name)) is not None and line.find(qn(name)).get('type') not in (None, 'none') for name in ('a:headEnd', 'a:tailEnd')]
    return {'color': found[0] if found else DEFAULT_LINE, 'width': width,
            'dash': 'solid' if kind == 'solid' else 'dot' if 'ot' in kind and 'ash' not in kind.lower().replace('dashdot', '') else 'dash',
            'head': ends[0], 'tail': ends[1]}


# --- outlines ---------------------------------------------------------------------------------

def _arc(cx, cy, rx, ry, start, end, steps=12):
    return [(cx + rx * math.cos(math.radians(start + (end - start) * index / steps)),
             cy + ry * math.sin(math.radians(start + (end - start) * index / steps))) for index in range(steps + 1)]


def _curve(p0, p1, p2, p3, steps=14):
    return [((1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * p1[0] + 3 * (1 - t) * t * t * p2[0] + t ** 3 * p3[0],
             (1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * p1[1] + 3 * (1 - t) * t * t * p2[1] + t ** 3 * p3[1])
            for t in (index / steps for index in range(1, steps + 1))]


def _unit(points):
    return [([(x, y) for x, y in points], True)]


def preset(name, w, h, adjust=None):
    """The outline of a named shape in a frame of this size: [(points, closed), ...]. Unknown names are a rectangle."""
    s = min(w, h)

    def scaled(points):
        return [([(x * w, y * h) for x, y in points], True)]

    if name in {'ellipse', 'flowChartConnector'}:
        return [(_arc(w / 2, h / 2, w / 2, h / 2, 0, 360, 56)[:-1], True)]
    if name in {'roundRect', 'flowChartAlternateProcess', 'flowChartTerminator'}:
        r = min(s / 2, s * (adjust if adjust is not None else (.5 if name == 'flowChartTerminator' else .16667)))
        return [(_arc(r, r, r, r, 180, 270, 8) + _arc(w - r, r, r, r, 270, 360, 8) + _arc(w - r, h - r, r, r, 0, 90, 8) + _arc(r, h - r, r, r, 90, 180, 8), True)]
    if name == 'triangle':
        return scaled([(.5, 0), (1, 1), (0, 1)])
    if name == 'rtTriangle':
        return scaled([(0, 0), (1, 1), (0, 1)])
    if name in {'diamond', 'flowChartDecision'}:
        return scaled([(.5, 0), (1, .5), (.5, 1), (0, .5)])
    if name in {'parallelogram', 'flowChartInputOutput'}:
        d = min(w, s * (adjust if adjust is not None else .25)) / w if w else 0
        return scaled([(d, 0), (1, 0), (1 - d, 1), (0, 1)])
    if name == 'trapezoid':
        d = min(w / 2, s * (adjust if adjust is not None else .25)) / w if w else 0
        return scaled([(d, 0), (1 - d, 0), (1, 1), (0, 1)])
    if name == 'pentagon':
        return scaled([(.5, 0), (1, .382), (.809, 1), (.191, 1), (0, .382)])
    if name == 'hexagon':
        d = min(w / 2, s * (adjust if adjust is not None else .25)) / w if w else 0
        return scaled([(d, 0), (1 - d, 0), (1, .5), (1 - d, 1), (d, 1), (0, .5)])
    if name == 'octagon':
        dx, dy = (s * .29289 / w if w else 0), (s * .29289 / h if h else 0)
        return scaled([(dx, 0), (1 - dx, 0), (1, dy), (1, 1 - dy), (1 - dx, 1), (dx, 1), (0, 1 - dy), (0, dy)])
    if name == 'star5':
        points = []
        for index in range(10):
            radius = .5 if index % 2 == 0 else .191
            angle = math.radians(-90 + index * 36)
            points.append((.5 + radius * math.cos(angle) * 1.051, .553 + radius * math.sin(angle) * 1.106))
        return scaled(points)
    if name == 'heart':
        points = [(.5, .25)] + _curve((.5, .25), (.6, 0), (1.0, .02), (1.0, .32), 10) + _curve((1.0, .32), (1.0, .62), (.68, .8), (.5, 1.0), 10) \
            + _curve((.5, 1.0), (.32, .8), (0, .62), (0, .32), 10) + _curve((0, .32), (0, .02), (.4, 0), (.5, .25), 10)
        return scaled(points)
    if name == 'cloud':
        points = []
        for cx, cy, rx, ry, a, b in ((.22, .42, .2, .26, 110, 290), (.42, .26, .2, .24, 190, 340), (.68, .28, .2, .24, 215, 20),
                                     (.84, .52, .16, .24, 290, 80), (.64, .74, .22, .22, 0, 150), (.34, .76, .22, .22, 30, 190)):
            points += _arc(cx, cy, rx, ry, a, b if b > a else b + 360, 9)
        return scaled(points)
    if name in {'can', 'flowChartMagneticDisk'}:
        r = min(h / 2, s * (adjust if adjust is not None else .25)) / 2
        body = _arc(w / 2, r, w / 2, r, 180, 360, 16) + _arc(w / 2, h - r, w / 2, r, 0, 180, 16)
        return [(body, True), (_arc(w / 2, r, w / 2, r, 0, 180, 16), False)]
    if name == 'cube':
        d = s * (adjust if adjust is not None else .25)
        return [([(0, d), (d, 0), (w, 0), (w, h - d), (w - d, h), (0, h)], True), ([(0, d), (w - d, d), (w, 0)], False), ([(w - d, d), (w - d, h)], False)]
    if name in {'plus', 'mathPlus'}:
        d = s * (adjust if adjust is not None else .25)
        return [([(d, 0), (w - d, 0), (w - d, d), (w, d), (w, h - d), (w - d, h - d), (w - d, h), (d, h), (d, h - d), (0, h - d), (0, d), (d, d)], True)]
    if name in {'chevron', 'homePlate'}:
        d = min(w, s * (adjust if adjust is not None else .5))
        if name == 'homePlate':
            return [([(0, 0), (w - d, 0), (w, h / 2), (w - d, h), (0, h)], True)]
        return [([(0, 0), (w - d, 0), (w, h / 2), (w - d, h), (0, h), (d, h / 2)], True)]
    if name in {'rightArrow', 'leftArrow', 'upArrow', 'downArrow', 'leftRightArrow'}:
        if name in {'upArrow', 'downArrow'}:
            head = min(h, w * .5)
            points = [(w * .25, 0), (w * .75, 0), (w * .75, h - head), (w, h - head), (w / 2, h), (0, h - head), (w * .25, h - head)]
            return [([(x, h - y) for x, y in points] if name == 'upArrow' else points, True)]
        head = min(w, h * .5)
        if name == 'leftRightArrow':
            head = min(w / 2, h * .5)
            return [([(0, h / 2), (head, 0), (head, h * .25), (w - head, h * .25), (w - head, 0), (w, h / 2), (w - head, h), (w - head, h * .75),
                      (head, h * .75), (head, h)], True)]
        points = [(0, h * .25), (w - head, h * .25), (w - head, 0), (w, h / 2), (w - head, h), (w - head, h * .75), (0, h * .75)]
        return [([(w - x, y) for x, y in points] if name == 'leftArrow' else points, True)]
    if name == 'wedgeRectCallout':
        return [([(0, 0), (w, 0), (w, h), (w * .42, h), (w * .29, h * 1.125), (w * .17, h), (0, h)], True)]
    if name == 'flowChartDocument':
        wave = _curve((w, h * .8), (w * .7, h * .62), (w * .35, h * 1.12), (0, h * .9), 12)
        return [([(0, 0), (w, 0), (w, h * .8), *wave], True)]
    return [([(0, 0), (w, 0), (w, h), (0, h)], True)]


def custom(geometry, w, h):
    """The outline a shape carries itself (a free form), in its frame: [(points, closed), ...], and whether it is filled."""
    from pptx.oxml.ns import qn
    parts, filled = [], False
    for path in geometry.iter(qn('a:path')):
        try:
            kx, ky = w / max(1, int(path.get('w') or w or 1)), h / max(1, int(path.get('h') or h or 1))
        except ValueError:
            kx = ky = 1.0
        if path.get('fill') != 'none':
            filled = True
        current, at = [], (0.0, 0.0)

        def points_of(node):
            out = []
            for point in node.iter(qn('a:pt')):
                try:
                    out.append((int(point.get('x') or 0) * kx, int(point.get('y') or 0) * ky))
                except ValueError:
                    out.append(at)
            return out

        for node in path:
            tag = node.tag
            found = points_of(node)
            if tag == qn('a:moveTo') and found:
                if len(current) > 1:
                    parts.append((current, False))
                current, at = [found[0]], found[0]
            elif tag == qn('a:lnTo') and found:
                current.append(found[0])
                at = found[0]
            elif tag == qn('a:cubicBezTo') and len(found) == 3:
                current += _curve(at, *found)
                at = found[2]
            elif tag == qn('a:quadBezTo') and len(found) == 2:
                c1 = (at[0] + 2 / 3 * (found[0][0] - at[0]), at[1] + 2 / 3 * (found[0][1] - at[1]))
                c2 = (found[1][0] + 2 / 3 * (found[0][0] - found[1][0]), found[1][1] + 2 / 3 * (found[0][1] - found[1][1]))
                current += _curve(at, c1, c2, found[1])
                at = found[1]
            elif tag == qn('a:arcTo'):
                try:
                    rx, ry = int(node.get('wR') or 0) * kx, int(node.get('hR') or 0) * ky
                    start, swing = int(node.get('stAng') or 0) / 60000, int(node.get('swAng') or 0) / 60000
                except ValueError:
                    continue
                cx, cy = at[0] - rx * math.cos(math.radians(start)), at[1] - ry * math.sin(math.radians(start))
                arc = _arc(cx, cy, rx, ry, start, start + swing, 14)[1:]
                current += arc
                at = arc[-1] if arc else at
            elif tag == qn('a:close'):
                if len(current) > 1:
                    parts.append((current, True))
                current = current[:1]
        if len(current) > 1:
            parts.append((current, False))
    return parts, filled


def connector(name, w, h):
    """The line of a connector in its frame, before it is turned or mirrored."""
    if name.startswith('bentConnector'):
        return [([(0, 0), (w / 2, 0), (w / 2, h), (w, h)], False)]
    if name.startswith('curvedConnector'):
        return [([(0, 0)] + _curve((0, 0), (w / 2, 0), (w / 2, h), (w, h), 24), False)]
    return [([(0, 0), (w, h)], False)]


# --- the painter ------------------------------------------------------------------------------

class Painter:
    def __init__(self, slide_width, slide_height, background):
        from PIL import Image, ImageDraw
        self.k = WIDTH * SMOOTH / slide_width                       # pixels per EMU
        self.size = (WIDTH * SMOOTH, max(1, round(slide_height * self.k)))
        self.image = Image.new('RGB', self.size, _rgb(background))
        self.draw = ImageDraw.Draw(self.image)
        self.background, self.drawn, self.left_out = background, 0, 0
        self.unit = slide_height / 900                            # one canvas unit in the file's own measure

    # geometry in pixels from here on
    def fill(self, parts, fill):
        from PIL import Image, ImageDraw
        closed = [points for points, is_closed in parts if is_closed and len(points) >= 3]
        if not closed or not fill:
            return
        if 'color' in fill and fill['alpha'] >= .995:
            for points in closed:
                self.draw.polygon(points, fill=_rgb(fill['color']))
            return
        xs, ys = [x for points in closed for x, _ in points], [y for points in closed for _, y in points]
        left, top = max(0, math.floor(min(xs))), max(0, math.floor(min(ys)))
        right, bottom = min(self.size[0], math.ceil(max(xs)) + 1), min(self.size[1], math.ceil(max(ys)) + 1)
        if right <= left or bottom <= top:
            return
        mask = Image.new('L', (right - left, bottom - top), 0)
        pen = ImageDraw.Draw(mask)
        for points in closed:
            pen.polygon([(x - left, y - top) for x, y in points], fill=255)
        if 'color' in fill:
            layer = Image.new('RGB', mask.size, _rgb(fill['color']))
            mask = mask.point(lambda value, share=fill['alpha']: round(value * share))
        else:
            layer, alpha = _gradient(fill, mask.size)
            if alpha is not None:
                from PIL import ImageChops
                mask = ImageChops.multiply(mask, alpha)
        self.image.paste(layer, (left, top), mask)

    def stroke(self, parts, line):
        if not line:
            return
        width = max(SMOOTH, round(line['width'] * self.k))
        colour = _rgb(line['color'])
        for points, is_closed in parts:
            if len(points) < 2:
                continue
            path = [*points, points[0]] if is_closed else list(points)
            if line['dash'] == 'solid':
                self.draw.line(path, fill=colour, width=width, joint='curve')
            else:
                on, off = (width * 4, width * 3) if line['dash'] == 'dash' else (width * 1.2, width * 2)
                for piece in _dashes(path, on, off):
                    self.draw.line(piece, fill=colour, width=width)
            if not is_closed:
                size = max(width * 3.2, 7 * SMOOTH)
                if line['tail']:
                    self._head(path[-1], _before(path, -1), size, colour)
                if line['head']:
                    self._head(path[0], _before(path, 0), size, colour)

    def _head(self, tip, origin, size, colour):
        dx, dy = tip[0] - origin[0], tip[1] - origin[1]
        length = math.hypot(dx, dy) or 1.0
        ux, uy = dx / length, dy / length
        base = (tip[0] - ux * size, tip[1] - uy * size)
        self.draw.polygon([tip, (base[0] - uy * size * .42, base[1] + ux * size * .42), (base[0] + uy * size * .42, base[1] - ux * size * .42)], fill=colour)

    def words(self, paragraphs, box, *, anchor='top', wrap=True, turn=0.0):
        """Paragraphs [(text, points, colour, bold, align, bullet, spacing)] inside box (left, top, width, height in pixels)."""
        from PIL import Image, ImageDraw
        left, top, width, height = box
        if width <= 2 or not any(row[0].strip() for row in paragraphs):
            return
        lines, total = [], 0.0
        for text, points, colour, bold, align, bullet, spacing in paragraphs:
            pixels = max(4.0, points * 12700 * self.k)
            font, real = _font(pixels, bold)
            indent = pixels * 1.1 if bullet else 0.0
            rows = _wrap(text, font, max(pixels, width - indent)) if wrap else text.split('\n')
            step = pixels * 1.2 * (spacing or 1.0)
            for number, row in enumerate(rows or ['']):
                lines.append((row, font, colour, bold and not real, align, indent, bullet and number == 0, pixels, total))
                total += step
            if bullet:
                total += pixels * .35
        if anchor == 'middle':
            offset = (height - total) / 2
        elif anchor == 'bottom':
            offset = height - total
        else:
            offset = 0.0
        target, origin = self.draw, (left, top)
        layer = None
        if turn:
            layer = Image.new('RGBA', (max(1, round(width)), max(1, round(max(height, total)))), (0, 0, 0, 0))
            target, origin = ImageDraw.Draw(layer), (0.0, 0.0)
        for row, font, colour, fake_bold, align, indent, dot, pixels, at in lines:
            try:
                length = font.getlength(row)
            except (AttributeError, ValueError):
                length = len(row) * pixels * .6
            room = width - indent
            x = origin[0] + indent + (0 if align == 'left' else (room - length) / 2 if align == 'center' else room - length)
            y = origin[1] + offset + at + pixels * .1
            ink = _rgb(colour)
            if dot:
                target.ellipse([origin[0] + pixels * .25, y + pixels * .45, origin[0] + pixels * .5, y + pixels * .7], fill=ink)
            target.text((x, y), row, font=font, fill=ink, stroke_width=max(1, round(pixels / 52)) if fake_bold else 0, stroke_fill=ink)
        if layer is not None:
            turned = layer.rotate(-turn, expand=True, resample=Image.BICUBIC)
            cx, cy = left + width / 2, top + max(height, total) / 2
            self.image.paste(turned, (round(cx - turned.size[0] / 2), round(cy - turned.size[1] / 2)), turned)

    def picture(self, blob, corners, turn=0.0, crop=None):
        """A picture of the file (PNG, JPEG, GIF or BMP) inside the frame whose corners are given in pixels.
        Returns False when it is not drawn: another format, too large, or not a picture at all."""
        from PIL import Image
        if not blob or len(blob) > MAX_PICTURE_BYTES:
            return False
        try:
            with Image.open(io.BytesIO(blob)) as source:
                if source.format not in {'PNG', 'JPEG', 'GIF', 'BMP'} or source.size[0] * source.size[1] > MAX_PICTURE_PIXELS:
                    return False
                image = source.convert('RGBA')
                if crop and any(crop) and crop[0] + crop[2] < .99 and crop[1] + crop[3] < .99:
                    # The part of the picture that is shown: what is cut off on the left, top, right and bottom, as shares.
                    across, down = image.size
                    image = image.crop((round(across * crop[0]), round(down * crop[1]),
                                        max(round(across * crop[0]) + 1, round(across * (1 - crop[2]))),
                                        max(round(down * crop[1]) + 1, round(down * (1 - crop[3])))))
        except Exception:                                  # whatever the image library says about bytes that are no picture
            return False
        (x0, y0), (x1, y1), (x2, y2) = corners             # top left, top right, bottom left of the frame
        width, height = math.hypot(x1 - x0, y1 - y0), math.hypot(x2 - x0, y2 - y0)
        if width < 1 or height < 1 or width > 4 * self.size[0] or height > 4 * self.size[1]:
            return False
        image = image.resize((max(1, round(width)), max(1, round(height))), Image.LANCZOS)
        if abs(turn) > .01:
            image = image.rotate(-turn, expand=True, resample=Image.BICUBIC)
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        self.image.paste(image, (round(cx - image.size[0] / 2), round(cy - image.size[1] / 2)), image)
        return True

    def finish(self, grid=False, width=None):
        from PIL import Image
        if grid:
            self._grid()
        size = (self.size[0] // SMOOTH, self.size[1] // SMOOTH)
        if width is not None and width < size[0]:
            size = (width, max(1, round(size[1] * width / size[0])))     # a small picture for an overview
        image = self.image.resize(size, Image.LANCZOS)
        output = io.BytesIO()
        image.save(output, 'PNG', optimize=True)
        return output.getvalue(), image.size

    def _grid(self):
        """Lines every 100 canvas units and their numbers every 200, so that a place in the picture can be named."""
        from PIL import Image, ImageDraw
        dark = sum(_rgb(self.background)) < 380
        ink = (255, 255, 255) if dark else (0, 0, 0)
        layer = Image.new('RGBA', self.size, (0, 0, 0, 0))
        pen = ImageDraw.Draw(layer)
        step = 100 * self.unit * self.k
        font, _ = _font(11 * SMOOTH)
        for index in range(1, int(self.size[0] / step) + 1):
            x = index * step
            pen.line([(x, 0), (x, self.size[1])], fill=(*ink, 70 if index % 2 == 0 else 34), width=SMOOTH)
            if index % 2 == 0:
                pen.text((x + 3 * SMOOTH, 2 * SMOOTH), str(index * 100), font=font, fill=(*ink, 190))
        for index in range(1, int(self.size[1] / step) + 1):
            y = index * step
            pen.line([(0, y), (self.size[0], y)], fill=(*ink, 70 if index % 2 == 0 else 34), width=SMOOTH)
            if index % 2 == 0:
                pen.text((3 * SMOOTH, y + 2 * SMOOTH), str(index * 100), font=font, fill=(*ink, 190))
        self.image.paste(layer, (0, 0), layer)


def _before(path, end):
    """The point a line comes from at this end (the nearest point that is not the end itself)."""
    tip = path[end]
    rest = path[1:] if end == 0 else reversed(path[:-1])
    return next((point for point in rest if math.hypot(point[0] - tip[0], point[1] - tip[1]) > .5), (tip[0] - 1, tip[1]))


def _dashes(path, on, off):
    pieces, drawing, left, current = [], True, on, [path[0]]
    for start, end in zip(path, path[1:]):
        length = math.hypot(end[0] - start[0], end[1] - start[1])
        done = 0.0
        while length - done > 1e-6:
            step = min(left, length - done)
            done += step
            point = (start[0] + (end[0] - start[0]) * done / length, start[1] + (end[1] - start[1]) * done / length)
            if drawing:
                current.append(point)
            left -= step
            if left <= 1e-6:
                if drawing and len(current) > 1:
                    pieces.append(current)
                drawing = not drawing
                left, current = (on if drawing else off), [point]
    if drawing and len(current) > 1:
        pieces.append(current)
    return pieces[:4000]


def _gradient(fill, size):
    """A gradient of this size as (picture, opacity or None)."""
    from PIL import Image
    n = 48
    angle = math.radians(fill.get('angle', 90.0))
    cos, sin = math.cos(angle), math.sin(angle)
    reach = abs(cos) + abs(sin) or 1.0
    values = []
    for row in range(n):
        y = (row + .5) / n - .5
        for column in range(n):
            x = (column + .5) / n - .5
            share = math.hypot(x, y) / .7071 if fill.get('radial') else (x * cos + y * sin) / reach + .5
            values.append(max(0, min(255, round(share * 255))))
    ramp = Image.new('L', (n, n))
    ramp.putdata(values)
    ramp = ramp.resize(size, Image.BILINEAR)
    stops = fill['stops']
    tables = [[], [], [], []]
    for value in range(256):
        share = value / 255
        before = max((stop for stop in stops if stop[0] <= share), key=lambda stop: stop[0], default=stops[0])
        after = min((stop for stop in stops if stop[0] >= share), key=lambda stop: stop[0], default=stops[-1])
        span = after[0] - before[0]
        mix = (share - before[0]) / span if span > 1e-9 else 0.0
        first, second = _rgb(before[1]), _rgb(after[1])
        for channel in range(3):
            tables[channel].append(round(first[channel] + (second[channel] - first[channel]) * mix))
        tables[3].append(round((before[2] + (after[2] - before[2]) * mix) * 255))
    picture = Image.merge('RGB', [ramp.point(tables[channel]) for channel in range(3)])
    return picture, (ramp.point(tables[3]) if any(stop[2] < .995 for stop in stops) else None)


def _wide(char):
    return unicodedata.east_asian_width(char) in 'WF'


def _wrap(text, font, width):
    """Lines of this text that fit the width: Japanese text breaks anywhere, a word in Latin letters stays whole when it can."""
    lines = []
    for paragraph in text.split('\n'):
        tokens, word = [], ''
        for char in paragraph:
            if _wide(char):
                if word:
                    tokens.append(word)
                    word = ''
                tokens.append(char)
            elif char == ' ':
                tokens.append(word + ' ')
                word = ''
            else:
                word += char
        if word:
            tokens.append(word)
        line = ''
        for token in tokens:
            if line and font.getlength((line + token).rstrip()) > width:
                lines.append(line.rstrip())
                line = ''
            while not line and font.getlength(token.rstrip()) > width and len(token) > 1:
                cut = max(1, next((index for index in range(1, len(token) + 1) if font.getlength(token[:index]) > width), len(token)) - 1)
                lines.append(token[:cut])
                token = token[cut:]
            line += token
        lines.append(line.rstrip())
        if len(lines) > 400:
            break
    return lines


# --- reading a slide ----------------------------------------------------------------------------

def _paragraphs(frame, default_points, default_colour, default_align='left', styles=(), scale=1.0):
    """A text frame's paragraphs as the painter takes them. ``styles``: what the text inherits (decktheme.text_chain)."""
    from pptx.enum.text import PP_ALIGN
    from pptx.oxml.ns import qn
    rows = []
    for paragraph in frame.paragraphs:
        properties = paragraph._p.find(qn('a:pPr'))
        try:
            level = int(properties.get('lvl') or 0) if properties is not None else 0
        except ValueError:
            level = 0
        given = decktheme.inherited(styles, level, _scheme.get() or SCHEME) if styles else {}
        pieces = []
        for child in paragraph._p:
            if child.tag == qn('a:r'):
                pieces.append(''.join(node.text or '' for node in child.findall(qn('a:t'))))
            elif child.tag == qn('a:br'):
                pieces.append('\n')
            elif child.tag == qn('a:fld'):
                # A field shows what the program fills in: the slide's number is known here, the rest stands as written.
                number = _number.get()
                pieces.append(str(number) if child.get('type') == 'slidenum' and number else ''.join(node.text or '' for node in child.findall(qn('a:t'))))
        text = ''.join(pieces)
        points, colour, bold = given.get('size', default_points), given.get('colour', default_colour), given.get('bold', False)
        for run in paragraph.runs:
            try:
                if run.font.size is not None:
                    points = run.font.size.pt
                if run.font.bold is not None:
                    bold = bool(run.font.bold)
                found = _colour(run._r.find(qn('a:rPr')).find(qn('a:solidFill'))) if run._r.find(qn('a:rPr')) is not None else None
                if found:
                    colour = found[0]
            except (AttributeError, ValueError):
                pass
            break   # a paragraph is drawn in the look of its first run
        align = {PP_ALIGN.CENTER: 'center', PP_ALIGN.RIGHT: 'right', PP_ALIGN.LEFT: 'left', PP_ALIGN.JUSTIFY: 'left'}.get(
            paragraph.alignment, given.get('align', default_align))
        bullet = given.get('bullet', False)
        if properties is not None:
            if properties.find(qn('a:buNone')) is not None:
                bullet = False
            elif properties.find(qn('a:buChar')) is not None or properties.find(qn('a:buAutoNum')) is not None:
                bullet = True
        spacing = paragraph.line_spacing if isinstance(paragraph.line_spacing, float) else 1.0
        rows.append((text.replace('\v', '\n'), points * scale, colour, bold, align, bullet and bool(text.strip()), spacing))
    return rows


def _emu(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


class _Frame:
    """Where a shape's own frame lies in the picture: a matrix from its EMU (from its top left) to pixels."""

    def __init__(self, matrix):
        self.m = matrix

    def point(self, x, y):
        m = self.m
        return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]

    def parts(self, parts):
        return [([self.point(x, y) for x, y in points], closed) for points, closed in parts]


def _mul(m, n):
    return (m[0] * n[0] + m[2] * n[1], m[1] * n[0] + m[3] * n[1], m[0] * n[2] + m[2] * n[3], m[1] * n[2] + m[3] * n[3],
            m[0] * n[4] + m[2] * n[5] + m[4], m[1] * n[4] + m[3] * n[5] + m[5])


def _placed(outer, x, y, w, h, turn, flip_h, flip_v):
    """The matrix of a frame at (x, y) of this size, mirrored and turned about its middle, inside ``outer``."""
    angle = math.radians(turn)
    cos, sin = math.cos(angle), math.sin(angle)
    matrix = (1, 0, 0, 1, x + w / 2, y + h / 2)
    matrix = _mul(matrix, (cos, sin, -sin, cos, 0, 0))
    matrix = _mul(matrix, (-1 if flip_h else 1, 0, 0, -1 if flip_v else 1, 0, 0))
    matrix = _mul(matrix, (1, 0, 0, 1, -w / 2, -h / 2))
    return _mul(outer, matrix)


def _transform(element):
    from pptx.oxml.ns import qn
    for holder in (qn('p:spPr'), qn('p:grpSpPr'), qn('p:xfrm')):
        node = element.find(holder)
        if node is not None:
            return node if holder == qn('p:xfrm') else node.find(qn('a:xfrm'))
    return None


def _shape(painter, shape, outer):
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    from pptx.oxml.ns import qn
    if painter.drawn >= MAX_DRAWN:
        painter.left_out += 1
        return
    element = shape._element
    xfrm = _transform(element)
    try:
        x, y, w, h = _emu(shape.left), _emu(shape.top), _emu(shape.width), _emu(shape.height)
    except (AttributeError, TypeError, ValueError):
        return
    if xfrm is None and element.tag != qn('p:grpSp'):
        found = decktheme.place(shape)                      # a placeholder stands where its layout or master puts it
        if found is None:
            return
        x, y, w, h = found
    turn = _emu(xfrm.get('rot')) / 60000 if xfrm is not None else 0.0
    flip_h, flip_v = (xfrm is not None and xfrm.get('flipH') in {'1', 'true'}), (xfrm is not None and xfrm.get('flipV') in {'1', 'true'})
    if element.tag == qn('p:grpSp'):
        inner = outer
        if xfrm is not None:
            child_off, child_ext = xfrm.find(qn('a:chOff')), xfrm.find(qn('a:chExt'))
            if child_off is not None and child_ext is not None and _emu(child_ext.get('cx')) and _emu(child_ext.get('cy')):
                sx, sy = w / _emu(child_ext.get('cx')), h / _emu(child_ext.get('cy'))
                inner = _mul(_placed(outer, x, y, w, h, turn, flip_h, flip_v),
                             (sx, 0, 0, sy, -_emu(child_off.get('x')) * sx, -_emu(child_off.get('y')) * sy))
        for child in shape.shapes:
            _shape(painter, child, inner)
        return
    painter.drawn += 1
    frame = _Frame(_placed(outer, x, y, w, h, turn, flip_h, flip_v))
    properties = element.find(qn('p:spPr'))
    styled = element.find(qn('p:style')) is not None
    if element.tag == qn('p:graphicFrame'):
        if getattr(shape, 'has_table', False):
            _table(painter, shape, frame, w, h)
        elif getattr(shape, 'has_chart', False):
            _chart(painter, shape, frame, w, h)
        return
    if element.tag == qn('p:pic'):
        try:
            blob = shape.image.blob
        except Exception:                                  # a picture that is linked, not held, or of a kind the library does not know
            blob = None
        cut = element.find(qn('p:blipFill'))
        cut = cut.find(qn('a:srcRect')) if cut is not None else None
        crop = tuple(_share(cut.get(side)) for side in 'ltrb') if cut is not None else None
        if painter.picture(blob, (frame.point(0, 0), frame.point(w, 0), frame.point(0, h)), turn % 360, crop):
            return
        parts = frame.parts([([(0, 0), (w, 0), (w, h), (0, h)], True)])
        painter.fill(parts, {'color': 'D1D5DB', 'alpha': 1.0})
        painter.stroke(parts + frame.parts([([(0, 0), (w, h)], False), ([(w, 0), (0, h)], False)]),
                       {'color': '9CA3AF', 'width': 9525, 'dash': 'solid', 'head': False, 'tail': False})
        return
    geometry = properties.find(qn('a:custGeom')) if properties is not None else None
    named = properties.find(qn('a:prstGeom')) if properties is not None else None
    name = named.get('prst') if named is not None else ''
    filled = True
    if element.tag == qn('p:cxnSp'):
        parts, filled = connector(name or 'line', w, h), False
    elif geometry is not None:
        parts, filled = custom(geometry, w, h)
    elif name in {'line', 'straightConnector1'}:
        parts, filled = [([(0, 0), (w, h)], False)], False
    else:
        adjust = None
        guide = named.find(qn('a:avLst')).find(qn('a:gd')) if named is not None and named.find(qn('a:avLst')) is not None else None
        if guide is not None and (guide.get('fmla') or '').startswith('val '):
            adjust = _emu(guide.get('fmla')[4:], 0) / 100000
        parts = preset(name or 'rect', w, h, adjust)
    is_box = named is None and geometry is None   # a text box or a placeholder: nothing is drawn but what it says it has
    fill = _fill(properties, styled and not is_box) if filled else None
    line = _line(properties, styled and not is_box)
    placed = frame.parts(parts)
    painter.fill(placed, fill)
    painter.stroke(placed, line)
    if getattr(shape, 'has_text_frame', False) and shape.text_frame.text.strip():
        _words(painter, shape, frame, w, h, name, turn, bool(named is not None or geometry is not None), fill)


def _words(painter, shape, frame, w, h, name, turn, is_shape, fill):
    from pptx.oxml.ns import qn
    from .drawing import PRESETS
    styles, bodies = decktheme.text_chain(shape, _deck.get())

    def get(key, default=None):                             # the nearest of the shape, its layout and its master that says it
        return next((body.get(key) for body in bodies if body.get(key) is not None), default)

    insets = [_emu(get(key), default) for key, default in (('lIns', 91440), ('tIns', 45720), ('rIns', 91440), ('bIns', 45720))]
    share = next(((sw, sh) for _, sw, sh, prst in PRESETS.values() if prst == name), (1, 1))
    bw, bh = w * share[0], h * share[1]
    left, top = (w - bw) / 2 + insets[0], (h - bh) / 2 + insets[1]
    width, height = bw - insets[0] - insets[2], bh - insets[1] - insets[3]
    anchor = {'ctr': 'middle', 'b': 'bottom', 't': 'top'}.get(get('anchor'), 'top')
    under = fill['color'] if fill and 'color' in fill else painter.background
    colour = '000000' if sum(_rgb(under)) > 380 else 'FFFFFF'
    try:
        is_title = shape.is_placeholder and 'TITLE' in str(shape.placeholder_format.type)
    except (AttributeError, ValueError):
        is_title = False
    style = shape._element.find(qn('p:style'))
    if style is not None:
        # A shape with a style of its own takes its text colour from that, not from the deck's default text.
        said = _colour(style.find(qn('a:fontRef')))
        colour = said[0] if said else colour
        styles = [item for item in styles[:1]]
    scale = 1.0
    fitted = bodies[0].find(qn('a:normAutofit')) if bodies else None
    if fitted is not None and fitted.get('fontScale'):
        scale = min(1.0, max(.25, _emu(fitted.get('fontScale'), 100000) / 100000))     # the file says how far its text was shrunk to fit
    rows = _paragraphs(shape.text_frame, 32 if is_title else 18, colour, styles=styles, scale=scale)
    # The frame's corner and its size in pixels; a turned shape's text is drawn upright and turned with it.
    m = frame.m
    scale_x, scale_y = math.hypot(m[0], m[1]), math.hypot(m[2], m[3])
    cx, cy = frame.point(left + width / 2, top + height / 2)
    box = (cx - width * scale_x / 2, cy - height * scale_y / 2, width * scale_x, height * scale_y)
    painter.words(rows, box, anchor=anchor, wrap=get('wrap') != 'none', turn=turn % 360)


def _table(painter, shape, frame, w, h):
    table = shape.table
    widths, heights = [column.width for column in table.columns], [row.height for row in table.rows]
    kx, ky = (w / sum(widths) if sum(widths) else 1), (h / sum(heights) if sum(heights) and sum(heights) > h else 1)
    top = 0.0
    edge = {'color': 'B8BEC8', 'width': 6350, 'dash': 'solid', 'head': False, 'tail': False}
    for r, row in enumerate(table.rows):
        left, high = 0.0, heights[r] * ky
        for c, cell in enumerate(row.cells):
            wide = widths[c] * kx
            parts = frame.parts([([(left, top), (left + wide, top), (left + wide, top + high), (left, top + high)], True)])
            fill = _fill(cell._tc.tcPr if cell._tc.tcPr is not None else None, False)
            painter.fill(parts, fill)
            painter.stroke(parts, edge)
            if cell.text_frame.text.strip():
                under = fill['color'] if fill and 'color' in fill else painter.background
                rows = _paragraphs(cell.text_frame, 14, '000000' if sum(_rgb(under)) > 380 else 'FFFFFF')
                x0, y0 = frame.point(left, top)
                x1, y1 = frame.point(left + wide, top + high)
                pad = 91440 * painter.k
                painter.words(rows, (x0 + pad, y0 + pad * .4, x1 - x0 - 2 * pad, y1 - y0 - pad * .8), anchor='middle')
            left += wide
        top += high


def _chart(painter, shape, frame, w, h):
    """A chart in a simple form: its bars, lines or slices from the numbers the file holds, and the names of the series."""
    palette = ['4F81BD', 'C0504D', '9BBB59', '8064A2', '4BACC6', 'F79646']
    dark = sum(_rgb(painter.background)) < 380
    ink, soft = ('E5E7EB', '6B7280') if dark else ('1F2937', '9CA3AF')
    try:
        chart = shape.chart
        plot = chart.plots[0]
        kind = str(chart.chart_type)
        categories = [str(item) for item in plot.categories][:40]
        series = [(str(item.name), [float(value) if value is not None else 0.0 for value in item.values][:40], item) for item in list(plot.series)[:8]]
    except Exception:   # a chart this cannot read is shown as its frame
        categories, series, kind = [], [], ''
    x0, y0 = frame.point(0, 0)
    x1, y1 = frame.point(w, h)
    pen = {'color': soft, 'width': 9525, 'dash': 'solid', 'head': False, 'tail': False}
    if not series or not categories:
        painter.stroke([([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], True)], pen)
        return

    def hue(index, item=None, point=None):
        try:
            fmt = item.points[point].format if point is not None else item.format
            source = fmt.line if 'LINE' in kind else fmt.fill
            return str(source.color.rgb if 'LINE' in kind else source.fore_color.rgb)
        except Exception:
            return palette[index % len(palette)]

    points = 11
    legend = len(series) > 1 or 'PIE' in kind
    bottom_room = (y1 - y0) * (.2 if legend else .12)
    left, top, right, bottom = x0 + (x1 - x0) * .06, y0 + (y1 - y0) * .05, x1 - (x1 - x0) * .03, y1 - bottom_room
    if 'PIE' in kind:
        values = [max(0.0, value) for value in series[0][1]]
        total = sum(values) or 1.0
        radius = min(right - left, bottom - top) / 2
        cx, cy, at = (left + right) / 2, (top + bottom) / 2, -90.0
        for index, value in enumerate(values):
            sweep = value / total * 360
            painter.draw.pieslice([cx - radius, cy - radius, cx + radius, cy + radius], at, at + sweep, fill=_rgb(hue(index, series[0][2], index)))
            at += sweep
        names = categories
        colours = [hue(index, series[0][2], index) for index in range(len(values))]
    else:
        values = [value for _, row, _ in series for value in row]
        low, high = min(0.0, min(values)), max(0.0, max(values))
        span = (high - low) or 1.0
        sideways = 'BAR' in kind
        count = len(categories)
        painter.stroke([([(left, top), (left, bottom), (right, bottom)], False)], pen)
        slot = ((bottom - top) if sideways else (right - left)) / count
        for s, (_, row, item) in enumerate(series):
            colour = _rgb(hue(s, item))
            trail = []
            for c, value in enumerate(row[:count]):
                if sideways:
                    zero = left + (0 - low) / span * (right - left)
                    reach = left + (value - low) / span * (right - left)
                    a = top + c * slot + slot * (.15 + .7 * s / len(series))
                    painter.draw.rectangle([min(zero, reach), a, max(zero, reach), a + slot * .7 / len(series)], fill=colour)
                else:
                    zero = bottom - (0 - low) / span * (bottom - top)
                    reach = bottom - (value - low) / span * (bottom - top)
                    a = left + c * slot + slot * (.15 + .7 * s / len(series))
                    if 'LINE' in kind:
                        trail.append((left + (c + .5) * slot, reach))
                    else:
                        painter.draw.rectangle([a, min(zero, reach), a + slot * .7 / len(series), max(zero, reach)], fill=colour)
            if len(trail) > 1:
                painter.draw.line(trail, fill=colour, width=max(SMOOTH, round(3 * SMOOTH)), joint='curve')
        for c, label in enumerate(categories):
            if sideways:
                painter.words([(label[:14], points, ink, False, 'right', False, 1.0)], (x0, top + c * slot + slot * .25, left - x0 - 6, slot), wrap=False)
            elif count <= 16:
                painter.words([(label[:10], points, ink, False, 'center', False, 1.0)], (left + c * slot, bottom + 4, slot, bottom_room), wrap=False)
        names, colours = [name for name, _, _ in series], [hue(s, item) for s, (_, _, item) in enumerate(series)]
    if legend:
        font, _ = _font(points * 12700 * painter.k)
        at = left
        y = y1 - (y1 - y0) * .07
        for name, colour in list(zip(names, colours))[:8]:
            size = points * 12700 * painter.k
            painter.draw.rectangle([at, y, at + size * .8, y + size * .8], fill=_rgb(colour))
            painter.draw.text((at + size * 1.1, y - size * .15), name[:16], font=font, fill=_rgb(ink))
            at += size * 1.6 + font.getlength(name[:16]) + size
            if at > right:
                break


def _share(value):
    """A share written in thousandths of a percent ("25000" is a quarter), kept between nothing and all."""
    try:
        return min(1.0, max(0.0, int(value) / 100000))
    except (TypeError, ValueError):
        return 0.0


def count(presentation):
    return len(presentation.slides)


def _backdrop(painter, slide):
    """What lies behind a slide's own shapes: the background, then the shapes of its master and of its layout."""
    from pptx.oxml.ns import qn
    found, holder = decktheme.background(slide)
    properties = found.find(qn('p:bgPr')) if found is not None else None
    if properties is not None:
        full = [([(0, 0), (painter.size[0], 0), (painter.size[0], painter.size[1]), (0, painter.size[1])], True)]
        blip = properties.find(qn('a:blipFill'))
        blip = blip.find(qn('a:blip')) if blip is not None else None
        if blip is not None:
            try:
                blob = holder.part.related_part(blip.get(qn('r:embed'))).blob
            except Exception:                              # the picture is not in the file
                blob = None
            painter.picture(blob, ((0, 0), (painter.size[0], 0), (0, painter.size[1])))
        else:
            fill = _fill(properties, False)
            if fill and 'stops' in fill:
                painter.fill(full, fill)
    layout = getattr(slide, 'slide_layout', None)
    master = getattr(layout, 'slide_master', None)
    shown = lambda holder: holder is not None and holder._element.get('showMasterSp') not in {'0', 'false'}       # noqa: E731
    base = (painter.k, 0, 0, painter.k, 0, 0)
    behind = []
    if layout is not None and shown(slide):
        if master is not None and shown(layout):
            behind.append(master)
        behind.append(layout)
    for holder in behind:
        for shape in holder.shapes:
            try:
                if not shape.is_placeholder:               # a placeholder there only says where a slide's text would go
                    _shape(painter, shape, base)
            except (AttributeError, KeyError, IndexError, TypeError, ValueError, ZeroDivisionError, OverflowError):
                painter.left_out += 1


def render(presentation, number, *, grid=False, width=None):
    """Slide ``number`` (from 1) as a picture: {'png', 'width', 'height', 'slides', 'left_out'}. ``width``: a smaller
    picture of that many pixels across."""
    total = len(presentation.slides)
    if type(number) is not int or not 1 <= number <= total:
        raise ViewError(f'slide must be a number from 1 to {total} (the file has {total} slide(s))')
    slide = presentation.slides[number - 1]
    across = width                                         # of the picture; below, width is the slide's own
    width, height = int(presentation.slide_width or 12192000), int(presentation.slide_height or 6858000)
    scheme = decktheme.scheme_for(slide)
    tokens = (_scheme.set(scheme), _deck.set(presentation), _number.set(number))
    try:
        painter = Painter(width, height, decktheme.background_colour(slide, scheme))
        try:
            _backdrop(painter, slide)
        except (AttributeError, KeyError, IndexError, TypeError, ValueError, ZeroDivisionError, OverflowError):
            painter.left_out += 1
        base = (painter.k, 0, 0, painter.k, 0, 0)
        for shape in slide.shapes:
            try:
                _shape(painter, shape, base)
            except (AttributeError, KeyError, IndexError, TypeError, ValueError, ZeroDivisionError, OverflowError):
                painter.left_out += 1   # one shape that cannot be read does not cost the picture of the others
        png, size = painter.finish(grid, across)
    finally:
        _scheme.reset(tokens[0])
        _deck.reset(tokens[1])
        _number.reset(tokens[2])
    return {'png': png, 'width': size[0], 'height': size[1], 'slides': total, 'left_out': painter.left_out}
