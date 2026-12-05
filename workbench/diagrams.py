"""Diagrams laid out from their content alone: a tree, a timeline, a matrix, a cycle, a pyramid, a gantt chart, steps.

A model names what the diagram says (the people of an organisation and who reports to whom, the dates and what
happened, the tasks and their periods); the places are worked out here. Each diagram becomes ordinary canvas
shapes (boxes, texts, lines, connectors), so a human can still move and edit every one of them, and the checks
of the canvas (text that does not fit, shapes outside the slide) apply to them as to any other shape.

``expand`` returns canvas shapes in canvas units; ``drawing`` places them like shapes the model had listed itself.
"""
from __future__ import annotations

import math

from . import drawing
from .drawing import DrawingError, _mix, _number

EXAMPLES = {
    'tree': '{"type": "tree", "nodes": [{"id": "ceo", "text": "CEO"}, {"id": "cto", "text": "CTO", "parent": "ceo"}]}',
    'timeline': '{"type": "timeline", "items": [{"label": "2024", "text": "Start"}, {"label": "2025", "text": "Launch"}]}',
    'matrix': '{"type": "matrix", "x_axis": "Effort", "y_axis": "Effect", "cells": ["Quick wins", "Big bets", "Fill-ins", "Avoid"]}',
    'cycle': '{"type": "cycle", "items": ["Plan", "Do", "Check", "Act"]}',
    'pyramid': '{"type": "pyramid", "items": ["Vision", "Strategy", "Actions"]}',
    'funnel': '{"type": "funnel", "items": ["Visits", "Leads", "Orders"]}',
    'gantt': '{"type": "gantt", "periods": ["Apr", "May", "Jun"], "tasks": [{"text": "Design", "start": 1, "end": 2}]}',
    'steps': '{"type": "steps", "items": ["Find", "Try", "Buy"]}',
}


def _texts(value, label, kind, least, most, name='items'):
    """The items of a diagram: texts, or objects with a text (and a fill of their own)."""
    if not isinstance(value, list) or not least <= len(value) <= most:
        many = f'{least} to {most}' if least != most else str(least)
        raise DrawingError(f'{label}: a {kind} needs {name}, a list of {many} texts, as in {EXAMPLES[kind]}')
    found = []
    for item in value:
        if isinstance(item, dict) and not set(item) - {'text', 'fill'}:
            found.append({'text': '', **item})
        elif isinstance(item, (str, int, float)) and not isinstance(item, bool):
            found.append({'text': item})
        else:
            raise DrawingError(f'{label}: each of the {name} of a {kind} is a text, or an object with text (and fill), as in {EXAMPLES[kind]}')
    return found


def _size(texts, width, most=20, least=12):
    """The largest size at which each of these texts stays on one line of this width (canvas units): one size for all of them."""
    from .slides import _units
    try:
        longest = max((_units(line) for text in texts for line in drawing._lines(text, 'text')), default=0.0)
    except DrawingError:
        return None                                       # said where the shape itself is read
    for size in drawing.SIZES:
        if least <= size <= most and longest * size / 72 * 1.12 <= width * drawing.UNIT - .16:
            return size
    return None


def _sized(shape, size):
    if size:
        shape['size'] = size
    return shape


def expand(kind, item, label, place, canvas, prefix):
    left, top, width, height = (value / drawing.UNIT for value in place)
    return globals()['_' + kind](item, label, (left, top, width, height), canvas, prefix)


# --- tree ---------------------------------------------------------------------------------------

def _tree(item, label, place, canvas, prefix):
    nodes = item.get('nodes')
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= 60 or not all(isinstance(node, dict) for node in nodes):
        raise DrawingError(f'{label}: a tree needs nodes, a list of 1 to 60 objects with id, text and parent (the id of the node above), '
                           f'as in {EXAMPLES["tree"]}')
    direction = drawing._choice(item.get('direction'), f'{label} direction', ('down', 'right'), 'down')
    ids, children = [], {}
    for number, node in enumerate(nodes, 1):
        ident = node.get('id')
        if not isinstance(ident, str) or not ident or ident in ids:
            raise DrawingError(f'{label}: node {number} needs an id of its own')
        unknown = set(node) - {'id', 'text', 'parent', 'fill', 'line', 'color', 'type'}
        if unknown:
            raise DrawingError(f'{label}: node "{ident}" does not take ' + ', '.join(sorted(map(str, unknown))[:8])
                               + '. It takes: id, text, parent, fill, line, color, type')
        if node.get('type', 'round_rect') not in drawing.PRESETS:
            raise DrawingError(f'{label}: node "{ident}" type must be one of ' + ', '.join(drawing.PRESETS))
        ids.append(ident)
    for node in nodes:
        parent = node.get('parent')
        if parent is not None and (parent not in ids or parent == node['id']):
            raise DrawingError(f'{label}: node "{node["id"]}" names the parent "{str(parent)[:40]}", which is not another node of this tree')
        children.setdefault(parent, []).append(node['id'])
    roots = children.get(None, [])
    if not roots:
        raise DrawingError(f'{label}: a tree needs a node without a parent (its top)')
    level, slot, leaves = {}, {}, [0]

    def visit(ident, depth, trail):
        if ident in trail:
            raise DrawingError(f'{label}: the parents of "{ident}" lead back to itself')
        level[ident] = depth
        below = children.get(ident, [])
        if not below:
            slot[ident] = leaves[0]
            leaves[0] += 1
        else:
            for child in below:
                visit(child, depth + 1, trail | {ident})
            slot[ident] = (slot[below[0]] + slot[below[-1]]) / 2

    for root in roots:
        visit(root, 0, frozenset())
    if len(level) != len(ids):
        raise DrawingError(f'{label}: some nodes hang on each other in a circle and reach no top')
    left, top, width, height = place
    levels, across = max(level.values()) + 1, leaves[0]
    along, cross = (height, width) if direction == 'down' else (width, height)
    cell_along, cell_cross = along / levels, cross / across
    if direction == 'down':
        node_w, node_h = min(cell_cross * .86, 340), min(cell_along * .56, 130)
    else:
        node_w, node_h = min(cell_along * .66, 340), min(cell_cross * .72, 120)
    if node_w < 60 or node_h < 30:
        raise DrawingError(f'{label}: the tree does not fit its place ({levels} levels, {across} side by side); give it more room or split it')
    by_id = {node['id']: node for node in nodes}
    shapes, size = [], _size([node.get('text') for node in nodes], node_w * .94)
    for ident in ids:
        node = by_id[ident]
        centre_along, centre_cross = (level[ident] + .5) * cell_along, (slot[ident] + .5) * cell_cross
        cx, cy = (left + centre_cross, top + centre_along) if direction == 'down' else (left + centre_along, top + centre_cross)
        shape = {'type': node.get('type', 'round_rect'), 'id': ident, 'x': cx - node_w / 2, 'y': cy - node_h / 2, 'w': node_w, 'h': node_h,
                 'text': node.get('text', '')}
        if 'fill' not in node and 'line' not in node:
            shape.update({'fill': 'accent'} if node.get('parent') is None else {'line': 'accent', 'line_width': 1.5})
        shape.update({key: node[key] for key in ('fill', 'line', 'color') if key in node})
        shapes.append(_sized(shape, size))
    for node in nodes:
        if node.get('parent') is not None:
            shapes.append({'type': 'connector', 'from': node['parent'], 'to': node['id'], 'kind': 'elbow', 'arrow': 'none', 'direction': direction})
    return shapes


# --- timeline -----------------------------------------------------------------------------------

def _timeline(item, label, place, canvas, prefix):
    items = item.get('items')
    if (not isinstance(items, list) or not 2 <= len(items) <= 12
            or not all(isinstance(entry, dict) and not set(entry) - {'label', 'text', 'fill'} and 'label' in entry for entry in items)):
        raise DrawingError(f'{label}: a timeline needs items, a list of 2 to 12 objects with label (the date) and text, as in {EXAMPLES["timeline"]}')
    left, top, width, height = place
    count = len(items)
    cell = width / count
    both = count > 3                                    # cards above and below in turn, so each may be wider
    axis = top + height / 2 if both else top + min(height * .28, 110)
    card_w = min(cell * (1.8 if both else .92), 440)
    room = min((height / 2 if both else top + height - axis) - 100, 240)
    if cell < 90 or room < 50:
        raise DrawingError(f'{label}: the timeline does not fit its place; give it more room or fewer items')
    shapes = [{'type': 'line', 'x1': left, 'y1': axis, 'x2': left + width, 'y2': axis, 'line': 'accent', 'line_width': 3, 'arrow': 'end'}]
    for number, entry in enumerate(items):
        x = left + (number + .5) * cell
        above = both and number % 2 == 1
        card_x = min(max(x - card_w / 2, left), left + width - card_w)
        card_y = axis - 100 - room if above else axis + 100
        stem = (axis - 100, axis - 14) if above else (axis + 14, axis + 100)
        shapes.append({'type': 'line', 'x1': x, 'y1': stem[0], 'x2': x, 'y2': stem[1], 'line': 'muted', 'line_width': 1})
        shapes.append({'type': 'ellipse', 'x': x - 14, 'y': axis - 14, 'w': 28, 'h': 28, 'fill': entry.get('fill', 'accent'), 'line': 'background', 'line_width': 2})
        date_y = axis + 22 if above else axis - 66
        shapes.append({'type': 'text', 'x': x - cell / 2 + 4, 'y': date_y, 'w': cell - 8, 'h': 44, 'text': entry['label'], 'bold': True,
                       'align': 'center', 'valign': 'middle', 'size': 18})
        if str(entry.get('text', '')).strip():
            shapes.append({'type': 'round_rect', 'x': card_x, 'y': card_y, 'w': card_w, 'h': room, 'text': entry['text'], 'fill': 'panel', 'line': 'none'})
    return shapes


# --- matrix -------------------------------------------------------------------------------------

def _axis(value, label):
    if value is None:
        return None, None, None
    if isinstance(value, str):
        return value, None, None
    if isinstance(value, list) and len(value) == 2 and all(isinstance(end, str) for end in value):
        return None, value[0], value[1]
    raise DrawingError(f'{label} must be a text, or [low, high] for the two ends of the axis')


def _matrix(item, label, place, canvas, prefix):
    if not isinstance(item.get('cells'), list) or len(item['cells']) != 4:
        raise DrawingError(f'{label}: a matrix needs cells, the four texts of its fields: top left, top right, bottom left, bottom right, '
                           f'as in {EXAMPLES["matrix"]}')
    cells = _texts(item['cells'], label, 'matrix', 4, 4, 'cells')
    left, top, width, height = place
    gutter, gap = 64, 14
    x0, y1 = left + gutter, top + height - gutter              # the origin of the two axes
    field_w, field_h = (width - gutter - gap) / 2, (height - gutter - gap) / 2
    if field_w < 120 or field_h < 80:
        raise DrawingError(f'{label}: the matrix does not fit its place; give it more room')
    shapes = []
    for number, cell in enumerate(cells):
        column, row = number % 2, number // 2
        shapes.append({'type': 'rect', 'x': x0 + column * (field_w + gap), 'y': top + row * (field_h + gap), 'w': field_w, 'h': field_h,
                       'text': cell['text'], 'bold': True, 'align': 'left', 'valign': 'top', 'fill': cell.get('fill', 'panel'), 'line': 'none'})
    shapes.append({'type': 'line', 'x1': x0 - 12, 'y1': y1, 'x2': left + width, 'y2': y1, 'line': 'text', 'line_width': 1.5, 'arrow': 'end'})
    shapes.append({'type': 'line', 'x1': x0 - 12, 'y1': y1, 'x2': x0 - 12, 'y2': top, 'line': 'text', 'line_width': 1.5, 'arrow': 'end'})
    across, low, high = _axis(item.get('x_axis'), f'{label} x_axis')
    span = width - gutter
    for text, x, w, align in ((across, x0, span, 'center'), (low, x0, span / 2, 'left'), (high, x0 + span / 2, span / 2 - 20, 'right')):
        if text:
            shapes.append({'type': 'text', 'x': x, 'y': y1 + 10, 'w': w, 'h': 44, 'text': text, 'align': align, 'valign': 'middle', 'size': 16, 'color': 'muted'})
    upward, low, high = _axis(item.get('y_axis'), f'{label} y_axis')
    rise = height - gutter
    # A text turned a quarter: its box is as long as the axis, and its middle stands beside the axis.
    for text, middle, length, align in ((upward, top + rise / 2, rise, 'center'), (low, top + rise * .75, rise / 2, 'left'),
                                        (high, top + rise * .25 + 10, rise / 2 - 20, 'right')):
        if text:
            shapes.append({'type': 'text', 'x': left + 22 - length / 2, 'y': middle - 22, 'w': length, 'h': 44, 'text': text, 'rotation': 270,
                           'align': align, 'valign': 'middle', 'size': 16, 'color': 'muted'})
    points = item.get('items', [])
    if not isinstance(points, list) or len(points) > 30 or not all(isinstance(point, dict) and not set(point) - {'text', 'x', 'y', 'fill'} for point in points):
        raise DrawingError(f'{label}: items must be a list of at most 30 objects with text, x and y (each 0 to 100: where it stands in the matrix)')
    for point in points:
        px = x0 + _number(point.get('x'), f'{label} item x', 0, 100) / 100 * (width - gutter)
        py = y1 - _number(point.get('y'), f'{label} item y', 0, 100) / 100 * (height - gutter)
        shapes.append({'type': 'ellipse', 'x': px - 11, 'y': py - 11, 'w': 22, 'h': 22, 'fill': point.get('fill', 'accent2'), 'line': 'background', 'line_width': 1.5})
        if str(point.get('text', '')).strip():
            # The name stands to the right of its point, or to the left of it near the right edge.
            beside = px + 18 + 240 <= left + width
            shapes.append({'type': 'text', 'x': px + 18 if beside else px - 18 - 240, 'y': py - 20, 'w': 240, 'h': 40, 'text': point['text'],
                           'size': 14, 'align': 'left' if beside else 'right', 'valign': 'middle'})
    return shapes


# --- cycle --------------------------------------------------------------------------------------

def _cycle(item, label, place, canvas, prefix):
    items = _texts(item.get('items'), label, 'cycle', 2, 8)
    left, top, width, height = place
    count = len(items)
    node_w, node_h = min(width * (.3 if count <= 4 else .24), 330), min(height * (.24 if count <= 4 else .19), 130)
    radius_x, radius_y = (width - node_w) / 2, (height - node_h) / 2
    if node_w < 70 or node_h < 36 or radius_x < 40 or radius_y < 40:
        raise DrawingError(f'{label}: the cycle does not fit its place; give it more room or fewer items')
    middle_x, middle_y = left + width / 2, top + height / 2

    def at(angle):
        return middle_x + radius_x * math.cos(angle), middle_y + radius_y * math.sin(angle)

    def clear(point, centre):                             # outside a box, with a little air
        return abs(point[0] - centre[0]) > node_w / 2 + 12 or abs(point[1] - centre[1]) > node_h / 2 + 12

    angles = [-math.pi / 2 + 2 * math.pi * number / count for number in range(count)]      # the first at the top, then clockwise
    shapes, boxes, size = [], [], _size([entry['text'] for entry in items], node_w * .94)
    for number in range(count):
        # The arrow to the next item runs along the ring, from where it leaves this box to where it meets the next.
        first, second = angles[number], angles[number] + 2 * math.pi / count
        steps = [first + (second - first) * step / 240 for step in range(241)]
        free = [angle for angle in steps if clear(at(angle), at(first)) and clear(at(angle), at(second))]
        if len(free) >= 2 and free[-1] - free[0] > .02:
            (x1, y1), (x2, y2) = at(free[0]), at(free[-1])
            shapes.append({'type': 'path', 'd': f'M {x1:.2f} {y1:.2f} A {radius_x:.2f} {radius_y:.2f} 0 0 1 {x2:.2f} {y2:.2f}',
                           'fill': 'none', 'line': 'accent', 'line_width': 2.25, 'arrow': 'end'})
    for entry, angle in zip(items, angles):
        cx, cy = at(angle)
        shape = {'type': 'round_rect', 'x': cx - node_w / 2, 'y': cy - node_h / 2, 'w': node_w, 'h': node_h, 'text': entry['text'],
                 'line': 'accent', 'line_width': 1.5}
        if 'fill' in entry:
            shape['fill'] = entry['fill']
        boxes.append(_sized(shape, size))
    centre = item.get('center')
    if centre is not None and str(centre).strip():
        boxes.append({'type': 'text', 'x': middle_x - radius_x * .5, 'y': middle_y - 40, 'w': radius_x, 'h': 80, 'text': centre,
                      'bold': True, 'align': 'center', 'valign': 'middle'})
    return shapes + boxes


# --- pyramid and funnel -------------------------------------------------------------------------

def _pyramid(item, label, place, canvas, prefix, *, inverted=False):
    kind = 'funnel' if inverted else 'pyramid'
    items = _texts(item.get('items'), label, kind, 2, 7)
    left, top, width, height = place
    count, gap = len(items), 8
    step = (height - gap * (count - 1)) / count
    if step < 44 or width < 240:
        raise DrawingError(f'{label}: the {kind} does not fit its place; give it more room or fewer levels')
    narrow = .2                                           # the share of the width at the narrow end, so its text has room

    def half(y):                                          # half the width at this height
        share = (y - top) / height
        share = 1 - share if inverted else share
        return width / 2 * (narrow + (1 - narrow) * share)

    middle, shapes = left + width / 2, []
    for number, entry in enumerate(items):
        y0 = top + number * (step + gap)
        y1 = y0 + step
        tint = number / max(1, count - 1) * .62
        tint = .62 - tint if inverted else tint
        shapes.append({'type': 'polygon', 'points': [[middle - half(y0), y0], [middle + half(y0), y0], [middle + half(y1), y1], [middle - half(y1), y1]],
                       'text': entry['text'], 'fill': entry.get('fill', _mix(canvas.colors['accent'], canvas.colors['background'], tint)), 'line': 'none'})
    return shapes


def _funnel(item, label, place, canvas, prefix):
    return _pyramid(item, label, place, canvas, prefix, inverted=True)


# --- gantt --------------------------------------------------------------------------------------

def _gantt(item, label, place, canvas, prefix):
    periods, tasks = item.get('periods'), item.get('tasks')
    if not isinstance(periods, list) or not 1 <= len(periods) <= 24 or not all(isinstance(period, (str, int, float)) for period in periods):
        raise DrawingError(f'{label}: a gantt needs periods, a list of 1 to 24 texts (months, weeks, quarters), as in {EXAMPLES["gantt"]}')
    if (not isinstance(tasks, list) or not 1 <= len(tasks) <= 15
            or not all(isinstance(task, dict) and not set(task) - {'text', 'start', 'end', 'fill'} for task in tasks)):
        raise DrawingError(f'{label}: a gantt needs tasks, a list of 1 to 15 objects with text, start and end '
                           f'(numbers of periods, from 1; a task from 2 to 3 fills the second and the third), as in {EXAMPLES["gantt"]}')
    left, top, width, height = place
    names = min(width * .26, 360)
    header = 52
    period_w, row = (width - names) / len(periods), min((height - header) / len(tasks), 76)
    if period_w < 30 or row < 30:
        raise DrawingError(f'{label}: the gantt does not fit its place; give it more room, fewer periods or fewer tasks')
    x0, bottom = left + names, top + header + row * len(tasks)
    shapes = [{'type': 'rect', 'x': x0, 'y': top, 'w': width - names, 'h': header, 'fill': 'panel', 'line': 'none'}]
    for number, period in enumerate(periods):
        shapes.append({'type': 'text', 'x': x0 + number * period_w, 'y': top + 6, 'w': period_w, 'h': header - 12, 'text': period,
                       'align': 'center', 'valign': 'middle', 'size': 14, 'bold': True})
    for number in range(len(periods) + 1):
        shapes.append({'type': 'line', 'x1': x0 + number * period_w, 'y1': top + header, 'x2': x0 + number * period_w, 'y2': bottom,
                       'line': 'muted', 'line_width': .5, 'dash': 'dot'})
    for number, task in enumerate(tasks):
        y = top + header + number * row
        start = _number(task.get('start'), f'{label} task {number + 1} start', 1, len(periods) + 1)
        end = _number(task.get('end'), f'{label} task {number + 1} end', 0, len(periods))
        if end <= start - 1:
            raise DrawingError(f'{label}: task {number + 1} ends before it starts (start {start:g}, end {end:g}); a task in one period has the same start and end')
        shapes.append({'type': 'text', 'x': left, 'y': y + 4, 'w': names - 16, 'h': row - 8, 'text': task.get('text', ''), 'align': 'left',
                       'valign': 'middle', 'size': 16})
        shapes.append({'type': 'round_rect', 'x': x0 + (start - 1) * period_w + 3, 'y': y + row * .22, 'w': max(8, (end - start + 1) * period_w - 6),
                       'h': row * .56, 'radius': 8, 'fill': task.get('fill', 'accent' if number % 2 == 0 else 'accent2'), 'line': 'none'})
    shapes.append({'type': 'line', 'x1': left, 'y1': top + header, 'x2': left + width, 'y2': top + header, 'line': 'muted', 'line_width': 1})
    return shapes


# --- steps --------------------------------------------------------------------------------------

def _steps(item, label, place, canvas, prefix):
    items = _texts(item.get('items'), label, 'steps', 2, 7)
    left, top, width, height = place
    count = len(items)
    # The point of an arrow is half as deep as the arrow is tall, so a step is kept clearly wider than tall.
    tall = min(height, 220, (width - 12 * (count - 1)) / (1.2 * count + .5))
    lap = tall / 2 - 12                                   # each arrow reaches into the notch of the next
    cell = (width + lap * (count - 1)) / count
    if tall < 60:
        raise DrawingError(f'{label}: the steps do not fit their place; give them more room or fewer steps')
    y = top + (height - tall) / 2
    shapes, size = [], _size([entry['text'] for entry in items], cell * .5, most=24)
    for number, entry in enumerate(items):
        tint = number / max(1, count - 1) * .5
        shapes.append({'type': 'chevron', **({'size': size} if size else {}), 'x': left + number * (cell - lap), 'y': y, 'w': cell, 'h': tall, 'text': entry['text'],
                       'fill': entry.get('fill', _mix(canvas.colors['accent'], canvas.colors['background'], .5 - tint)), 'line': 'none'})
    return shapes
