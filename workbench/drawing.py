"""Shapes placed freely on a slide: a canvas, helpers that place shapes for the model, and drawings given as SVG.

A canvas slide is 1600 x 900 units (4:3: 1200 x 900), x to the right, y downward. A model lists shapes with
their place and look; rows, columns, grids and flows are placed here, because a model that cannot see the slide
places boxes badly. A drawing may be given as SVG, which models write well: its rectangles, ellipses, lines, paths
and texts become shapes of the presentation format itself, so a human can still move and edit every one of them.

Nothing here is a picture file and nothing is fetched: an SVG is read as text, a document type or an entity in
it is refused, and what it refers to outside itself (images, scripts, fonts) is left out and named in the result.

What comes out is a list of plain records ("prims", in inches) that ``write`` puts into a python-pptx slide, and
notes for the model: what was adjusted, and what it should fix (text that does not fit, shapes outside the slide,
a text hidden behind a later shape).
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
import xml.etree.ElementTree as ET

UNIT = 1 / 120            # inches per canvas unit: a 16:9 slide is 1600 x 900 units, a 4:3 slide 1200 x 900
EMU = 914400
MAX_SHAPES, MAX_SEGMENTS, MAX_SVG_CHARS, MAX_DEPTH = 400, 20000, 200_000, 6
SIZES = (28, 24, 20, 18, 16, 14, 12, 11, 10, 9)
THEME_KEYS = ('accent', 'accent2', 'text', 'muted', 'panel', 'background')
# type -> (the library's name of the shape, the share of its width and of its height that text can use,
#          the format's own name of the shape, which the picture of a slide goes by)
PRESETS = {
    'rect': ('RECTANGLE', 1, 1, 'rect'), 'round_rect': ('ROUNDED_RECTANGLE', .94, .92, 'roundRect'),
    'ellipse': ('OVAL', .72, .72, 'ellipse'), 'triangle': ('ISOSCELES_TRIANGLE', .5, .5, 'triangle'),
    'diamond': ('DIAMOND', .52, .52, 'diamond'), 'parallelogram': ('PARALLELOGRAM', .7, .9, 'parallelogram'),
    'trapezoid': ('TRAPEZOID', .7, .9, 'trapezoid'), 'pentagon': ('REGULAR_PENTAGON', .62, .62, 'pentagon'),
    'hexagon': ('HEXAGON', .72, .86, 'hexagon'), 'octagon': ('OCTAGON', .8, .8, 'octagon'),
    'star': ('STAR_5_POINT', .4, .36, 'star5'), 'heart': ('HEART', .6, .5, 'heart'), 'cloud': ('CLOUD', .66, .6, 'cloud'),
    'cylinder': ('CAN', .9, .62, 'can'), 'cube': ('CUBE', .72, .72, 'cube'), 'plus': ('CROSS', .5, .5, 'plus'),
    'chevron': ('CHEVRON', .5, .9, 'chevron'), 'arrow_right': ('RIGHT_ARROW', .7, .46, 'rightArrow'),
    'arrow_left': ('LEFT_ARROW', .7, .46, 'leftArrow'), 'arrow_up': ('UP_ARROW', .46, .7, 'upArrow'),
    'arrow_down': ('DOWN_ARROW', .46, .7, 'downArrow'), 'arrow_both': ('LEFT_RIGHT_ARROW', .6, .46, 'leftRightArrow'),
    'callout': ('RECTANGULAR_CALLOUT', .96, .92, 'wedgeRectCallout'), 'document': ('FLOWCHART_DOCUMENT', .94, .7, 'flowChartDocument'),
}
# Where a connector can be fixed to a shape (top, left, bottom, right), for the shapes whose points are known.
SITES = {'rect': (0, 1, 2, 3), 'round_rect': (0, 1, 2, 3), 'diamond': (0, 1, 2, 3), 'ellipse': (0, 2, 4, 6)}
STYLE_KEYS = {'fill', 'line', 'line_width', 'dash', 'opacity'}
TEXT_KEYS = {'text', 'size', 'color', 'bold', 'align', 'valign'}
BOX_KEYS = {'x', 'y', 'w', 'h'}
COMMON = {'type', 'id', 'weight'}
ALLOWED = {
    **{name: COMMON | BOX_KEYS | STYLE_KEYS | TEXT_KEYS | {'rotation'} for name in PRESETS},
    'text': COMMON | BOX_KEYS | TEXT_KEYS | {'rotation'},
    'line': COMMON | {'x1', 'y1', 'x2', 'y2', 'arrow', 'line', 'line_width', 'dash'},
    'connector': COMMON | {'from', 'to', 'kind', 'arrow', 'text', 'line', 'line_width', 'dash'},
    'polygon': COMMON | STYLE_KEYS | TEXT_KEYS | {'points'},
    'polyline': COMMON | {'points', 'arrow', 'line', 'line_width', 'dash'},
    'path': COMMON | STYLE_KEYS | {'d', 'arrow'},
    'row': COMMON | BOX_KEYS | {'shapes', 'gap'}, 'column': COMMON | BOX_KEYS | {'shapes', 'gap'},
    'grid': COMMON | BOX_KEYS | {'shapes', 'gap', 'columns'},
    'flow': COMMON | BOX_KEYS | {'nodes', 'edges', 'direction'},
    'group': COMMON | {'shapes'},
    'svg': COMMON | BOX_KEYS | {'svg'},
    'image': COMMON | BOX_KEYS | {'path', 'fit', 'alt', 'rotation'},
    'icon': COMMON | BOX_KEYS | {'name', 'color', 'line_width'},
}
ALLOWED['round_rect'] = ALLOWED['round_rect'] | {'radius'}
# Diagrams that are laid out from what they say (workbench.diagrams): type -> what each takes besides its place.
DIAGRAMS = {
    'tree': {'nodes', 'direction'}, 'timeline': {'items'}, 'matrix': {'cells', 'x_axis', 'y_axis', 'items'},
    'cycle': {'items', 'center'}, 'pyramid': {'items'}, 'funnel': {'items'}, 'gantt': {'periods', 'tasks'}, 'steps': {'items'},
}
ALLOWED.update({name: COMMON | BOX_KEYS | keys for name, keys in DIAGRAMS.items()})
TYPES_TEXT = ('shapes: ' + ', '.join(PRESETS) + ', text; lines: line, polyline, connector; free forms: polygon, path; '
              'placed for you: row, column, grid, flow; diagrams from their content: ' + ', '.join(DIAGRAMS) + '; also group, svg, image (a PNG or JPEG file) and icon (a built-in line icon)')
_CSS_COLORS = dict(pair.split(':') for pair in (
    'black:000000 white:ffffff red:ff0000 green:008000 blue:0000ff yellow:ffff00 orange:ffa500 purple:800080 '
    'gray:808080 grey:808080 silver:c0c0c0 maroon:800000 olive:808000 lime:00ff00 aqua:00ffff cyan:00ffff '
    'teal:008080 navy:000080 fuchsia:ff00ff magenta:ff00ff pink:ffc0cb brown:a52a2a gold:ffd700 beige:f5f5dc '
    'ivory:fffff0 khaki:f0e68c coral:ff7f50 salmon:fa8072 tomato:ff6347 crimson:dc143c indigo:4b0082 violet:ee82ee '
    'orchid:da70d6 plum:dda0dd lavender:e6e6fa turquoise:40e0d0 skyblue:87ceeb steelblue:4682b4 royalblue:4169e1 '
    'dodgerblue:1e90ff deepskyblue:00bfff lightblue:add8e6 midnightblue:191970 slateblue:6a5acd slategray:708090 '
    'slategrey:708090 dimgray:696969 dimgrey:696969 darkgray:a9a9a9 darkgrey:a9a9a9 lightgray:d3d3d3 lightgrey:d3d3d3 '
    'gainsboro:dcdcdc whitesmoke:f5f5f5 snow:fffafa linen:faf0e6 wheat:f5deb3 tan:d2b48c chocolate:d2691e '
    'sienna:a0522d peru:cd853f sandybrown:f4a460 goldenrod:daa520 darkgoldenrod:b8860b firebrick:b22222 '
    'darkred:8b0000 indianred:cd5c5c orangered:ff4500 darkorange:ff8c00 hotpink:ff69b4 deeppink:ff1493 '
    'lightpink:ffb6c1 forestgreen:228b22 seagreen:2e8b57 darkgreen:006400 limegreen:32cd32 lightgreen:90ee90 '
    'palegreen:98fb98 springgreen:00ff7f mediumseagreen:3cb371 olivedrab:6b8e23 yellowgreen:9acd32 darkblue:00008b '
    'mediumblue:0000cd cornflowerblue:6495ed cadetblue:5f9ea0 lightskyblue:87cefa powderblue:b0e0e6 aliceblue:f0f8ff '
    'azure:f0ffff mintcream:f5fffa honeydew:f0fff0 lightyellow:ffffe0 lemonchiffon:fffacd cornsilk:fff8dc '
    'mistyrose:ffe4e1 seashell:fff5ee darkviolet:9400d3 darkmagenta:8b008b mediumpurple:9370db rebeccapurple:663399 '
    'blueviolet:8a2be2 darkslategray:2f4f4f darkslategrey:2f4f4f lightslategray:778899 lightsteelblue:b0c4de '
    'darkcyan:008b8b lightcyan:e0ffff aquamarine:7fffd4 darkkhaki:bdb76b peachpuff:ffdab9 moccasin:ffe4b5 '
    'bisque:ffe4c4 navajowhite:ffdead burlywood:deb887 rosybrown:bc8f8f darksalmon:e9967a lightsalmon:ffa07a '
    'lightcoral:f08080 thistle:d8bfd8 darkorchid:9932cc mediumorchid:ba55d3 chartreuse:7fff00 lawngreen:7cfc00 '
    'darkolivegreen:556b2f mediumaquamarine:66cdaa darkseagreen:8fbc8f lightseagreen:20b2aa darkturquoise:00ced1 '
    'mediumturquoise:48d1cc paleturquoise:afeeee mediumslateblue:7b68ee darkslateblue:483d8b ghostwhite:f8f8ff '
    'floralwhite:fffaf0 oldlace:fdf5e6 antiquewhite:faebd7 papayawhip:ffefd5 blanchedalmond:ffebcd '
    'palegoldenrod:eee8aa lightgoldenrodyellow:fafad2 greenyellow:adff2f mediumspringgreen:00fa9a '
    'palevioletred:db7093 mediumvioletred:c71585 lavenderblush:fff0f5 saddlebrown:8b4513').split())
_WORD = re.compile(r'[!-\u2fff]+')   # a run of letters that a line is not broken inside (not Japanese or Chinese text)
_NUMBER = re.compile(r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?')


class DrawingError(ValueError):
    """A canvas that cannot be drawn; the text is for the model."""


# --- small values -----------------------------------------------------------------------------

def _number(value, label, low=-1e5, high=1e5):
    if isinstance(value, str):
        try:
            value = float(value.strip().removesuffix('px'))
        except ValueError:
            value = None
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise DrawingError(f'{label} must be a number from {low:g} to {high:g}')
    return float(value)


def color(value, label, palette=None):
    """A colour as RRGGBB and its opacity (0 to 1), or None for "none". Hex, rgb(), a CSS name or a theme name."""
    if not isinstance(value, str):
        raise DrawingError(f'{label} must be a colour such as "2563EB", a theme name ({", ".join(THEME_KEYS)}) or "none"')
    text = value.strip().lower()
    if text in {'none', 'transparent', ''}:
        return None
    if palette and text in palette:
        return palette[text].upper(), 1.0
    if text in _CSS_COLORS:
        return _CSS_COLORS[text].upper(), 1.0
    digits = text.removeprefix('#')
    if re.fullmatch(r'[0-9a-f]{3,4}', digits):
        digits = ''.join(char * 2 for char in digits)
    if re.fullmatch(r'[0-9a-f]{6}(?:[0-9a-f]{2})?', digits):
        return digits[:6].upper(), (int(digits[6:], 16) / 255 if len(digits) == 8 else 1.0)
    match = re.fullmatch(r'rgba?\(([^)]*)\)', text)
    if match:
        parts = [part for part in re.split(r'[\s,/]+', match.group(1).strip()) if part]
        try:
            if len(parts) in (3, 4):
                channels = [min(255, max(0, round(float(part[:-1]) * 2.55 if part.endswith('%') else float(part)))) for part in parts[:3]]
                alpha = 1.0 if len(parts) == 3 else min(1.0, max(0.0, float(parts[3][:-1]) / 100 if parts[3].endswith('%') else float(parts[3])))
                return ''.join(f'{channel:02X}' for channel in channels), alpha
        except ValueError:
            pass
    raise DrawingError(f'{label}: "{value[:40]}" is not a colour; use six hexadecimal digits such as "2563EB", '
                       f'a theme name ({", ".join(THEME_KEYS)}) or "none"')


def _clean(text):
    return ''.join(char for char in text if char in '\n\t' or unicodedata.category(char)[0] != 'C')


def _lines(value, label):
    if value is None:
        return []
    if type(value) in (int, float):
        value = f'{value:g}'
    if isinstance(value, str):
        value = value.split('\n')
    if not isinstance(value, list) or len(value) > 40 or not all(isinstance(line, str) and len(line) <= 2000 for line in value):
        raise DrawingError(f'{label} must be a text or a list of at most 40 lines')
    lines = [_clean(line) for line in value]
    return lines if any(line.strip() for line in lines) else []


def _choice(value, label, choices, default):
    if value is None:
        return default
    if value not in choices:
        raise DrawingError(f'{label} must be one of: ' + ', '.join(choices))
    return value


# --- geometry ---------------------------------------------------------------------------------

IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def _mul(m, n):
    """The matrix that applies n first and then m. A matrix is (a, b, c, d, e, f): x' = ax + cy + e, y' = bx + dy + f."""
    return (m[0] * n[0] + m[2] * n[1], m[1] * n[0] + m[3] * n[1], m[0] * n[2] + m[2] * n[3], m[1] * n[2] + m[3] * n[3],
            m[0] * n[4] + m[2] * n[5] + m[4], m[1] * n[4] + m[3] * n[5] + m[5])


def _apply(m, x, y):
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def _arc(x1, y1, rx, ry, turn, large, sweep, x2, y2):
    """An elliptical arc as SVG writes it, as cubic curves: [('C', x1, y1, x2, y2, x, y), ...]."""
    if (x1, y1) == (x2, y2):
        return []
    rx, ry = abs(rx), abs(ry)
    if rx < 1e-9 or ry < 1e-9:
        return [('L', x2, y2)]
    phi = math.radians(turn % 360)
    cos, sin = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    px, py = cos * dx + sin * dy, -sin * dx + cos * dy
    scale = px * px / (rx * rx) + py * py / (ry * ry)
    if scale > 1:
        rx, ry = rx * math.sqrt(scale), ry * math.sqrt(scale)
    below = rx * rx * py * py + ry * ry * px * px
    factor = math.sqrt(max(0.0, (rx * rx * ry * ry - below) / below)) * (-1 if bool(large) == bool(sweep) else 1)
    cxp, cyp = factor * rx * py / ry, -factor * ry * px / rx
    cx, cy = cos * cxp - sin * cyp + (x1 + x2) / 2, sin * cxp + cos * cyp + (y1 + y2) / 2
    start = math.atan2((py - cyp) / ry, (px - cxp) / rx)
    sweep_angle = math.atan2((-py - cyp) / ry, (-px - cxp) / rx) - start
    if sweep and sweep_angle < 0:
        sweep_angle += 2 * math.pi
    elif not sweep and sweep_angle > 0:
        sweep_angle -= 2 * math.pi
    count = max(1, math.ceil(abs(sweep_angle) / (math.pi / 2) - 1e-9))
    step = sweep_angle / count
    handle = 4 / 3 * math.tan(step / 4)

    def point(x, y):
        return cx + rx * x * cos - ry * y * sin, cy + rx * x * sin + ry * y * cos

    curves = []
    for index in range(count):
        a, b = start + index * step, start + (index + 1) * step
        first = point(math.cos(a) - handle * math.sin(a), math.sin(a) + handle * math.cos(a))
        second = point(math.cos(b) + handle * math.sin(b), math.sin(b) - handle * math.cos(b))
        end = (x2, y2) if index == count - 1 else point(math.cos(b), math.sin(b))
        curves.append(('C', *first, *second, *end))
    return curves


def parse_path(data, label='path'):
    """SVG path data as subpaths of absolute moves, lines and cubic curves: [{'closed', 'cmds': [('M', x, y), ...]}]."""
    if not isinstance(data, str) or not data.strip() or len(data) > MAX_SVG_CHARS:
        raise DrawingError(f'{label}: d must be SVG path data such as "M 10 10 L 90 10 L 50 80 Z"')
    position, tokens = 0, []
    text = data.strip()
    while position < len(text):
        char = text[position]
        if char in ' \t\r\n,':
            position += 1
        elif char in 'MmLlHhVvCcSsQqTtAaZz':
            tokens.append(char)
            position += 1
        else:
            # An arc's two flags are single digits and may stand without a space between them ("a5 5 0 01 10 10").
            command = next((token for token in reversed(tokens) if isinstance(token, str)), '')
            taken = 0
            for token in reversed(tokens):
                if isinstance(token, str):
                    break
                taken += 1
            if command in 'Aa' and command and taken % 7 in (3, 4) and char in '01':
                tokens.append(float(char))
                position += 1
                continue
            match = _NUMBER.match(text, position)
            if not match:
                raise DrawingError(f'{label}: path data has an unexpected "{text[position:position + 12]}" at character {position + 1}')
            tokens.append(float(match.group()))
            position = match.end()
    needed = {'M': 2, 'L': 2, 'H': 1, 'V': 1, 'C': 6, 'S': 4, 'Q': 4, 'T': 2, 'A': 7, 'Z': 0}
    subpaths, current = [], None
    x = y = start_x = start_y = 0.0
    last, control, letter = '', None, ''
    index = 0
    if not tokens or tokens[0] not in ('M', 'm'):
        raise DrawingError(f'{label}: path data must begin with M (move to)')
    while index < len(tokens):
        if isinstance(tokens[index], str):
            letter = tokens[index]
            index += 1
        elif letter in ('', 'Z', 'z'):
            raise DrawingError(f'{label}: path data has numbers where a command letter was expected')
        command = letter
        if letter in 'Mm':
            letter = 'L' if letter == 'M' else 'l'   # numbers that follow a move are lines
        upper, relative = command.upper(), command.islower()
        count = needed[upper]
        values = tokens[index:index + count]
        if len(values) != count or any(isinstance(value, str) for value in values):
            raise DrawingError(f'{label}: path command {command} needs {count} numbers')
        index += count
        if upper == 'Z':
            if current is not None:
                current['closed'] = True
                x, y = start_x, start_y
                current = None
            last, control = 'Z', None
            continue
        if upper == 'M':
            x, y = (x + values[0], y + values[1]) if relative else (values[0], values[1])
            start_x, start_y = x, y
            current = {'closed': False, 'cmds': [('M', x, y)]}
            subpaths.append(current)
            last, control = 'M', None
            continue
        if current is None:   # a command after Z goes on from the start of the closed part
            current = {'closed': False, 'cmds': [('M', x, y)]}
            subpaths.append(current)
        if upper == 'L':
            x, y = (x + values[0], y + values[1]) if relative else (values[0], values[1])
            current['cmds'].append(('L', x, y))
        elif upper == 'H':
            x = x + values[0] if relative else values[0]
            current['cmds'].append(('L', x, y))
        elif upper == 'V':
            y = y + values[0] if relative else values[0]
            current['cmds'].append(('L', x, y))
        elif upper in 'CS':
            if upper == 'S':
                first = (2 * x - control[0], 2 * y - control[1]) if last in 'CS' and control else (x, y)
                rest = values
            else:
                first = (x + values[0], y + values[1]) if relative else (values[0], values[1])
                rest = values[2:]
            second = (x + rest[0], y + rest[1]) if relative else (rest[0], rest[1])
            end = (x + rest[2], y + rest[3]) if relative else (rest[2], rest[3])
            current['cmds'].append(('C', *first, *second, *end))
            control, (x, y) = second, end
        elif upper in 'QT':
            if upper == 'T':
                handle = (2 * x - control[0], 2 * y - control[1]) if last in 'QT' and control else (x, y)
                rest = values
            else:
                handle = (x + values[0], y + values[1]) if relative else (values[0], values[1])
                rest = values[2:]
            end = (x + rest[0], y + rest[1]) if relative else (rest[0], rest[1])
            current['cmds'].append(('C', x + 2 / 3 * (handle[0] - x), y + 2 / 3 * (handle[1] - y),
                                    end[0] + 2 / 3 * (handle[0] - end[0]), end[1] + 2 / 3 * (handle[1] - end[1]), *end))
            control, (x, y) = handle, end
        else:  # A
            end = (x + values[5], y + values[6]) if relative else (values[5], values[6])
            current['cmds'] += _arc(x, y, values[0], values[1], values[2], values[3], values[4], *end)
            x, y = end
        last = upper
        if upper not in 'CSQT':
            control = None
        if sum(len(part['cmds']) for part in subpaths) > MAX_SEGMENTS:
            raise DrawingError(f'{label}: the path has more than {MAX_SEGMENTS} segments; simplify it')
    subpaths = [part for part in subpaths if len(part['cmds']) > 1]
    if not subpaths:
        raise DrawingError(f'{label}: the path draws nothing (it needs at least one line or curve)')
    return subpaths


def transform_path(subpaths, matrix):
    out = []
    for part in subpaths:
        cmds = []
        for cmd in part['cmds']:
            points = [_apply(matrix, cmd[i], cmd[i + 1]) for i in range(1, len(cmd), 2)]
            cmds.append((cmd[0], *[value for point in points for value in point]))
        out.append({'closed': part['closed'], 'cmds': cmds})
    return out


def _curve_extremes(p0, p1, p2, p3):
    """The parameter values at which one coordinate of a cubic curve turns."""
    a, b, c = -p0 + 3 * p1 - 3 * p2 + p3, 2 * (p0 - 2 * p1 + p2), p1 - p0
    if abs(a) < 1e-12:
        return [-c / b] if abs(b) > 1e-12 else []
    root = b * b - 4 * a * c
    if root < 0:
        return []
    root = math.sqrt(root)
    return [(-b + root) / (2 * a), (-b - root) / (2 * a)]


def path_box(subpaths):
    """(left, top, right, bottom) of what the path draws."""
    xs, ys = [], []
    for part in subpaths:
        x = y = 0.0
        for cmd in part['cmds']:
            if cmd[0] == 'C':
                points = [(x, y), (cmd[1], cmd[2]), (cmd[3], cmd[4]), (cmd[5], cmd[6])]
                for axis, store in ((0, xs), (1, ys)):
                    values = [point[axis] for point in points]
                    for t in _curve_extremes(*values):
                        if 0 < t < 1:
                            store.append((1 - t) ** 3 * values[0] + 3 * (1 - t) ** 2 * t * values[1]
                                         + 3 * (1 - t) * t * t * values[2] + t ** 3 * values[3])
            x, y = cmd[-2], cmd[-1]
            xs.append(x)
            ys.append(y)
    return min(xs), min(ys), max(xs), max(ys)


# --- the place of things ------------------------------------------------------------------------

class Canvas:
    """One canvas slide being worked out: the colours, the names of its shapes, and what to tell the model."""

    def __init__(self, colors, width, height, top=0.0, pictures=None):
        self.colors, self.width, self.height, self.top = colors, width, height, top   # inches; top: where the title ends
        self.pictures = pictures                         # reads a picture by its path, where pictures can be read
        self.palette = {key: colors[key] for key in THEME_KEYS}
        self.named, self.pending, self.adjusted, self.to_fix, self.count, self.segments = {}, [], [], [], 0, 0
        self.soft_line = _mix(colors['text'], colors['background'], .55)

    def add(self):
        self.count += 1
        if self.count > MAX_SHAPES:
            raise DrawingError(f'a canvas holds at most {MAX_SHAPES} shapes; this one has more. Simplify the drawing or use two slides')


def _mix(first, second, share):
    a, b = (tuple(int(value[i:i + 2], 16) for i in (0, 2, 4)) for value in (first, second))
    return ''.join(f'{round(x + (y - x) * share):02X}' for x, y in zip(a, b))


def _luminance(value):
    parts = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    parts = [part / 12.92 if part <= .03928 else ((part + .055) / 1.055) ** 2.4 for part in parts]
    return .2126 * parts[0] + .7152 * parts[1] + .0722 * parts[2]


def contrast(first, second):
    high, low = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (high + .05) / (low + .05)


def _fill(value, label, canvas):
    """None, or {'color', 'alpha'} or {'stops': [(position, colour, alpha)], 'angle', 'radial'}."""
    if isinstance(value, dict):
        if set(value) - {'gradient', 'angle', 'radial'} or not isinstance(value.get('gradient'), list) or not 2 <= len(value['gradient']) <= 8:
            raise DrawingError(f'{label}: a gradient is {{"gradient": [colour, colour, ...], "angle": 90}} with 2 to 8 colours')
        found = [color(item, label, canvas.palette) for item in value['gradient']]
        if any(item is None for item in found):
            raise DrawingError(f'{label}: a gradient cannot contain "none"')
        stops = [(index / (len(found) - 1), item[0], item[1]) for index, item in enumerate(found)]
        return {'stops': stops, 'angle': _number(value.get('angle', 90), f'{label} angle', -360, 360) % 360, 'radial': value.get('radial') is True}
    found = color(value, label, canvas.palette)
    return None if found is None else {'color': found[0], 'alpha': found[1]}


def fill_color(fill):
    """The one colour that stands for a fill when a text is to be read on it."""
    if not fill:
        return None
    return fill['color'] if 'color' in fill else fill['stops'][len(fill['stops']) // 2][1]


def _style(item, label, canvas, *, filled=True, line_default=None):
    """What the shape looks like: fill, line, width, dash, opacity."""
    style = {'fill': None, 'line': None, 'line_width': 1.0, 'dash': 'solid'}
    if filled:
        style['fill'] = _fill(item['fill'], f'{label} fill', canvas) if 'fill' in item else {'color': canvas.colors['panel'], 'alpha': 1.0}
    if 'line' in item:
        found = color(item['line'], f'{label} line', canvas.palette)
        style['line'] = None if found is None else found[0]
    elif line_default is not None:
        style['line'] = line_default
    elif filled and 'fill' not in item:
        style['line'] = canvas.soft_line
    if 'line_width' in item:
        style['line_width'] = _number(item['line_width'], f'{label} line_width', .25, 40)
        if style['line'] is None and 'line' not in item:
            style['line'] = canvas.soft_line
    style['dash'] = _choice(item.get('dash'), f'{label} dash', ('solid', 'dash', 'dot'), 'solid')
    if 'opacity' in item and style['fill']:
        share = _number(item['opacity'], f'{label} opacity', 0, 100) / 100
        if 'color' in style['fill']:
            style['fill'] = {**style['fill'], 'alpha': style['fill']['alpha'] * share}
        else:
            style['fill'] = {**style['fill'], 'stops': [(pos, hue, alpha * share) for pos, hue, alpha in style['fill']['stops']]}
    return style


def _words(item, label, canvas, fill, *, size=None):
    """The text a shape carries and how it is set. The colour is chosen to be readable when none is given."""
    lines = _lines(item.get('text'), f'{label} text')
    under = fill_color(fill) if fill and (fill.get('alpha', 1.0) if 'color' in fill else 1.0) >= .5 else None
    under = under or canvas.colors['background']
    chosen = None
    if 'color' in item:
        found = color(item['color'], f'{label} color', canvas.palette)
        if found is None:
            raise DrawingError(f'{label} color: a text needs a colour')
        chosen = found[0]
        if lines and contrast(chosen, under) < 2.2:
            canvas.to_fix.append(f'{label}: the text colour {chosen} is hard to read on {under}; choose a colour with more contrast or leave color out')
    else:
        chosen = '111827' if contrast(under, '111827') >= contrast(under, 'FFFFFF') else 'FFFFFF'
        if contrast(canvas.colors['text'], under) >= 4.5:
            chosen = canvas.colors['text']
    given = None if 'size' not in item else _number(item['size'], f'{label} size', 6, 200)
    return {'text': lines, 'size': given if given is not None else size, 'size_given': given is not None, 'color': chosen,
            'bold': item.get('bold') is True, 'align': _choice(item.get('align'), f'{label} align', ('left', 'center', 'right'), 'center'),
            'valign': _choice(item.get('valign'), f'{label} valign', ('top', 'middle', 'bottom'), 'middle')}


def _fit_text(prim, label, canvas, share=(1, 1)):
    """Choose the size at which the text fits the shape, and say so when it had to be made smaller or does not fit."""
    if not prim['text']:
        return
    from .slides import _units, fit, height_needed
    if 'asked' in prim:
        # Fitted once more (the shape was given another size): what was said about the first fit no longer holds.
        for notes, said in zip((canvas.adjusted, canvas.to_fix), prim['said']):
            for note in said:
                if note in notes:
                    notes.remove(note)
        prim['size'] = prim['asked']
    prim['asked'], prim['share'], marks = prim['size'], share, (len(canvas.adjusted), len(canvas.to_fix))
    try:
        _fit(prim, label, canvas, share, _units, fit, height_needed)
    finally:
        prim['said'] = (canvas.adjusted[marks[0]:], canvas.to_fix[marks[1]:])


def _fit(prim, label, canvas, share, _units, fit, height_needed):
    width, height = prim['w'] * share[0] - .16, prim['h'] * share[1] - .1
    if width <= .2 or height <= .12:
        canvas.to_fix.append(f'{label}: the shape is too small for its text; make it larger or move the text into a text shape beside it')
        prim['size'] = min(prim['size'] or 12, 12)
        return
    wanted = prim['size']
    sizes = (wanted, *[size for size in SIZES if size < wanted]) if wanted else SIZES
    # A word in Latin letters is not to be broken in its middle: sizes at which the longest one fits on a line come first.
    longest = max((_units(word) for line in prim['text'] for word in _WORD.findall(line)), default=0.0)
    whole = tuple(size for size in sizes if longest * size / 72 * 1.12 <= width)   # letters differ in width from font to font
    points, fits = fit(prim['text'], width, height, whole or sizes[-1:], spacing=1.15)
    if not whole and fits:
        canvas.to_fix.append(f'{label}: a word of the text is wider than the shape even at {points:g} pt; make the shape wider or shorten the word')
    if not fits:
        canvas.to_fix.append(f'{label}: the text does not fit even at {points:g} pt; make the shape larger or the text shorter')
    elif prim['size_given'] and points != wanted:
        canvas.adjusted.append(f'{label}: the text was set at {points:g} pt to fit the shape (asked for {wanted:g} pt)')
    prim['size'] = points
    prim['text_height'] = height_needed(prim['text'], width, points, spacing=1.15)


def _box(item, label, box, *, need=True):
    """The place of a shape in inches: its own x, y, w, h (canvas units), or the place a container gave it."""
    given = [key for key in ('x', 'y', 'w', 'h') if key in item]
    if box is not None and not given:
        return box
    if box is not None:
        # Inside a row, a column or a grid a shape may be made smaller than its cell; it stays centred in it.
        left, top, width, height = box
        w = min(width, _number(item['w'], f'{label} w', 1, 4000) * UNIT) if 'w' in item else width
        h = min(height, _number(item['h'], f'{label} h', 1, 4000) * UNIT) if 'h' in item else height
        return left + (width - w) / 2, top + (height - h) / 2, w, h
    if len(given) != 4:
        if not need:
            return None
        raise DrawingError(f'{label} needs x, y, w and h (canvas units; the slide is 1600 x 900, 4:3 is 1200 x 900), '
                           'or put it into a row, column or grid, which places it for you')
    return (_number(item['x'], f'{label} x', -4000, 4000) * UNIT, _number(item['y'], f'{label} y', -4000, 4000) * UNIT,
            _number(item['w'], f'{label} w', 1, 4000) * UNIT, _number(item['h'], f'{label} h', 1, 4000) * UNIT)


def _name(index, item):
    ident = item.get('id') if isinstance(item, dict) else None
    words = item.get('text') if isinstance(item, dict) else None
    words = words[0] if isinstance(words, list) and words else words
    hint = f' "{ident}"' if isinstance(ident, str) and ident else f' "{words[:24]}"' if isinstance(words, str) and words.strip() else ''
    return f'shape {index}{hint}'


def _register(item, prim, label, canvas):
    ident = item.get('id')
    if ident is None:
        return
    if not isinstance(ident, str) or not 1 <= len(ident) <= 60:
        raise DrawingError(f'{label}: id must be a short name')
    if ident in canvas.named:
        raise DrawingError(f'{label}: the id "{ident}" is used twice on this slide; each id names one shape')
    canvas.named[ident] = prim
    prim['id'] = ident


def _area(canvas):
    """Where shapes go when no place is given: the slide under its title, with a margin."""
    margin = .5
    top = canvas.top + .1 if canvas.top else margin
    return margin, top, canvas.width - 2 * margin, canvas.height - top - margin


def shapes(items, canvas, *, box=None, depth=0, prefix=''):
    """The shapes of a canvas (or of a container) as prims, in the order they are to be drawn."""
    if not isinstance(items, list) or not items:
        raise DrawingError((prefix or 'canvas') + ': shapes must be a list of shape objects, such as '
                           '[{"type": "rect", "x": 200, "y": 300, "w": 400, "h": 200, "text": "A"}]')
    if depth > MAX_DEPTH:
        raise DrawingError('shapes are nested too deeply')
    prims = []
    for number, item in enumerate(items, 1):
        label = f'{prefix}{_name(number, item)}'
        if not isinstance(item, dict) or not isinstance(item.get('type'), str):
            raise DrawingError(f'{label}: each shape is an object with a type ({TYPES_TEXT})')
        kind = item['type']
        if kind not in ALLOWED:
            raise DrawingError(f'{label}: unknown type "{kind[:30]}". Types are: {TYPES_TEXT}')
        unknown = set(item) - ALLOWED[kind]
        if unknown:
            raise DrawingError(f'{label}: a {kind} does not take ' + ', '.join(sorted(map(str, unknown))[:8])
                               + '. It takes: ' + ', '.join(sorted(ALLOWED[kind] - {'weight'})))
        prims += _shape(kind, item, label, canvas, box, depth, f'{prefix}{number}.')
    return prims


def _shape(kind, item, label, canvas, box, depth, prefix):
    canvas.add()
    if kind in PRESETS or kind == 'text':
        return [_preset(kind, item, label, canvas, box)]
    if kind in {'row', 'column', 'grid'}:
        return _container(kind, item, label, canvas, box, depth, prefix)
    if kind == 'group':
        children = shapes(item.get('shapes'), canvas, depth=depth + 1, prefix=prefix)
        prim = {'kind': 'group', 'children': children, 'label': label}
        _register(item, prim, label, canvas)
        return [prim]
    if kind == 'flow':
        return _flow(item, label, canvas, box, depth, prefix)
    if kind in DIAGRAMS:
        return _diagram(kind, item, label, canvas, box, depth, prefix)
    if kind == 'image':
        return [_image(item, label, canvas, box)]
    if kind == 'icon':
        return [_icon(item, label, canvas, box)]
    if kind == 'svg':
        place = _box(item, label, box, need=False) or _area(canvas)
        prim = {'kind': 'group', 'children': svg(item.get('svg'), place, canvas, label), 'label': label, 'drawing': True}
        _register(item, prim, label, canvas)
        return [prim]
    if kind == 'line':
        style = _style(item, label, canvas, filled=False, line_default=canvas.soft_line)
        points = [_number(item.get(key), f'{label} {key}', -4000, 4000) * UNIT for key in ('x1', 'y1', 'x2', 'y2')]
        prim = {'kind': 'connector', 'route': 'straight', 'x1': points[0], 'y1': points[1], 'x2': points[2], 'y2': points[3],
                'arrow': _choice(item.get('arrow'), f'{label} arrow', ('none', 'end', 'start', 'both'), 'none'), 'label': label, **style}
        prim['line_width'] = style['line_width'] if 'line_width' in item else 1.5
        _register(item, prim, label, canvas)
        return [prim]
    if kind == 'connector':
        style = _style(item, label, canvas, filled=False, line_default=canvas.soft_line)
        ends = [item.get('from'), item.get('to')]
        if not all(isinstance(end, str) and end for end in ends) or ends[0] == ends[1]:
            raise DrawingError(f'{label}: a connector needs from and to, the ids of two different shapes on this slide')
        prim = {'kind': 'connector', 'route': _choice(item.get('kind'), f'{label} kind', ('auto', 'straight', 'elbow', 'curve'), 'auto'),
                'arrow': _choice(item.get('arrow'), f'{label} arrow', ('none', 'end', 'start', 'both'), 'end'),
                'label': label, 'ends': ends, 'words': _lines(item.get('text'), f'{label} text'), **style}
        prim['line_width'] = style['line_width'] if 'line_width' in item else 1.5
        canvas.pending.append(prim)
        return [prim]
    if kind in {'polygon', 'polyline'}:
        points = item.get('points')
        least = 3 if kind == 'polygon' else 2
        if (not isinstance(points, list) or not least <= len(points) <= 2000
                or not all(isinstance(point, (list, tuple)) and len(point) == 2 for point in points)):
            raise DrawingError(f'{label}: points must be a list of at least {least} [x, y] pairs')
        pairs = [(_number(x, f'{label} point', -4000, 4000) * UNIT, _number(y, f'{label} point', -4000, 4000) * UNIT) for x, y in points]
        parts = [{'closed': kind == 'polygon', 'cmds': [('M', *pairs[0]), *[('L', *pair) for pair in pairs[1:]]]}]
        return [_path_prim(parts, item, label, canvas, filled=kind == 'polygon')]
    # path
    parts = transform_path(parse_path(item.get('d'), label), (UNIT, 0, 0, UNIT, 0, 0))
    return [_path_prim(parts, item, label, canvas, filled=True)]


def _icon(item, label, canvas, box):
    """One of the built-in line icons, as shapes in the colour asked for. It is square: in a wider or higher place it
    stands in the middle; with only a width (or a height) it is that large."""
    from . import icons
    name = item.get('name')
    if not isinstance(name, str) or name not in icons.ICONS:
        raise DrawingError(f'{label}: an icon needs name, one of: ' + ', '.join(icons.NAMES))
    found = color(item.get('color', 'accent'), f'{label} color', canvas.palette)
    if found is None:
        raise DrawingError(f'{label} color: an icon needs a colour')
    given = {key for key in ('x', 'y', 'w', 'h') if key in item}
    if box is None and 'x' in given and 'y' in given and len(given) == 3:
        side = _number(item['w' if 'w' in given else 'h'], f'{label} size', 1, 4000) * UNIT
        place = (_number(item['x'], f'{label} x', -4000, 4000) * UNIT, _number(item['y'], f'{label} y', -4000, 4000) * UNIT, side, side)
    else:
        place = _box(item, label, box, need=False)
        if place is None:
            raise DrawingError(f'{label} needs x, y and w (an icon is square), or put it into a row, column or grid')
    # Lines of about a twelfth of the icon's size look right from a thumbnail to a full slide; line_width (pt) says otherwise.
    side = min(place[2], place[3])
    weight = 1.8 if 'line_width' not in item else _number(item['line_width'], f'{label} line_width', .25, 40) / 72 / (side / 24)
    prim = {'kind': 'group', 'children': svg(icons.svg(name, found[0], weight), place, canvas, label), 'label': label, 'drawing': True}
    _register(item, prim, label, canvas)
    return prim


def _image(item, label, canvas, box):
    """A picture from a file. Its shape is kept: it is set into the place given (fit "contain") or fills it with the
    overhang cut off (fit "cover"); with only a width or only a height the other follows from the picture."""
    from . import pictures
    path = item.get('path')
    if not isinstance(path, str) or not 1 <= len(path) <= 4096:
        raise DrawingError(f'{label}: an image needs path, the PNG or JPEG file to show')
    if canvas.pictures is None:
        raise DrawingError(f'{label}: pictures cannot be read here')
    try:
        picture = canvas.pictures(path)
    except pictures.PictureError as exc:
        raise DrawingError(f'{label}: {exc}') from None
    fit = _choice(item.get('fit'), f'{label} fit', ('contain', 'cover'), 'contain')
    alt = item.get('alt', '')
    if not isinstance(alt, str) or len(alt) > 500:
        raise DrawingError(f'{label}: alt is a short text that says what the picture shows')
    shape = picture['width'] / picture['height']
    given = {key for key in ('x', 'y', 'w', 'h') if key in item}
    if box is None and 'x' in given and 'y' in given and len(given) == 3:
        # One side is given: the other follows from the picture.
        left, top = _number(item['x'], f'{label} x', -4000, 4000) * UNIT, _number(item['y'], f'{label} y', -4000, 4000) * UNIT
        if 'w' in given:
            width = _number(item['w'], f'{label} w', 1, 4000) * UNIT
            place = (left, top, width, width / shape)
        else:
            height = _number(item['h'], f'{label} h', 1, 4000) * UNIT
            place = (left, top, height * shape, height)
    elif box is None and given and len(given) != 4:
        raise DrawingError(f'{label}: give x and y with w or h (the other side follows from the picture), all four, or none '
                           '(the picture then takes the room of the slide)')
    else:
        place = _box(item, label, box, need=False) or _area(canvas)
    (left, top, width, height), crop = pictures.placed(picture, place, fit)
    prim = {'kind': 'picture', 'x': left, 'y': top, 'w': width, 'h': height, 'crop': crop, 'blob': picture['blob'], 'alt': _clean(alt).strip(),
            'pixels': (picture['width'], picture['height']), 'label': label, 'rot': _number(item.get('rotation', 0), f'{label} rotation', -360, 360) % 360}
    _register(item, prim, label, canvas)
    return prim


def _path_prim(parts, item, label, canvas, *, filled, style=None, words=None):
    canvas.segments += sum(len(part['cmds']) for part in parts)
    if canvas.segments > MAX_SEGMENTS:
        raise DrawingError(f'the shapes of this slide have more than {MAX_SEGMENTS} path segments in all; simplify the drawing')
    style = style or _style(item, label, canvas, filled=filled, line_default=None if filled else canvas.soft_line)
    left, top, right, bottom = path_box(parts)
    prim = {'kind': 'path', 'parts': parts, 'x': left, 'y': top, 'w': right - left, 'h': bottom - top, 'label': label,
            'arrow': _choice(item.get('arrow'), f'{label} arrow', ('none', 'end', 'start', 'both'), 'none'), **style}
    if not filled and 'line_width' not in item and style['line_width'] == 1.0:
        prim['line_width'] = 1.5
    prim.update(words or _words(item, label, canvas, prim['fill']))
    _fit_text(prim, label, canvas, share=(.7, .7))
    _register(item, prim, label, canvas)
    return prim


def _preset(kind, item, label, canvas, box):
    words = None
    if kind == 'text':
        words = _words(item, label, canvas, None, size=None)
        words['align'] = _choice(item.get('align'), f'{label} align', ('left', 'center', 'right'), 'left')
        words['valign'] = _choice(item.get('valign'), f'{label} valign', ('top', 'middle', 'bottom'), 'top')
        if not words['text']:
            raise DrawingError(f'{label}: a text shape needs text')
        place = _text_place(item, label, box, words, canvas)
        prim = {'kind': 'text', 'fill': None, 'line': None, 'line_width': 1.0, 'dash': 'solid', **words}
    else:
        place = _box(item, label, box)
        style = _style(item, label, canvas)
        prim = {'kind': 'preset', 'preset': kind, **style, **_words(item, label, canvas, style['fill'])}
        if kind == 'round_rect' and 'radius' in item:
            prim['radius'] = _number(item['radius'], f'{label} radius', 0, 2000) * UNIT
    prim.update({'x': place[0], 'y': place[1], 'w': place[2], 'h': place[3], 'label': label,
                 'rot': _number(item.get('rotation', 0), f'{label} rotation', -360, 360) % 360})
    _fit_text(prim, label, canvas, share=PRESETS[kind][1:3] if kind in PRESETS else (1, 1))
    _register(item, prim, label, canvas)
    return prim


def _text_place(item, label, box, words, canvas):
    """A text shape may leave out its width and height: it is then as large as its text at the size asked for."""
    from .slides import _units, height_needed
    if box is not None or all(key in item for key in ('x', 'y', 'w', 'h')):
        return _box(item, label, box)
    if 'x' not in item or 'y' not in item:
        raise DrawingError(f'{label} needs x and y (w and h may be left out: the text shape is then as large as its text)')
    points = words['size'] or 18
    words['size'], words['size_given'] = points, True
    left, top = _number(item['x'], f'{label} x', -4000, 4000) * UNIT, _number(item['y'], f'{label} y', -4000, 4000) * UNIT
    if 'w' in item:
        width = _number(item['w'], f'{label} w', 1, 4000) * UNIT
    else:
        width = min(max(_units(line) for line in words['text']) * points / 72 * 1.08 + .2, max(1.0, canvas.width - max(0.0, left) - .1))
    height = (_number(item['h'], f'{label} h', 1, 4000) * UNIT if 'h' in item
              else height_needed(words['text'], width - .16, points, spacing=1.15) + .14)
    return left, top, width, height


def _container(kind, item, label, canvas, box, depth, prefix):
    place = _box(item, label, box, need=False) or _area(canvas)
    children = item.get('shapes')
    if not isinstance(children, list) or not 1 <= len(children) <= 60:
        raise DrawingError(f'{label}: a {kind} needs shapes, a list of 1 to 60 shapes that it places for you')
    gap = _number(item.get('gap', 24), f'{label} gap', 0, 400) * UNIT
    left, top, width, height = place
    count = len(children)
    weights = [_number(child.get('weight', 1), f'{label} weight', .1, 20) if isinstance(child, dict) else 1.0 for child in children]
    cells = []
    if kind == 'grid':
        columns = int(_number(item.get('columns', math.ceil(math.sqrt(count))), f'{label} columns', 1, 12))
        rows = math.ceil(count / columns)
        cell_w, cell_h = (width - gap * (columns - 1)) / columns, (height - gap * (rows - 1)) / rows
        cells = [(left + (index % columns) * (cell_w + gap), top + (index // columns) * (cell_h + gap), cell_w, cell_h) for index in range(count)]
    else:
        along = width if kind == 'row' else height
        room, total, at = along - gap * (count - 1), sum(weights), 0.0
        for weight in weights:
            size = room * weight / total
            cells.append((left + at, top, size, height) if kind == 'row' else (left, top + at, width, size))
            at += size + gap
    if any(cell[2] < .15 or cell[3] < .15 for cell in cells):
        raise DrawingError(f'{label}: there is not enough room for {count} shapes; give the {kind} more room, a smaller gap or fewer shapes')
    prims = []
    for number, (child, cell) in enumerate(zip(children, cells), 1):
        child_label = f'{prefix}{_name(number, child)}'
        if not isinstance(child, dict) or child.get('type') not in ALLOWED:
            raise DrawingError(f'{child_label}: each shape is an object with a type ({TYPES_TEXT})')
        if child['type'] in {'line', 'connector', 'polygon', 'polyline', 'path', 'group'}:
            raise DrawingError(f'{child_label}: a {child["type"]} has its own place and cannot stand in a {kind}; list it beside the {kind}')
        unknown = set(child) - ALLOWED[child['type']]
        if unknown:
            raise DrawingError(f'{child_label}: a {child["type"]} does not take ' + ', '.join(sorted(map(str, unknown))[:8]))
        prims += _shape(child['type'], child, child_label, canvas, cell, depth + 1, f'{prefix}{number}.')
    return prims


def _flow(item, label, canvas, box, depth, prefix):
    """Boxes and arrows from their relations alone: nodes in layers along the direction, edges as connectors."""
    place = _box(item, label, box, need=False) or _area(canvas)
    nodes, edges = item.get('nodes'), item.get('edges', [])
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= 40 or not all(isinstance(node, dict) for node in nodes):
        raise DrawingError(f'{label}: a flow needs nodes, a list of 1 to 40 objects such as {{"id": "a", "text": "Start"}}')
    if not isinstance(edges, list) or len(edges) > 120:
        raise DrawingError(f'{label}: edges must be a list of at most 120 pairs such as ["a", "b"] or ["a", "b", "yes"]')
    direction = _choice(item.get('direction'), f'{label} direction', ('right', 'down'), 'right')
    ids = []
    for number, node in enumerate(nodes, 1):
        ident = node.get('id')
        if not isinstance(ident, str) or not ident or ident in ids:
            raise DrawingError(f'{label}: node {number} needs an id of its own')
        kind = node.get('type', 'round_rect')
        if kind not in PRESETS:
            raise DrawingError(f'{label}: node "{ident}" type must be one of ' + ', '.join(PRESETS))
        unknown = set(node) - (ALLOWED[kind] - BOX_KEYS - {'rotation', 'weight'})
        if unknown:
            raise DrawingError(f'{label}: node "{ident}" does not take ' + ', '.join(sorted(map(str, unknown))[:8]))
        ids.append(ident)
    links = []
    for edge in edges:
        if isinstance(edge, dict) and not set(edge) - {'from', 'to', 'text'}:
            edge = [edge.get('from'), edge.get('to'), *([edge['text']] if 'text' in edge else [])]
        if not isinstance(edge, (list, tuple)) or len(edge) not in (2, 3) or edge[0] not in ids or edge[1] not in ids or edge[0] == edge[1]:
            raise DrawingError(f'{label}: each edge is ["from id", "to id"] or ["from id", "to id", "label"] between two different nodes of this flow')
        links.append((edge[0], edge[1], edge[2] if len(edge) == 3 else None))
    # Layers: a node stands one layer after the last of the nodes that lead to it. An edge that closes a circle is left out of this.
    order, state, forward = [], {}, []

    def visit(node):
        state[node] = 1
        for a, b, _ in links:
            if a == node:
                if state.get(b) == 1:
                    continue   # back to a node on the way here: this edge closes a circle
                forward.append((a, b))
                if b not in state:
                    visit(b)
        state[node] = 2
        order.append(node)

    for ident in ids:
        if ident not in state:
            visit(ident)
    layer = {ident: 0 for ident in ids}
    for ident in reversed(order):
        for a, b in forward:
            if a == ident:
                layer[b] = max(layer[b], layer[a] + 1)
    layers = [[ident for ident in ids if layer[ident] == index] for index in range(max(layer.values()) + 1)]
    position = {ident: index for row in layers[:1] for index, ident in enumerate(row)}
    for row in layers[1:]:
        placed = {ident: index for index, ident in enumerate(row)}

        def weight(ident, placed=placed):
            before = [position[a] for a, b in forward if b == ident and a in position]
            return (sum(before) / len(before) if before else len(placed), placed[ident])
        row.sort(key=weight)
        position.update({ident: index for index, ident in enumerate(row)})
    left, top, width, height = place
    across = max(len(row) for row in layers)
    along_room, cross_room = (width, height) if direction == 'right' else (height, width)
    cell_along, cell_cross = along_room / len(layers), cross_room / across
    if direction == 'right':
        node_w, node_h = min(cell_along * .66, 3.3), min(cell_cross * .6, 1.5)
    else:
        node_w, node_h = min(cell_cross * .7, 3.3), min(cell_along * .56, 1.4)
    if node_w < .5 or node_h < .3:
        raise DrawingError(f'{label}: the flow does not fit its place ({len(layers)} steps, up to {across} side by side); give it more room or split it')
    prims, by_id = [], {node['id']: node for node in nodes}
    for index, row in enumerate(layers):
        start = (cross_room - len(row) * cell_cross) / 2
        for slot, ident in enumerate(row):
            centre_along, centre_cross = (index + .5) * cell_along, start + (slot + .5) * cell_cross
            cx, cy = (left + centre_along, top + centre_cross) if direction == 'right' else (left + centre_cross, top + centre_along)
            node = dict(by_id[ident])
            if 'fill' not in node and 'line' not in node:
                node['line'], node['line_width'] = 'accent', node.get('line_width', 1.5)
            canvas.add()
            prims.append(_preset(node.pop('type', 'round_rect'), node, f'{prefix}node "{ident}"', canvas, (cx - node_w / 2, cy - node_h / 2, node_w, node_h)))
    after = max(_bounds(prim)[3 if direction == 'right' else 2] for prim in prims)
    lanes = 0
    for a, b, words in links:
        canvas.add()
        if (a, b) not in forward:
            # An edge back to an earlier step goes round the outside (under the flow, or to its right), not through the boxes.
            (al, at, ar, ab), (bl, bt, br, bb) = _bounds(canvas.named[a]), _bounds(canvas.named[b])
            lane = after + .28 + .16 * lanes
            lanes += 1
            if direction == 'right':
                points = [((al + ar) / 2, ab), ((al + ar) / 2, lane), ((bl + br) / 2, lane), ((bl + br) / 2, bb)]
            else:
                points = [(ar, (at + ab) / 2), (lane, (at + ab) / 2), (lane, (bt + bb) / 2), (br, (bt + bb) / 2)]
            parts = [{'closed': False, 'cmds': [('M', *points[0]), *[('L', *point) for point in points[1:]]]}]
            x0, y0, x1, y1 = path_box(parts)
            name = f'{prefix}edge {a} to {b}'
            prims.append({'kind': 'path', 'parts': parts, 'x': x0, 'y': y0, 'w': x1 - x0, 'h': y1 - y0, 'label': name, 'arrow': 'end',
                          'fill': None, 'line': canvas.soft_line, 'line_width': 1.5, 'dash': 'solid', 'text': [], 'size': None,
                          'size_given': False, 'color': canvas.colors['text'], 'bold': False, 'align': 'center', 'valign': 'middle', 'edge': True})
            tag = _lines(words, f'{label} edge label')
            if tag:
                prims.append(_tag(tag, (points[1][0] + points[2][0]) / 2, (points[1][1] + points[2][1]) / 2, canvas, name))
            continue
        prim = {'kind': 'connector', 'route': 'auto', 'arrow': 'end', 'label': f'{prefix}edge {a} to {b}', 'ends': [a, b],
                'words': _lines(words, f'{label} edge label'), 'fill': None, 'line': canvas.soft_line, 'line_width': 1.5, 'dash': 'solid',
                'flow': direction}
        canvas.pending.append(prim)
        prims.append(prim)
    return prims


def _diagram(kind, item, label, canvas, box, depth, prefix):
    """A diagram laid out from what it says: its shapes are ordinary shapes of the canvas, placed here."""
    from . import diagrams
    place = _box(item, label, box, need=False) or _area(canvas)
    prims, told = [], len(canvas.adjusted)
    for number, part in enumerate(diagrams.expand(kind, item, label, place, canvas, prefix), 1):
        part = dict(part)
        along = part.pop('direction', None) if part['type'] == 'connector' else None
        ident, words = part.get('id'), part.get('text')
        words = words[0] if isinstance(words, list) and words else words
        if isinstance(ident, str) and not ident.startswith('~'):
            name = f'{label}: node "{ident[:40]}"'
        elif part['type'] == 'connector':
            name = f'{label}: the line from "{str(part.get("from"))[:40]}" to "{str(part.get("to"))[:40]}"'
        elif type(words) in (int, float) or (isinstance(words, str) and words.strip()):
            name = f'{label}: "{str(words)[:24]}"'
        else:
            name = f'{label}: a {part["type"]}'
        for prim in _shape(part['type'], part, name, canvas, None, depth + 1, f'{prefix}{number}.'):
            if along:
                prim['flow'] = along
            if str(prim.get('id', '')).startswith('~'):
                del prim['id']                     # a name the diagram used for its own lines, not the shape's name
            prim['part_of'] = label                # shapes of one diagram may lie on each other: that is how it is drawn
            prims.append(prim)
    del canvas.adjusted[told:]                     # the sizes were the diagram's own, not ones the model asked for
    return prims


def _bounds(prim):
    """(left, top, right, bottom) of a prim in inches; a group's is that of its children."""
    if prim['kind'] == 'group':
        boxes = [_bounds(child) for child in prim['children']]
        boxes = [box for box in boxes if box]
        return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)) if boxes else None
    if prim['kind'] == 'connector':
        if 'x1' not in prim:
            return None
        return min(prim['x1'], prim['x2']), min(prim['y1'], prim['y2']), max(prim['x1'], prim['x2']), max(prim['y1'], prim['y2'])
    if prim.get('rot'):
        # A turned shape takes the room of its turned box, around the same middle.
        turn = math.radians(prim['rot'])
        across, down = abs(math.cos(turn)), abs(math.sin(turn))
        half_w, half_h = (prim['w'] * across + prim['h'] * down) / 2, (prim['w'] * down + prim['h'] * across) / 2
        cx, cy = prim['x'] + prim['w'] / 2, prim['y'] + prim['h'] / 2
        return cx - half_w, cy - half_h, cx + half_w, cy + half_h
    return prim['x'], prim['y'], prim['x'] + prim['w'], prim['y'] + prim['h']


def connect(canvas):
    """Give every connector its two ends: the middles of the sides of its shapes that face each other."""
    labels = []
    for prim in canvas.pending:
        ends = [canvas.named.get(name) for name in prim['ends']]
        for name, end in zip(prim['ends'], ends):
            if end is None or end['kind'] == 'connector':
                known = ', '.join(sorted(name for name, shape in canvas.named.items() if shape['kind'] != 'connector')[:20]) or 'none'
                raise DrawingError(f'{prim["label"]}: there is no shape with the id "{name[:40]}" on this slide (ids: {known}). '
                                   'Give the two shapes an id and name them in from and to')
        (al, at, ar, ab), (bl, bt, br, bb) = _bounds(ends[0]), _bounds(ends[1])
        ax, ay, bx, by = (al + ar) / 2, (at + ab) / 2, (bl + br) / 2, (bt + bb) / 2
        dx, dy = bx - ax, by - ay
        if prim.get('flow'):
            horizontal = prim['flow'] == 'right' if abs(dx) > 1e-6 and abs(dy) > 1e-6 else abs(dx) >= abs(dy)
        else:
            horizontal = abs(dx) * ((ab - at) + (bb - bt)) >= abs(dy) * ((ar - al) + (br - bl))
        if horizontal:
            forward = dx >= 0
            start, end, sides = (ar if forward else al, ay), (bl if forward else br, by), (3 if forward else 1, 1 if forward else 3)
        else:
            forward = dy >= 0
            start, end, sides = (ax, ab if forward else at), (bx, bt if forward else bb), (2 if forward else 0, 0 if forward else 2)
        prim.update({'x1': start[0], 'y1': start[1], 'x2': end[0], 'y2': end[1], 'vertical': not horizontal})
        straight = abs(start[1] - end[1]) < .02 if horizontal else abs(start[0] - end[0]) < .02
        if prim['route'] == 'auto':
            prim['route'] = 'straight' if straight else 'elbow'
        prim['glue'] = [(shape, SITES[shape['preset']][side]) if shape['kind'] == 'preset' and shape['preset'] in SITES and not shape['rot']
                        else (shape, side) if shape['kind'] == 'picture' and not shape['rot'] else None for shape, side in zip(ends, sides)]
        if prim['words']:
            labels.append(_tag(prim['words'], (start[0] + end[0]) / 2, (start[1] + end[1]) / 2, canvas, prim['label']))
    return labels


def _tag(words, x, y, canvas, label):
    """The words that stand on a connector: a small text on the slide's own colour, so the line does not run through it."""
    from .slides import _units
    width = max(_units(line) for line in words) * 12 / 72 * 1.1 + .2
    height = len(words) * 12 * 1.25 / 72 + .1
    return {'kind': 'preset', 'preset': 'rect', 'x': x - width / 2, 'y': y - height / 2, 'w': width, 'h': height, 'rot': 0,
            'fill': {'color': canvas.colors['background'], 'alpha': 1.0}, 'line': None, 'line_width': 1.0, 'dash': 'solid',
            'text': words, 'size': 12, 'size_given': True, 'color': canvas.colors['text'], 'bold': False,
            'align': 'center', 'valign': 'middle', 'label': label + ' label', 'tag': True}


# --- what to tell the model ---------------------------------------------------------------------

def _overlap(a, b):
    width, height = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    return width * height if width > 0 and height > 0 else 0.0


def _units_text(value):
    return f'{round(value / UNIT):d}'


def check(prims, canvas):
    """What the model should fix: shapes outside the slide or over the title, texts that lie on each other or are hidden."""
    notes = []
    flat = []
    for prim in prims:
        box = _bounds(prim)
        if box:
            flat.append((prim, box))
    for prim, (left, top, right, bottom) in flat:
        out = []
        for amount, side in ((-left, 'left'), (-top, 'top'), (right - canvas.width, 'right'), (bottom - canvas.height, 'bottom')):
            if amount > .04:
                out.append(f'{_units_text(amount)} units past the {side} edge')
        if out:
            notes.append(f'{prim["label"]} reaches outside the slide ({", ".join(out)}); the slide is '
                         f'{_units_text(canvas.width)} x {_units_text(canvas.height)} units')
        elif canvas.top and top < canvas.top - .04 and bottom > .3:
            notes.append(f'{prim["label"]} lies over the slide\'s title; keep shapes below y = {_units_text(canvas.top)}, '
                         'or set "title_shown": false to use the whole slide')
    worded = [(prim, box) for prim, box in flat if prim['kind'] in {'preset', 'text', 'path'} and prim.get('text') and not prim.get('tag')]
    for index, (first, a) in enumerate(worded):
        for second, b in worded[index + 1:]:
            if first.get('part_of') and first.get('part_of') == second.get('part_of'):
                continue
            shared = _overlap(a, b)
            smaller = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
            inside = (a[0] <= b[0] + .02 and a[1] <= b[1] + .02 and a[2] >= b[2] - .02 and a[3] >= b[3] - .02) or \
                     (b[0] <= a[0] + .02 and b[1] <= a[1] + .02 and b[2] >= a[2] - .02 and b[3] >= a[3] - .02)
            if smaller > 0 and shared > .15 * smaller and not inside:
                notes.append(f'{first["label"]} and {second["label"]} overlap, and both carry text; move one of them or make them smaller')
    order = {id(prim): index for index, (prim, _) in enumerate(flat)}
    for prim, a in worded:
        for later, b in flat[order[id(prim)] + 1:]:
            fill = later.get('fill') if later['kind'] in {'preset', 'path'} else None
            solid = later['kind'] == 'picture' or (fill and (fill.get('alpha', 1.0) if 'color' in fill else 1.0) >= .6)
            area = (a[2] - a[0]) * (a[3] - a[1])
            if prim.get('part_of') and prim.get('part_of') == later.get('part_of'):
                continue
            if solid and not later.get('tag') and area > 0 and _overlap(a, b) >= .5 * area:
                notes.append(f'{prim["label"]} is hidden behind {later["label"]}, which is drawn after it; list the shape with the text later, '
                             'or give the covering shape "fill": "none" or an opacity')
                break
    return list(dict.fromkeys(notes))[:30]


# --- putting shapes in line ---------------------------------------------------------------------

ALIGN = ('left', 'center', 'right', 'top', 'middle', 'bottom')
ARRANGE_TEXT = ('{"align": "left|center|right|top|middle|bottom", "shapes": [ids], "to": an id or "slide" (optional)}, '
                '{"distribute": "horizontal|vertical", "shapes": [ids], "gap": units (optional)}, '
                '{"same": "width|height|size", "shapes": [ids], "to": an id (optional)}')


def arrange_boxes(boxes, steps, room):
    """Put boxes in line, one step after the other. ``boxes``: {id: [x, y, w, h]} in inches, changed in place;
    ``room``: the (x, y, w, h) that "slide" means. Returns the ids whose size was changed."""
    if not isinstance(steps, list) or not 1 <= len(steps) <= 40:
        raise DrawingError('arrange is a list of 1 to 40 steps, each one of: ' + ARRANGE_TEXT)
    known = ', '.join(sorted(boxes)[:20]) or 'none'
    resized = set()
    for number, step in enumerate(steps, 1):
        label = f'arrange step {number}'
        verbs = [key for key in ('align', 'distribute', 'same') if isinstance(step, dict) and key in step]
        if len(verbs) != 1 or set(step) - {'align', 'distribute', 'same', 'shapes', 'to', 'gap'}:
            raise DrawingError(f'{label}: a step is one of: ' + ARRANGE_TEXT)
        verb, names, to = verbs[0], step.get('shapes'), step.get('to')
        if (not isinstance(names, list) or not 1 <= len(names) <= 60 or not all(isinstance(name, str) for name in names)
                or len(set(names)) != len(names)):
            raise DrawingError(f'{label}: shapes is the list of the ids of the shapes to put in line, each once')
        for name in [*names, *([to] if to is not None and to != 'slide' else [])]:
            if not isinstance(name, str) or name not in boxes:
                raise DrawingError(f'{label}: there is no shape with the id "{str(name)[:40]}" on this slide (ids: {known}). '
                                   'Give the shapes an id to arrange them')
        if verb == 'align':
            how = _choice(step['align'], f'{label} align', ALIGN, '')
            if to == 'slide':
                left, top, width, height = room
            elif to is not None:
                left, top, width, height = boxes[to]
            elif len(names) >= 2:
                left, top = min(boxes[name][0] for name in names), min(boxes[name][1] for name in names)
                width = max(boxes[name][0] + boxes[name][2] for name in names) - left
                height = max(boxes[name][1] + boxes[name][3] for name in names) - top
            else:
                raise DrawingError(f'{label}: align needs two or more shapes, or "to": the id of the shape (or "slide") to align with')
            for name in names:
                box = boxes[name]
                if name == to:
                    continue
                if how == 'left':
                    box[0] = left
                elif how == 'center':
                    box[0] = left + (width - box[2]) / 2
                elif how == 'right':
                    box[0] = left + width - box[2]
                elif how == 'top':
                    box[1] = top
                elif how == 'middle':
                    box[1] = top + (height - box[3]) / 2
                else:
                    box[1] = top + height - box[3]
        elif verb == 'distribute':
            axis = 0 if _choice(step['distribute'], f'{label} distribute', ('horizontal', 'vertical'), '') == 'horizontal' else 1
            if to is not None:
                raise DrawingError(f'{label}: distribute spaces its shapes between the first and the last; it takes no "to"')
            order = sorted(names, key=lambda name: boxes[name][axis] + boxes[name][axis + 2] / 2)
            if 'gap' in step:
                if len(order) < 2:
                    raise DrawingError(f'{label}: distribute needs two or more shapes')
                gap = _number(step['gap'], f'{label} gap', 0, 4000) * UNIT
            elif len(order) >= 3:
                # The outer two stay where they are; the room between them is shared out evenly.
                span = boxes[order[-1]][axis] + boxes[order[-1]][axis + 2] - boxes[order[0]][axis]
                gap = (span - sum(boxes[name][axis + 2] for name in order)) / (len(order) - 1)
            else:
                raise DrawingError(f'{label}: distribute needs three or more shapes (the outer two stay, the others are spaced '
                                   'evenly between them), or a gap in units')
            cursor = boxes[order[0]][axis]
            for name in order:
                boxes[name][axis] = cursor
                cursor += boxes[name][axis + 2] + gap
        else:
            how = _choice(step['same'], f'{label} same', ('width', 'height', 'size'), '')
            if to == 'slide' or (to is None and len(names) < 2):
                raise DrawingError(f'{label}: same needs two or more shapes (they take the size of the first), or "to": the id of the shape to match')
            model = boxes[to if to is not None else names[0]]
            for name in names:
                box = boxes[name]
                wanted = (model[2] if how != 'height' else box[2], model[3] if how != 'width' else box[3])
                if abs(wanted[0] - box[2]) > 1e-6 or abs(wanted[1] - box[3]) > 1e-6:
                    box[2], box[3] = wanted
                    resized.add(name)
    return resized


def _move(prim, dx, dy):
    if prim['kind'] == 'group':
        for child in prim['children']:
            _move(child, dx, dy)
        return
    if prim['kind'] == 'connector':
        if 'x1' in prim:
            prim['x1'], prim['y1'], prim['x2'], prim['y2'] = prim['x1'] + dx, prim['y1'] + dy, prim['x2'] + dx, prim['y2'] + dy
        return
    prim['x'], prim['y'] = prim['x'] + dx, prim['y'] + dy
    if prim['kind'] == 'path':
        prim['parts'] = transform_path(prim['parts'], (1, 0, 0, 1, dx, dy))


def _arrange(steps, canvas):
    """The slide's arrange steps: shapes are put in line by their ids, after they were placed and before lines join them."""
    boxes = {}
    for name, prim in canvas.named.items():
        if prim['kind'] in {'group', 'connector'}:
            found = _bounds(prim)
            if found:
                boxes[name] = [found[0], found[1], found[2] - found[0], found[3] - found[1]]
        else:
            boxes[name] = [prim['x'], prim['y'], prim['w'], prim['h']]
    before = {name: list(box) for name, box in boxes.items()}
    resized = arrange_boxes(boxes, steps, (0.0, canvas.top, canvas.width, canvas.height - canvas.top))
    for name, box in boxes.items():
        prim, old = canvas.named[name], before[name]
        if name in resized:
            if prim['kind'] not in {'preset', 'text'}:
                raise DrawingError(f'arrange: "{name[:40]}" keeps the size it has (a picture, a free form, a line or a group is not '
                                   'stretched); "same" works on shapes and texts')
            prim['w'], prim['h'] = box[2], box[3]
            _fit_text(prim, prim['label'], canvas, prim.get('share', (1, 1)))
        if abs(box[0] - old[0]) > 1e-9 or abs(box[1] - old[1]) > 1e-9:
            _move(prim, box[0] - old[0], box[1] - old[1])


def polish(prims, canvas):
    """What would make a canvas look finished: not wrong, but the eye catches it. Shapes that are almost in line or
    almost of one size, uneven gaps, small text, a picture shown larger than its pixels allow."""
    notes = []
    boxed = [prim for prim in prims if prim['kind'] in {'preset', 'text', 'picture'} and not prim.get('part_of')
             and not prim.get('tag') and not prim.get('rot')][:40]
    name = lambda prim: f'"{prim["id"]}"' if prim.get('id') else prim['label']       # noqa: E731
    near = lambda a, b: UNIT * .6 < abs(a - b) <= UNIT * 8                             # noqa: E731

    def both(a, b):
        # The ids to name in the step, where both shapes have one.
        return json.dumps([a['id'], b['id']], ensure_ascii=False) if a.get('id') and b.get('id') else '[their ids]'
    lines, sizes = [], []
    for index, first in enumerate(boxed):
        for second in boxed[index + 1:]:
            a, b = first, second
            apart = max(a['x'] - b['x'] - b['w'], b['x'] - a['x'] - a['w']), max(a['y'] - b['y'] - b['h'], b['y'] - a['y'] - a['h'])
            if apart[0] < -.02 and apart[1] < -.02:
                continue                                 # one lies on the other: a label on a box, a picture in a frame
            for key, how, word in (('x', 'left', 'left edges'), ('y', 'top', 'tops')):
                side = 'w' if key == 'x' else 'h'
                edges = ((a[key], b[key], how, word), (a[key] + a[side] / 2, b[key] + b[side] / 2, 'center' if key == 'x' else 'middle', 'middles'),
                         (a[key] + a[side], b[key] + b[side], 'right' if key == 'x' else 'bottom', 'right edges' if key == 'x' else 'bottoms'))
                if any(abs(one - other) <= UNIT * .6 for one, other, _, _ in edges):
                    continue                             # in line by one of the three: the others differ because the sizes do
                # Only neighbours count: side by side for tops, one above the other for left edges.
                if (apart[1] if key == 'x' else apart[0]) > 3.0:
                    continue
                for one, other, how, word in edges:
                    if near(one, other):
                        lines.append(f'{name(a)} and {name(b)} are almost in line (their {word} are {_units_text(abs(one - other))} units apart); '
                                     f'put them in line with arrange: {{"align": "{how}", "shapes": {both(a, b)}}}')
                        break
            for side, word in (('w', 'width'), ('h', 'height')):
                if near(a[side], b[side]) and a['kind'] == b['kind'] != 'text':
                    sizes.append(f'{name(a)} and {name(b)} are almost of one {word} ({_units_text(a[side])} and {_units_text(b[side])} units); '
                                 f'make them equal with arrange: {{"same": "{word}", "shapes": {both(a, b)}}}')
    notes += lines[:4] + sizes[:3]
    # Three or more shapes of one row (or one column) with gaps that differ.
    for axis, side, other, far, how in (('x', 'w', 'y', 'h', 'horizontal'), ('y', 'h', 'x', 'w', 'vertical')):
        rows = {}
        for prim in boxed:
            if prim['kind'] != 'text':
                rows.setdefault((round(prim[other] / (UNIT * 4)), round(prim[far] / (UNIT * 4))), []).append(prim)
        for row in rows.values():
            row.sort(key=lambda prim: prim[axis])
            gaps = [second[axis] - first[axis] - first[side] for first, second in zip(row, row[1:])]
            if len(row) >= 3 and min(gaps) > 0 and UNIT * 2 < max(gaps) - min(gaps) and max(gaps) <= 2.5 * min(gaps):
                notes.append(f'{name(row[0])} to {name(row[-1])} stand in a line with uneven gaps ({", ".join(_units_text(gap) for gap in gaps[:6])} '
                             f'units); space them evenly with arrange: {{"distribute": "{how}", "shapes": [their ids]}}')
    small = [prim for prim in prims if prim['kind'] in {'preset', 'text', 'path'} and prim.get('text') and not prim.get('tag')
             and not prim.get('part_of') and (prim.get('size') or 12) < 11]
    if small:
        notes.append(f'{len(small)} text(s) are set below 11 pt (for example {name(small[0])} at {small[0]["size"]:g} pt), which is hard to read '
                     'on a screen in a room; give them more room or fewer words')
    used = sorted({prim['size'] for prim in boxed if prim['kind'] != 'picture' and prim.get('text') and prim.get('size')})
    if len(used) > 4:
        notes.append(f'the slide uses {len(used)} text sizes ({", ".join(f"{size:g}" for size in used)} pt); two or three look calmer. '
                     'Give shapes of one kind the same size')
    for prim in boxed:
        edge = min(prim['x'], prim['y'] if not canvas.top else 1.0, canvas.width - prim['x'] - prim['w'], canvas.height - prim['y'] - prim['h'])
        if UNIT * 1.5 < edge < UNIT * 14:
            notes.append(f'{name(prim)} stands {_units_text(edge)} units from the edge of the slide; keep a margin of 40 or more, '
                         'or let it run to the edge')
            break
    for prim in prims:
        if prim['kind'] == 'picture' and prim.get('pixels'):
            shown = prim['pixels'][0] * (1 - prim['crop'][0] - prim['crop'][2]) / max(prim['w'], .01)
            if shown < 70:
                notes.append(f'{name(prim)} is shown larger than its pixels allow ({shown:.0f} to the inch) and will look blurred; '
                             'show it smaller or use a larger picture')
    return list(dict.fromkeys(notes))[:10]


# --- SVG ----------------------------------------------------------------------------------------

_SVG_DEFAULT = {'fill': 'black', 'stroke': 'none', 'stroke-width': '1', 'opacity': 1.0, 'fill-opacity': '1', 'stroke-opacity': '1',
                'font-size': '16', 'font-weight': 'normal', 'text-anchor': 'start', 'stroke-dasharray': 'none',
                'marker-end': 'none', 'marker-start': 'none', 'color': 'black'}
_SVG_INHERITED = set(_SVG_DEFAULT) - {'opacity'}
_SVG_SKIPPED = {'title', 'desc', 'metadata', 'defs', 'style', 'linearGradient', 'radialGradient', 'marker', 'symbol', 'stop'}


def _local(tag):
    return tag.rsplit('}', 1)[-1] if isinstance(tag, str) else ''


def _length(value, label, default=0.0):
    if value is None or not str(value).strip():
        return default
    text = str(value).strip()
    match = _NUMBER.match(text)
    if not match or text[match.end():].strip() not in {'', 'px', 'pt', 'em', 'rem', 'mm', 'cm', 'in', 'pc'} or text.endswith('%'):
        raise DrawingError(f'{label}: "{text[:30]}" is not a length (use plain numbers; percentages are not supported)')
    number = float(match.group())
    return number * {'pt': 4 / 3, 'mm': 96 / 25.4, 'cm': 96 / 2.54, 'in': 96.0, 'pc': 16.0, 'em': 16.0, 'rem': 16.0}.get(text[match.end():].strip(), 1.0)


def _svg_transform(text, label):
    matrix = IDENTITY
    for name, body in re.findall(r'([a-zA-Z]+)\s*\(([^)]*)\)', text or ''):
        try:
            values = [float(part) for part in re.split(r'[\s,]+', body.strip()) if part]
        except ValueError:
            raise DrawingError(f'{label}: transform "{name}({body[:30]})" has a value that is not a number') from None
        if name == 'translate' and len(values) in (1, 2):
            step = (1, 0, 0, 1, values[0], values[1] if len(values) == 2 else 0)
        elif name == 'scale' and len(values) in (1, 2):
            step = (values[0], 0, 0, values[-1], 0, 0)
        elif name == 'rotate' and len(values) in (1, 3):
            angle = math.radians(values[0])
            step = (math.cos(angle), math.sin(angle), -math.sin(angle), math.cos(angle), 0, 0)
            if len(values) == 3:
                step = _mul(_mul((1, 0, 0, 1, values[1], values[2]), step), (1, 0, 0, 1, -values[1], -values[2]))
        elif name == 'matrix' and len(values) == 6:
            step = tuple(values)
        elif name == 'skewX' and len(values) == 1:
            step = (1, 0, math.tan(math.radians(values[0])), 1, 0, 0)
        elif name == 'skewY' and len(values) == 1:
            step = (1, math.tan(math.radians(values[0])), 0, 1, 0, 0)
        else:
            raise DrawingError(f'{label}: transform "{name}" is not supported or has the wrong number of values')
        matrix = _mul(matrix, step)
    return matrix


def _declarations(text):
    return {name.strip().lower(): value.strip() for name, _, value in (part.partition(':') for part in (text or '').split(';')) if value.strip()}


def svg(text, place, canvas, label):
    """An SVG drawing as prims inside ``place`` (left, top, width, height in inches), its view box fitted and centred."""
    if not isinstance(text, str) or not text.strip():
        raise DrawingError(f'{label}: svg must be the text of an SVG drawing, such as \'<svg viewBox="0 0 400 300">...</svg>\'')
    if len(text) > MAX_SVG_CHARS:
        raise DrawingError(f'{label}: the SVG is longer than {MAX_SVG_CHARS} characters; simplify the drawing')
    lowered = text.lower()
    if '<!doctype' in lowered or '<!entity' in lowered:
        raise DrawingError(f'{label}: an SVG with a document type or entities is not accepted; send the <svg> element alone')
    try:
        root = ET.fromstring(text.strip())
    except ET.ParseError as exc:
        raise DrawingError(f'{label}: the SVG is not well-formed XML ({str(exc)[:80]}); close every element and quote every attribute') from None
    if _local(root.tag) != 'svg':
        raise DrawingError(f'{label}: the outermost element must be <svg>')
    view = [float(part) for part in re.split(r'[\s,]+', (root.get('viewBox') or '').strip()) if _NUMBER.fullmatch(part)]
    if len(view) != 4:
        view = [0.0, 0.0, _length(root.get('width'), f'{label} width'), _length(root.get('height'), f'{label} height')]
    if view[2] <= 0 or view[3] <= 0:
        raise DrawingError(f'{label}: the <svg> element needs a viewBox such as viewBox="0 0 400 300"')
    left, top, width, height = place
    scale = min(width / view[2], height / view[3])
    base = (scale, 0, 0, scale, left + (width - view[2] * scale) / 2 - view[0] * scale, top + (height - view[3] * scale) / 2 - view[1] * scale)
    by_id, rules, skipped = {}, [], set()
    for element in root.iter():
        if element.get('id'):
            by_id[element.get('id')] = element
        if _local(element.tag) == 'style':
            for selector, body in re.findall(r'([^{}]+)\{([^}]*)\}', element.text or ''):
                for name in selector.split(','):
                    name = name.strip()
                    if re.fullmatch(r'\.[\w-]+', name) or re.fullmatch(r'[a-zA-Z]+', name) or re.fullmatch(r'#[\w-]+', name):
                        rules.append((name, _declarations(body)))
                    else:
                        skipped.add(f'style rule "{name[:30]}"')
    state = {'count': 0, 'by_id': by_id, 'rules': rules, 'skipped': skipped, 'canvas': canvas, 'label': label}
    prims = []
    _svg_children(root, base, dict(_SVG_DEFAULT), state, prims, 0)
    if not prims:
        raise DrawingError(f'{label}: the SVG draws nothing that can be shown (it needs rect, circle, ellipse, line, polyline, polygon, path or text)')
    if skipped:
        canvas.adjusted.append(f'{label}: left out of the drawing, because it cannot be shown as shapes: ' + ', '.join(sorted(skipped)[:12]))
    return prims


def _svg_style(element, inherited, state):
    style = {key: value for key, value in inherited.items() if key in _SVG_INHERITED}
    style['opacity'] = inherited['opacity']
    tag = _local(element.tag)
    classes = (element.get('class') or '').split()
    # Presentation attributes are the weakest, a style sheet is stronger, the style attribute strongest.
    attributes = {key: element.get(key) for key in _SVG_DEFAULT if element.get(key) is not None}
    sheet = {}
    for selector, body in state['rules']:
        if selector == tag or (selector[0] == '.' and selector[1:] in classes) or (selector[0] == '#' and selector[1:] == element.get('id')):
            sheet.update(body)
    own = {**attributes, **sheet, **_declarations(element.get('style'))}
    for key, value in own.items():
        if key == 'opacity':
            try:
                style['opacity'] = inherited['opacity'] * min(1.0, max(0.0, float(value.rstrip('%')) / (100 if value.endswith('%') else 1)))
            except ValueError:
                pass
        elif key in _SVG_DEFAULT and value != 'inherit':
            style[key] = value
    return style


def _svg_paint(value, style, state, label, which):
    """A fill or a stroke of an SVG element as our fill record, or None."""
    text = (value or '').strip()
    if text in {'', 'none', 'transparent'}:
        return None
    if text.lower() == 'currentcolor':
        text = style.get('color', 'black')
    share = style['opacity']
    try:
        raw = style[f'{which}-opacity'].strip()
        share *= min(1.0, max(0.0, float(raw.rstrip('%')) / (100 if raw.endswith('%') else 1)))
    except ValueError:
        pass
    match = re.match(r'url\(\s*["\']?#([^"\')\s]+)["\']?\s*\)', text)
    if match:
        gradient = _svg_gradient(match.group(1), state, share, label)
        if gradient:
            return gradient
        fallback = text[match.end():].strip()
        if not fallback or fallback == 'none':
            state['skipped'].add(f'paint "{text[:30]}"')
            return None
        text = fallback
    found = color(text, f'{label} {which}')
    return None if found is None else {'color': found[0], 'alpha': found[1] * share}


def _svg_gradient(ident, state, share, label, depth=0):
    element = state['by_id'].get(ident)
    if element is None or _local(element.tag) not in {'linearGradient', 'radialGradient'} or depth > 4:
        return None
    stops = []
    for stop in element:
        if _local(stop.tag) != 'stop':
            continue
        declared = {**{key: stop.get(key) for key in ('offset', 'stop-color', 'stop-opacity') if stop.get(key) is not None}, **_declarations(stop.get('style'))}
        offset = str(declared.get('offset', '0')).strip()
        try:
            position = float(offset.rstrip('%')) / (100 if offset.endswith('%') else 1)
            alpha = float(str(declared.get('stop-opacity', '1')).strip())
        except ValueError:
            raise DrawingError(f'{label}: a gradient stop has an offset or opacity that is not a number') from None
        found = color(str(declared.get('stop-color', 'black')), f'{label} stop-color')
        if found:
            stops.append((min(1.0, max(0.0, position)), found[0], found[1] * min(1.0, max(0.0, alpha)) * share))
    if not stops:
        link = element.get('href') or element.get('{http://www.w3.org/1999/xlink}href') or ''
        linked = _svg_gradient(link[1:], state, share, label, depth + 1) if link.startswith('#') else None
        if not linked:
            return None
        stops = linked['stops']
    if len(stops) == 1:
        return {'color': stops[0][1], 'alpha': stops[0][2]}
    stops = sorted(stops[:8], key=lambda stop: stop[0])
    if _local(element.tag) == 'radialGradient':
        return {'stops': stops, 'angle': 0.0, 'radial': True}

    def part(name, default):
        raw = (element.get(name) or default).strip()
        try:
            return float(raw.rstrip('%')) / (100 if raw.endswith('%') else 1)
        except ValueError:
            return float(default.rstrip('%')) / 100
    dx, dy = part('x2', '100%') - part('x1', '0%'), part('y2', '0%') - part('y1', '0%')
    return {'stops': stops, 'angle': math.degrees(math.atan2(dy, dx)) % 360, 'radial': False}


def _svg_children(parent, matrix, style, state, prims, depth):
    if depth > 24:
        raise DrawingError(f'{state["label"]}: the SVG is nested too deeply')
    for element in parent:
        tag = _local(element.tag)
        if not tag or tag in _SVG_SKIPPED:
            continue
        state['count'] += 1
        if state['count'] > 5000:
            raise DrawingError(f'{state["label"]}: the SVG has too many elements; simplify the drawing')
        name = f'{state["label"]} <{tag}>'
        own = _mul(matrix, _svg_transform(element.get('transform'), name))
        look = _svg_style(element, style, state)
        if tag in {'g', 'svg', 'a', 'switch'}:
            _svg_children(element, own, look, state, prims, depth + 1)
        elif tag == 'use':
            link = element.get('href') or element.get('{http://www.w3.org/1999/xlink}href') or ''
            target = state['by_id'].get(link[1:]) if link.startswith('#') else None
            if target is None or _local(target.tag) in _SVG_SKIPPED - {'symbol'}:
                state['skipped'].add(f'use of "{link[:30]}"')
                continue
            moved = _mul(own, (1, 0, 0, 1, _length(element.get('x'), name), _length(element.get('y'), name)))
            holder = ET.Element('g')
            if _local(target.tag) == 'symbol':
                holder.extend(list(target))
            else:
                holder.append(target)
            _svg_children(holder, moved, look, state, prims, depth + 1)
        elif tag in {'rect', 'circle', 'ellipse', 'line', 'polyline', 'polygon', 'path', 'text'}:
            prim = _svg_element(tag, element, own, look, state, name)
            if prim:
                state['canvas'].add()
                prims.append(prim)
        else:
            state['skipped'].add(f'<{tag}>')


def _svg_element(tag, element, matrix, look, state, name):
    canvas = state['canvas']
    scale = math.sqrt(abs(matrix[0] * matrix[3] - matrix[1] * matrix[2]))  # inches per unit of the drawing here
    upright = abs(matrix[1]) < 1e-9 and abs(matrix[2]) < 1e-9 and matrix[0] > 0 and matrix[3] > 0

    def number(key, default=0.0):
        return _length(element.get(key), f'{name} {key}', default)

    if tag == 'text':
        return _svg_text(element, matrix, look, state, name, scale)
    fill = None if tag in {'line', 'polyline'} and look['fill'] == 'black' and element.get('fill') is None else _svg_paint(look['fill'], look, state, name, 'fill')
    if tag == 'line':
        fill = None
    stroke = _svg_paint(look['stroke'], look, state, name, 'stroke')
    width = _length(look['stroke-width'], f'{name} stroke-width', 1.0) * scale * 72
    if not fill and not stroke:
        return None
    style = {'fill': fill, 'line': fill_color(stroke) if stroke else None, 'line_width': min(60.0, max(.25, width)),
             'dash': 'solid' if look['stroke-dasharray'] in {'none', '', '0'} else 'dash'}
    if style['dash'] == 'dash':
        parts = [part for part in re.split(r'[\s,]+', look['stroke-dasharray']) if part]
        try:
            if parts and float(parts[0].rstrip('px')) <= 2.2 * float(_length(look['stroke-width'], name, 1.0) or 1.0):
                style['dash'] = 'dot'
        except ValueError:
            pass
    arrow = {(False, False): 'none', (False, True): 'end', (True, False): 'start', (True, True): 'both'}[
        (look['marker-start'] not in {'none', ''}, look['marker-end'] not in {'none', ''})]
    empty = {'text': [], 'size': None, 'size_given': False, 'color': canvas.colors['text'], 'bold': False, 'align': 'center', 'valign': 'middle'}
    if tag == 'line':
        (x1, y1), (x2, y2) = _apply(matrix, number('x1'), number('y1')), _apply(matrix, number('x2'), number('y2'))
        if not style['line'] or (x1, y1) == (x2, y2):
            return None
        return {'kind': 'connector', 'route': 'straight', 'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2, 'arrow': arrow, 'label': name, **style}
    if tag == 'rect':
        w, h = number('width'), number('height')
        if w <= 0 or h <= 0:
            return None
        rx = number('rx', -1.0)
        ry = number('ry', rx)
        rx = ry if rx < 0 else rx
        rx, ry = min(max(rx, 0.0), w / 2), min(max(ry, 0.0), h / 2)
        x, y = number('x'), number('y')
        if upright:
            left, top = _apply(matrix, x, y)
            prim = {'kind': 'preset', 'preset': 'round_rect' if rx > 0 else 'rect', 'x': left, 'y': top, 'w': w * matrix[0], 'h': h * matrix[3],
                    'rot': 0, 'label': name, **style, **empty}
            if rx > 0:
                prim['radius'] = min(rx * matrix[0], ry * matrix[3])
            return prim
        if rx > 0:
            k = .5523
            data = (f'M{x + rx} {y} H{x + w - rx} C{x + w - rx + rx * k} {y} {x + w} {y + ry - ry * k} {x + w} {y + ry} V{y + h - ry} '
                    f'C{x + w} {y + h - ry + ry * k} {x + w - rx + rx * k} {y + h} {x + w - rx} {y + h} H{x + rx} '
                    f'C{x + rx - rx * k} {y + h} {x} {y + h - ry + ry * k} {x} {y + h - ry} V{y + ry} C{x} {y + ry - ry * k} {x + rx - rx * k} {y} {x + rx} {y} Z')
        else:
            data = f'M{x} {y} H{x + w} V{y + h} H{x} Z'
        parts = parse_path(data, name)
    elif tag in {'circle', 'ellipse'}:
        rx = number('r') if tag == 'circle' else number('rx')
        ry = rx if tag == 'circle' else number('ry')
        cx, cy = number('cx'), number('cy')
        if rx <= 0 or ry <= 0:
            return None
        if upright:
            left, top = _apply(matrix, cx - rx, cy - ry)
            return {'kind': 'preset', 'preset': 'ellipse', 'x': left, 'y': top, 'w': 2 * rx * matrix[0], 'h': 2 * ry * matrix[3], 'rot': 0,
                    'label': name, **style, **empty}
        parts = parse_path(f'M{cx - rx} {cy} A{rx} {ry} 0 1 0 {cx + rx} {cy} A{rx} {ry} 0 1 0 {cx - rx} {cy} Z', name)
    elif tag in {'polyline', 'polygon'}:
        values = [float(part) for part in _NUMBER.findall(element.get('points') or '')]
        if len(values) < 4 or len(values) % 2:
            return None
        pairs = list(zip(values[0::2], values[1::2]))
        parts = [{'closed': tag == 'polygon', 'cmds': [('M', *pairs[0]), *[('L', *pair) for pair in pairs[1:]]]}]
    else:
        if not (element.get('d') or '').strip():
            return None
        parts = parse_path(element.get('d'), name)
    parts = transform_path(parts, matrix)
    left, top, right, bottom = path_box(parts)
    canvas.segments += sum(len(part['cmds']) for part in parts)
    if canvas.segments > MAX_SEGMENTS:
        raise DrawingError(f'the shapes of this slide have more than {MAX_SEGMENTS} path segments in all; simplify the drawing')
    return {'kind': 'path', 'parts': parts, 'x': left, 'y': top, 'w': right - left, 'h': bottom - top, 'label': name, 'arrow': arrow, **style, **empty}


def _svg_text(element, matrix, look, state, name, scale):
    from .slides import _units
    canvas = state['canvas']
    lines, current = [], []

    def gather(node, first=True):
        nonlocal current
        if not first and _local(node.tag) == 'tspan' and (node.get('x') is not None or node.get('dy') is not None) and ''.join(current).strip():
            lines.append(''.join(current))
            current = []
        if node.text:
            current.append(node.text)
        for child in node:
            if _local(child.tag) in {'tspan', 'a', 'textPath'}:
                gather(child, False)
            if child.tail:
                current.append(child.tail)

    gather(element)
    if ''.join(current).strip():
        lines.append(''.join(current))
    lines = [_clean(' '.join(line.split())) for line in lines if line.strip()][:40]
    paint = _svg_paint(look['fill'], look, state, name, 'fill')
    if not lines or not paint:
        return None
    size = _length(look['font-size'], f'{name} font-size', 16.0)
    points = min(200.0, max(4.0, round(size * scale * 72 * 2) / 2))
    width = max(_units(line) for line in lines) * points / 72 * 1.08 + .12
    line_height = points * 1.2 / 72
    height = len(lines) * line_height + .06
    x, y = _apply(matrix, _length(element.get('x'), f'{name} x'), _length(element.get('y'), f'{name} y'))
    anchor = look['text-anchor']
    left = x - (width / 2 if anchor == 'middle' else width - .06 if anchor == 'end' else .06)
    return {'kind': 'text', 'x': left, 'y': y - points * .92 / 72 - .03, 'w': width, 'h': height,
            'rot': math.degrees(math.atan2(matrix[1], matrix[0])) % 360, 'fill': None, 'line': None, 'line_width': 1.0, 'dash': 'solid',
            'text': lines, 'size': points, 'size_given': True, 'color': fill_color(paint), 'bold': look['font-weight'] in {'bold', 'bolder', '600', '700', '800', '900'},
            'align': {'middle': 'center', 'end': 'right'}.get(anchor, 'left'), 'valign': 'top', 'label': name, 'tight': True}


# --- one canvas ---------------------------------------------------------------------------------

def sheet(items, colors, width, height, top=0.0, pictures=None, arrange=None):
    """One canvas slide worked out: {'prims', 'adjusted', 'to_fix', 'to_polish'}."""
    state = Canvas(colors, width, height, top, pictures)
    prims = shapes(items, state)
    if arrange is not None:
        _arrange(arrange, state)
    flat = list(prims)
    prims += connect(state)
    to_fix = list(dict.fromkeys([*state.to_fix, *check(prims, state)]))[:30]
    return {'prims': prims, 'adjusted': list(dict.fromkeys(state.adjusted))[:20], 'to_fix': to_fix, 'to_polish': polish(flat, state)}


def canvas(items, colors, width, height, top=0.0, pictures=None):
    """The prims of one canvas slide and what to tell the model: (prims, adjusted, to_fix)."""
    found = sheet(items, colors, width, height, top, pictures)
    return found['prims'], found['adjusted'], found['to_fix']


def count(prims):
    return sum(count(prim['children']) if prim['kind'] == 'group' else 1 for prim in prims)


# --- into the presentation ----------------------------------------------------------------------

def write(deck, target, prims, made=None):
    """Put prims into a slide's shapes (or a group's), in their order. ``made`` maps a prim to its shape for connectors."""
    from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
    from pptx.util import Inches
    made = {} if made is None else made
    for prim in prims:
        kind = prim['kind']
        if kind == 'group':
            if not prim['children']:
                continue
            group = target.add_group_shape()
            write(deck, group.shapes, prim['children'], made)
            if prim.get('id'):
                group.name = prim['id'][:60]
            made[id(prim)] = group
            continue
        if kind == 'picture':
            made[id(prim)] = _picture(target, prim)
            continue
        if kind == 'connector':
            shape = _connector(target, prim, made, MSO_CONNECTOR)
        elif kind == 'text':
            shape = target.add_textbox(Inches(prim['x']), Inches(prim['y']), Inches(max(prim['w'], .02)), Inches(max(prim['h'], .02)))
        else:
            shape = target.add_shape(MSO_SHAPE.RECTANGLE if kind == 'path' else getattr(MSO_SHAPE, PRESETS[prim['preset']][0]),
                                     Inches(prim['x']), Inches(prim['y']), Inches(max(prim['w'], .01)), Inches(max(prim['h'], .01)))
            if kind == 'path':
                _geometry(shape, prim)
            elif prim.get('radius') is not None and min(prim['w'], prim['h']) > 0:
                shape.adjustments[0] = min(.5, prim['radius'] / min(prim['w'], prim['h']))
        _look(shape, prim)
        if kind != 'connector':
            if prim.get('rot'):
                shape.rotation = prim['rot']
            _text(deck, shape, prim)
        if prim.get('id'):
            shape.name = prim['id'][:60]
        made[id(prim)] = shape
    return made


def _picture(target, prim):
    import io
    from pptx.util import Inches
    shape = target.add_picture(io.BytesIO(prim['blob']), Inches(prim['x']), Inches(prim['y']), Inches(max(prim['w'], .01)), Inches(max(prim['h'], .01)))
    shape.crop_left, shape.crop_top, shape.crop_right, shape.crop_bottom = prim['crop']
    if prim.get('rot'):
        shape.rotation = prim['rot']
    # What the picture shows, for someone who has the slide read out. The library puts a file name there otherwise.
    shape._element.nvPicPr.cNvPr.set('descr', prim['alt'])
    shape.name = (prim.get('id') or 'Picture')[:60]
    return shape


def _drop_style(shape):
    """The template's style gives a shape a blue fill, a shadow and white text; what a shape looks like is said here instead."""
    from pptx.oxml.ns import qn
    for style in shape._element.findall(qn('p:style')):
        shape._element.remove(style)


def _connector(target, prim, made, kinds):
    from pptx.util import Inches
    route = {'straight': kinds.STRAIGHT, 'elbow': kinds.ELBOW, 'curve': kinds.CURVE}[prim['route']]
    x1, y1, x2, y2 = prim['x1'], prim['y1'], prim['x2'], prim['y2']
    shape = target.add_connector(route, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    if prim.get('vertical') and prim['route'] != 'straight' and abs(x1 - x2) > .01:
        # A bent or curved connector runs sideways first. One that joins a bottom to a top runs down first: the same
        # shape turned a quarter, in a frame as wide as the way down and as high as the way across.
        from pptx.oxml.ns import qn
        frame = shape._element.find(qn('p:spPr')).find(qn('a:xfrm'))
        along, across = abs(y2 - y1), abs(x2 - x1)
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        shape.left, shape.top, shape.width, shape.height = Inches(cx - along / 2), Inches(cy - across / 2), Inches(along), Inches(across)
        frame.set('rot', '5400000')
        for name, on in (('flipH', y2 < y1), ('flipV', x2 > x1)):
            if on:
                frame.set(name, '1')
            elif name in frame.attrib:
                del frame.attrib[name]
    for (end, connect_to) in zip(prim.get('glue') or (), (shape._connect_begin_to, shape._connect_end_to)):
        if end and id(end[0]) in made:
            connect_to(made[id(end[0])], end[1])
    return shape


def _geometry(shape, prim):
    """Replace the rectangle's outline by the path, in the shape's own frame (EMU from its top left corner)."""
    from pptx.oxml.ns import qn
    properties = shape._element.find(qn('p:spPr'))
    preset = properties.find(qn('a:prstGeom'))
    left, top = prim['x'], prim['y']
    width, height = max(1, round(prim['w'] * EMU)), max(1, round(prim['h'] * EMU))
    custom = properties.makeelement(qn('a:custGeom'), {})
    for name in ('a:avLst', 'a:gdLst', 'a:ahLst', 'a:cxnLst'):
        custom.append(custom.makeelement(qn(name), {}))
    custom.append(custom.makeelement(qn('a:rect'), {'l': 'l', 't': 't', 'r': 'r', 'b': 'b'}))
    paths = custom.makeelement(qn('a:pathLst'), {})
    custom.append(paths)
    path = paths.makeelement(qn('a:path'), {'w': str(width), 'h': str(height)})
    if not prim.get('fill'):
        path.set('fill', 'none')
    paths.append(path)

    def point(parent, x, y):
        parent.append(parent.makeelement(qn('a:pt'), {'x': str(min(width, max(0, round((x - left) * EMU)))),
                                                      'y': str(min(height, max(0, round((y - top) * EMU))))}))

    for part in prim['parts']:
        for cmd in part['cmds']:
            node = path.makeelement(qn({'M': 'a:moveTo', 'L': 'a:lnTo', 'C': 'a:cubicBezTo'}[cmd[0]]), {})
            for index in range(1, len(cmd), 2):
                point(node, cmd[index], cmd[index + 1])
            path.append(node)
        if part['closed']:
            path.append(path.makeelement(qn('a:close'), {}))
    properties.replace(preset, custom)


def _look(shape, prim):
    from pptx.dml.color import RGBColor
    from pptx.enum.dml import MSO_LINE
    from pptx.oxml.ns import qn
    from pptx.util import Pt
    _drop_style(shape)
    fill = prim.get('fill')
    if prim['kind'] in {'preset', 'path'}:
        if not fill:
            shape.fill.background()
        elif 'color' in fill:
            shape.fill.solid()
            shape.fill.fore_color.rgb = RGBColor.from_string(fill['color'])
            if fill['alpha'] < .995:
                solid = shape._element.find(qn('p:spPr')).find(qn('a:solidFill'))[0]
                solid.append(solid.makeelement(qn('a:alpha'), {'val': str(round(max(0.0, fill['alpha']) * 100000))}))
        else:
            shape.fill.gradient()
            gradient = shape._element.find(qn('p:spPr')).find(qn('a:gradFill'))
            for child in list(gradient):
                gradient.remove(child)
            gradient.set('rotWithShape', '1')
            stops = gradient.makeelement(qn('a:gsLst'), {})
            gradient.append(stops)
            for position, hue, alpha in fill['stops']:
                stop = stops.makeelement(qn('a:gs'), {'pos': str(round(position * 100000))})
                tint = stop.makeelement(qn('a:srgbClr'), {'val': hue})
                if alpha < .995:
                    tint.append(tint.makeelement(qn('a:alpha'), {'val': str(round(max(0.0, alpha) * 100000))}))
                stop.append(tint)
                stops.append(stop)
            if fill.get('radial'):
                way = gradient.makeelement(qn('a:path'), {'path': 'circle'})
                way.append(way.makeelement(qn('a:fillToRect'), {'l': '50000', 't': '50000', 'r': '50000', 'b': '50000'}))
                gradient.append(way)
            else:
                gradient.append(gradient.makeelement(qn('a:lin'), {'ang': str(round(fill['angle'] * 60000) % 21600000), 'scaled': '0'}))
    if prim['kind'] == 'text':
        return
    if not prim.get('line'):
        shape.line.fill.background()
        return
    shape.line.color.rgb = RGBColor.from_string(prim['line'])
    shape.line.width = Pt(prim['line_width'])
    if prim['dash'] != 'solid':
        shape.line.dash_style = MSO_LINE.DASH if prim['dash'] == 'dash' else MSO_LINE.ROUND_DOT
    arrow = prim.get('arrow', 'none')
    if arrow != 'none':
        line = shape.line._get_or_add_ln()
        for name, on in (('a:headEnd', arrow in {'start', 'both'}), ('a:tailEnd', arrow in {'end', 'both'})):
            if on:
                line.append(line.makeelement(qn(name), {'type': 'triangle', 'w': 'med', 'len': 'med'}))


def _text(deck, shape, prim):
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Inches
    if not prim.get('text'):
        return
    frame = deck._frame(shape, anchor=prim['valign'])
    margin = Inches(.03 if prim.get('tight') else .08)
    frame.margin_left = frame.margin_right = margin
    frame.margin_top = frame.margin_bottom = Inches(.02 if prim.get('tight') else .05)
    if prim.get('tight'):
        frame.word_wrap = False   # a text of a drawing stands where it was put, on one line
    deck._paragraphs(frame, prim['text'], prim['size'] or 18, prim['color'], bold=prim['bold'],
                     align={'left': PP_ALIGN.LEFT, 'center': PP_ALIGN.CENTER, 'right': PP_ALIGN.RIGHT}[prim['align']])
