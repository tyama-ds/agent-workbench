"""What a presentation's own design gives a slide: the colours of its theme and the look its text inherits.

A slide written into a company template leaves most of its look unsaid: the colour of a title, the size of a
list, the background and the logo come from the layout and the master behind the slide, and those name their
colours through the theme. Both the writer of slides (which needs the template's colours for the shapes it adds)
and the picture of a slide (which has to draw what is inherited) read that here.

Nothing is fetched and nothing outside the file is followed: only parts of the package itself are read.
"""
from __future__ import annotations

import colorsys

DEFAULT = {'dk1': '000000', 'lt1': 'FFFFFF', 'dk2': '1F497D', 'lt2': 'EEECE1', 'accent1': '4F81BD', 'accent2': 'C0504D',
           'accent3': '9BBB59', 'accent4': '8064A2', 'accent5': '4BACC6', 'accent6': 'F79646', 'hlink': '0000FF', 'folHlink': '800080'}
_MAPPED = {'bg1': 'lt1', 'tx1': 'dk1', 'bg2': 'lt2', 'tx2': 'dk2'}
_NAMED = {'black': '000000', 'white': 'FFFFFF', 'red': 'FF0000', 'green': '008000', 'blue': '0000FF', 'yellow': 'FFFF00',
          'gray': '808080', 'grey': '808080'}


def _hex(value):
    value = (value or '').upper()
    return value if len(value) == 6 and all(char in '0123456789ABCDEF' for char in value) else None


def scheme_of(master):
    """The theme's colours under the names shapes use (bg1, tx1, accent1, ...), as this slide master maps them."""
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.oxml import parse_xml
    from pptx.oxml.ns import qn
    colours = dict(DEFAULT)
    try:
        root = parse_xml(master.part.part_related_by(RT.THEME).blob)
        holder = next(root.iter(qn('a:clrScheme')), None)
        for child in (holder if holder is not None else ()):
            name = child.tag.rsplit('}', 1)[-1]
            for value in child:
                found = _hex(value.get('val') if value.tag == qn('a:srgbClr') else value.get('lastClr'))
                if found and name in DEFAULT:
                    colours[name] = found
    except (KeyError, AttributeError, ValueError, TypeError, OSError):
        pass                                # a master without a readable theme is drawn in the usual colours
    result = dict(colours)
    mapping = None
    try:
        mapping = master._element.find(qn('p:clrMap'))
    except AttributeError:
        pass
    for name, usual in _MAPPED.items():
        target = mapping.get(name) if mapping is not None else None
        result[name] = colours.get(target) or colours[usual]
    if mapping is not None:
        for name in ('accent1', 'accent2', 'accent3', 'accent4', 'accent5', 'accent6', 'hlink', 'folHlink'):
            if mapping.get(name) in colours:
                result[name] = colours[mapping.get(name)]
    return result


def scheme_for(slide):
    """The colours for one slide (or layout, or master): those of the master behind it."""
    try:
        layout = getattr(slide, 'slide_layout', None)
        master = getattr(layout, 'slide_master', None) or getattr(slide, 'slide_master', None) or slide
        return scheme_of(master)
    except (AttributeError, KeyError, ValueError):
        return scheme_of(None)


def _share(node):
    try:
        return int(node.get('val')) / 100000
    except (TypeError, ValueError):
        return None


def colour(holder, scheme=None):
    """(RRGGBB, opacity) of the colour element inside ``holder`` (a fill, a line's fill, a gradient stop), or None."""
    from pptx.oxml.ns import qn
    if holder is None:
        return None
    scheme = scheme or scheme_of(None)
    for child in holder:
        tag = child.tag
        if tag == qn('a:srgbClr'):
            value = _hex(child.get('val'))
        elif tag == qn('a:schemeClr'):
            value = scheme.get(child.get('val') or '', '808080')
        elif tag == qn('a:sysClr'):
            value = _hex(child.get('lastClr')) or ('FFFFFF' if child.get('val') == 'window' else '000000')
        elif tag == qn('a:prstClr'):
            value = _NAMED.get(child.get('val') or '', '808080')
        else:
            continue
        value = value or '808080'
        red, green, blue = (int(value[index:index + 2], 16) / 255 for index in (0, 2, 4))
        alpha = 1.0
        for change in child:
            share = _share(change)
            if share is None:
                continue
            kind = change.tag.rsplit('}', 1)[-1]
            if kind == 'alpha':
                alpha = min(1.0, max(0.0, share))
            elif kind in {'lumMod', 'lumOff'}:
                hue, light, saturation = colorsys.rgb_to_hls(red, green, blue)
                light = min(1.0, max(0.0, light * share if kind == 'lumMod' else light + share))
                red, green, blue = colorsys.hls_to_rgb(hue, light, saturation)
            elif kind == 'tint':                           # so much of the colour, the rest white
                red, green, blue = (channel * share + (1 - share) for channel in (red, green, blue))
            elif kind == 'shade':                          # so much of the colour, the rest black
                red, green, blue = (channel * share for channel in (red, green, blue))
        return ''.join(f'{min(255, max(0, round(channel * 255))):02X}' for channel in (red, green, blue)), alpha
    return None


def background(slide):
    """The background element that shows behind a slide: its own, its layout's or its master's (or None)."""
    from pptx.oxml.ns import qn
    layout = getattr(slide, 'slide_layout', None)
    for holder in (slide, layout, getattr(layout, 'slide_master', None) or getattr(slide, 'slide_master', None)):
        try:
            found = holder._element.cSld.find(qn('p:bg')) if holder is not None else None
        except AttributeError:
            found = None
        if found is not None:
            return found, holder
    return None, None


def background_colour(slide, scheme=None):
    """The one colour that stands for a slide's background (a picture or a gradient is taken as its nearest plain colour)."""
    from pptx.oxml.ns import qn
    scheme = scheme or scheme_for(slide)
    found, _ = background(slide)
    if found is not None:
        properties, reference = found.find(qn('p:bgPr')), found.find(qn('p:bgRef'))
        if properties is not None:
            solid, gradient = properties.find(qn('a:solidFill')), properties.find(qn('a:gradFill'))
            value = colour(solid, scheme) if solid is not None else None
            if value is None and gradient is not None:
                stops = [colour(stop, scheme) for stop in gradient.iter(qn('a:gs'))]
                stops = [stop for stop in stops if stop]
                value = stops[len(stops) // 2] if stops else None
            if value:
                return value[0]
        elif reference is not None:
            value = colour(reference, scheme)
            if value:
                return value[0]
    return scheme['bg1']


# --- what a placeholder takes after ---------------------------------------------------------------

_TITLES = {'title', 'ctrTitle'}
# A layout's placeholder takes after the master's placeholder of this kind.
_MASTER_KIND = {'title': 'title', 'ctrTitle': 'title', 'dt': 'dt', 'ftr': 'ftr', 'sldNum': 'sldNum', 'hdr': 'hdr'}


def _mark(element):
    """The placeholder mark of a shape's element (what kind it is, which one), or None."""
    from pptx.oxml.ns import qn
    for holder in ('p:nvSpPr', 'p:nvPicPr', 'p:nvGraphicFramePr'):
        node = element.find(qn(holder))
        if node is not None:
            inner = node.find(qn('p:nvPr'))
            return inner.find(qn('p:ph')) if inner is not None else None
    return None


def base_of(shape):
    """The placeholder this one takes after: the layout's for a slide's, the master's for a layout's (or None).

    A slide's placeholder names the layout's by its number; a file that leaves the numbers out (some programs
    write such files) is matched by kind, as the programs that show it do.
    """
    mark = _mark(shape._element)
    if mark is None:
        return None
    part = shape.part
    kind = mark.get('type') or 'obj'
    try:
        if type(part).__name__ == 'SlidePart':
            candidates = [(item, _mark(item._element)) for item in part.slide_layout.placeholders]
            candidates = [(item, found) for item, found in candidates if found is not None]
            if mark.get('idx') is not None:
                for item, found in candidates:
                    if found.get('idx') == mark.get('idx'):
                        return item
            for item, found in candidates:
                if (found.get('type') or 'obj') == kind:
                    return item
            for item, found in candidates:
                if kind in _TITLES and found.get('type') in _TITLES:
                    return item
            return None
        if type(part).__name__ == 'SlideLayoutPart':
            wanted = _MASTER_KIND.get(kind, 'body')
            for item in part.slide_master.placeholders:
                found = _mark(item._element)
                if found is not None and _MASTER_KIND.get(found.get('type') or 'obj', 'body') == wanted:
                    return item
    except (AttributeError, KeyError, ValueError):
        pass
    return None


def place(shape):
    """(left, top, width, height) in the file's own measure: the shape's own place, or the one it takes after."""
    from pptx.oxml.ns import qn
    seen = 0
    while shape is not None and seen < 4:
        element = shape._element
        properties = element.find(qn('p:spPr'))
        frame = properties.find(qn('a:xfrm')) if properties is not None else element.find(qn('p:xfrm'))
        offset, extent = (frame.find(qn('a:off')), frame.find(qn('a:ext'))) if frame is not None else (None, None)
        if offset is not None and extent is not None:
            try:
                return int(offset.get('x')), int(offset.get('y')), int(extent.get('cx')), int(extent.get('cy'))
            except (TypeError, ValueError):
                return None
        shape, seen = base_of(shape), seen + 1
    return None


# --- the look a text inherits -------------------------------------------------------------------

def _levels(holder, level):
    """The paragraph properties a list style gives for this level (0 to 8), or None."""
    from pptx.oxml.ns import qn
    if holder is None:
        return None
    return holder.find(qn(f'a:lvl{level + 1}pPr'))


def text_chain(shape, presentation=None):
    """The list styles a shape's text takes its look from, nearest first, and the body properties in the same order.

    A placeholder: its own, that of the layout's placeholder, that of the master's, then the master's style for
    titles, for body text or for other text. Any other shape: its own, then the presentation's default.
    """
    from pptx.oxml.ns import qn
    styles, bodies = [], []

    def take(element):
        body = element.find(qn('p:txBody')) if element is not None else None
        if body is not None:
            styles.append(body.find(qn('a:lstStyle')))
            bodies.append(body.find(qn('a:bodyPr')))

    take(shape._element)
    mark, master = _mark(shape._element), None
    if mark is not None:
        seen, base = 0, base_of(shape)
        while base is not None and seen < 3:
            take(base._element)
            seen, base = seen + 1, base_of(base)
        try:
            part = shape.part
            master = part.slide_layout.slide_master if type(part).__name__ == 'SlidePart' else part.slide_master
        except (AttributeError, KeyError, ValueError):
            master = None
    if mark is not None and master is not None:
        try:
            text_styles = master._element.find(qn('p:txStyles'))
            kind = _MASTER_KIND.get(mark.get('type') or 'obj', 'body')
            name = 'p:titleStyle' if kind == 'title' else 'p:bodyStyle' if kind == 'body' else 'p:otherStyle'
            styles.append(text_styles.find(qn(name)) if text_styles is not None else None)
        except AttributeError:
            pass
    elif mark is None and presentation is not None:
        try:
            styles.append(presentation.part._element.find(qn('p:defaultTextStyle')))
        except AttributeError:
            pass
    return [style for style in styles if style is not None], [body for body in bodies if body is not None]


def inherited(styles, level, scheme=None):
    """What the list styles give a paragraph of this level: {'size' (pt), 'bold', 'colour', 'align', 'bullet'}; a key
    is left out when no style says it."""
    from pptx.oxml.ns import qn
    found = {}
    level = min(8, max(0, level))
    for style in styles:
        properties = _levels(style, level)
        if properties is None:
            continue
        if 'align' not in found and properties.get('algn'):
            found['align'] = {'ctr': 'center', 'r': 'right'}.get(properties.get('algn'), 'left')
        if 'bullet' not in found:
            if properties.find(qn('a:buNone')) is not None:
                found['bullet'] = False
            elif properties.find(qn('a:buChar')) is not None or properties.find(qn('a:buAutoNum')) is not None:
                found['bullet'] = True
        run = properties.find(qn('a:defRPr'))
        if run is None:
            continue
        if 'size' not in found and run.get('sz'):
            try:
                found['size'] = int(run.get('sz')) / 100
            except ValueError:
                pass
        if 'bold' not in found and run.get('b') is not None:
            found['bold'] = run.get('b') in {'1', 'true'}
        if 'colour' not in found:
            value = colour(run.find(qn('a:solidFill')), scheme)
            if value:
                found['colour'] = value[0]
    return found
