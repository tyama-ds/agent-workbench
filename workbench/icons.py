"""A small set of line icons for slides.

Each icon is drawn here, as a few lines and curves on a 24 x 24 grid; none is taken from an icon library and
nothing is fetched. On a slide an icon becomes ordinary shapes (through the SVG reader of ``drawing``), in the
colour asked for, so it stays editable in PowerPoint and needs no picture file.
"""
from __future__ import annotations

# name -> what is drawn inside <svg viewBox="0 0 24 24">, with the stroke of the icon's colour. "{c}" fills a part.
ICONS = {
    # people and places
    'user': '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7"/>',
    'users': '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6"/><circle cx="17.2" cy="9" r="2.8"/>'
             '<path d="M17.2 14c2.7 0 4.6 1.9 4.6 4.8"/>',
    'building': '<rect x="5" y="3" width="14" height="18"/><path d="M9 7h2M13 7h2M9 11h2M13 11h2M9 15h2M13 15h2M10.5 21v-3h3v3"/>',
    'factory': '<path d="M3 21V10l6 4v-4l6 4V5h4v16z"/><path d="M7 17.5h2M12 17.5h2"/>',
    'home': '<path d="M3 11.5 12 3.5l9 8"/><path d="M5.5 10v10.5h13V10M10 20.5v-6h4v6"/>',
    'globe': '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><ellipse cx="12" cy="12" rx="4" ry="9"/>',
    'pin': '<path d="M12 21.5c-4-5-6.5-8-6.5-11.5a6.500 6.500 0 0 1 13 0c0 3.500-2.500 6.500-6.500 11.500z"/><circle cx="12" cy="10" r="2.300"/>',
    # business
    'truck': '<rect x="2" y="7" width="11" height="9"/><path d="M13 10h4l4 3.500V16h-8z"/><circle cx="6.500" cy="17.500" r="2"/>'
             '<circle cx="17" cy="17.500" r="2"/>',
    'cart': '<path d="M2.500 4h3l2.400 10.500h10.200L20.500 7H6.200"/><circle cx="9" cy="18.500" r="1.600"/><circle cx="17" cy="18.500" r="1.600"/>',
    'box': '<path d="M3.500 7.500 12 3l8.500 4.500v9L12 21l-8.500-4.500z"/><path d="M3.500 7.500 12 12l8.500-4.500M12 12v9"/>',
    'money': '<circle cx="12" cy="12" r="9"/><path d="M8.500 7.500 12 12l3.500-4.500M12 12v5.500M8.800 12.500h6.400M8.800 15h6.400"/>',
    'tag': '<path d="M3 3h8l10 10-8 8L3 11z"/><circle cx="7.500" cy="7.500" r="1.300"/>',
    'trophy': '<path d="M7.500 3.500h9V10a4.500 4.500 0 0 1-9 0z"/><path d="M7.500 5.500H4V7a3.500 3.500 0 0 0 3.500 3.500M16.500 5.500H20V7a3.500 3.500 0 0 1-3.500 3.500'
              'M12 14.500v3.500M8 20.500h8M9.500 18h5"/>',
    'target': '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.200" fill="{c}"/>',
    'flag': '<path d="M5 22V3"/><path d="M5 4h13l-3 4.500 3 4.500H5"/>',
    'rocket': '<path d="M12 2.500c3.500 2.500 5 6 5 9.500v4H7v-4c0-3.500 1.500-7 5-9.500z"/><circle cx="12" cy="10" r="1.800"/>'
              '<path d="M7 13l-3 3.500V19h3M17 13l3 3.500V19h-3M10 19.500v2M14 19.500v2"/>',
    # numbers
    'chart_bar': '<path d="M3 21h18"/><rect x="5" y="12" width="3.500" height="9"/><rect x="10.300" y="7" width="3.500" height="14"/>'
                 '<rect x="15.600" y="3.500" width="3.500" height="17.500"/>',
    'chart_line': '<path d="M3 3v18h18"/><path d="M6.500 15.500l4-4.500 3.500 3 5.500-7"/>',
    'pie': '<circle cx="12" cy="12" r="9"/><path d="M12 3v9l7.200 5.400"/>',
    'arrow_up': '<path d="M12 20.500V4M5.500 10.500 12 4l6.500 6.500"/>',
    'arrow_down': '<path d="M12 3.500V20M5.500 13.500 12 20l6.500-6.500"/>',
    'arrow_right': '<path d="M3.500 12H20M13.500 5.500 20 12l-6.500 6.500"/>',
    'arrow_left': '<path d="M20.500 12H4M10.500 5.500 4 12l6.500 6.500"/>',
    'plus': '<path d="M12 4.500v15M4.500 12h15"/>',
    'minus': '<path d="M4.500 12h15"/>',
    # signs
    'check': '<circle cx="12" cy="12" r="9"/><path d="M7.500 12.500l3 3 6-7"/>',
    'cross': '<circle cx="12" cy="12" r="9"/><path d="M8.500 8.500l7 7M15.500 8.500l-7 7"/>',
    'warning': '<path d="M12 3 22 20.500H2z"/><path d="M12 9.500v5.500M12 17.500v.5"/>',
    'info': '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.300v.5"/>',
    'question': '<circle cx="12" cy="12" r="9"/><path d="M9.200 9.500a2.800 2.800 0 1 1 4.200 2.400c-.9.600-1.400 1.100-1.400 2.300M12 17.100v.5"/>',
    'idea': '<path d="M8.500 15.500a6 6 0 1 1 7 0V18h-7z"/><path d="M9.500 21h5"/>',
    'star': '<path d="M12 2.800l2.800 5.900 6.400.8-4.700 4.400 1.200 6.300L12 17.100l-5.700 3.100 1.200-6.300L2.800 9.500l6.400-.8z"/>',
    'heart': '<path d="M12 20.500C6 16 3 12.800 3 9a4.500 4.500 0 0 1 9-1.500A4.500 4.500 0 0 1 21 9c0 3.800-3 7-9 11.500z"/>',
    'bolt': '<path d="M13.500 2.500 5 13.500h6L10 21.500l8.500-11.500h-6z"/>',
    'leaf': '<path d="M4.500 19.500C4.500 10 10 4.500 20 4.500c0 10-5.500 15-15.500 15z"/><path d="M4.500 19.500 14 10"/>',
    'bell': '<path d="M6 16.500V11a6 6 0 0 1 12 0v5.500l1.500 2h-15z"/><path d="M10 21h4"/>',
    'medical': '<path d="M9 3.500h6V9h5.500v6H15v5.500H9V15H3.500V9H9z"/>',
    # time and talk
    'clock': '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.500 2.500"/>',
    'calendar': '<rect x="3.500" y="5" width="17" height="16"/><path d="M3.500 10h17M8 3v4M16 3v4"/>',
    'hourglass': '<path d="M6 3h12M6 21h12M7 3c0 5 5 5.500 5 9s-5 4-5 9M17 3c0 5-5 5.500-5 9s5 4 5 9"/>',
    'mail': '<rect x="3" y="5.500" width="18" height="13"/><path d="M3 6.500l9 7 9-7"/>',
    'chat': '<path d="M3.500 4.500h17v12h-9l-4.500 4v-4h-3.500z"/>',
    'phone': '<rect x="7" y="2.500" width="10" height="19" rx="1.500"/><path d="M11 18.300h2"/>',
    # tools and data
    'gear': '<circle cx="12" cy="12" r="3.200"/><circle cx="12" cy="12" r="7"/>'
            '<path d="M12 2.500V5M12 19v2.500M2.500 12H5M19 12h2.500M5.300 5.300l1.800 1.800M16.900 16.900l1.800 1.800M5.300 18.700l1.800-1.800M16.900 7.100l1.800-1.800"/>',
    'search': '<circle cx="10.500" cy="10.500" r="6.500"/><path d="M15.300 15.300 21 21"/>',
    'lock': '<rect x="5" y="10.500" width="14" height="10.500"/><path d="M8 10.500V7.500a4 4 0 0 1 8 0v3"/>',
    'key': '<circle cx="7.500" cy="12" r="4"/><path d="M11.500 12h10M17.500 12v3.500M20.500 12v2.500"/>',
    'shield': '<path d="M12 2.500 20 5.500V11c0 5-3.200 8.500-8 10.500-4.800-2-8-5.500-8-10.500V5.500z"/><path d="M8.500 11.800l2.500 2.500 4.500-5"/>',
    'eye': '<path d="M2 12c2.500-4.500 6-6.500 10-6.500s7.500 2 10 6.500c-2.500 4.500-6 6.500-10 6.500S4.500 16.500 2 12z"/><circle cx="12" cy="12" r="3"/>',
    'cloud': '<path d="M7 19a4.500 4.500 0 0 1-.6-8.960 6 6 0 0 1 11.600 1.160A4 4 0 0 1 17.500 19z"/>',
    'database': '<ellipse cx="12" cy="5.500" rx="7.500" ry="3"/><path d="M4.500 5.500v13c0 1.660 3.360 3 7.500 3s7.500-1.340 7.500-3v-13'
                'M4.500 12c0 1.660 3.360 3 7.500 3s7.500-1.340 7.500-3"/>',
    'server': '<rect x="3.500" y="3.500" width="17" height="7"/><rect x="3.500" y="13.500" width="17" height="7"/><path d="M7 7h.5M7 17h.5M11 7h6M11 17h6"/>',
    'laptop': '<rect x="4.500" y="4.500" width="15" height="11"/><path d="M2 19.500h20"/>',
    'document': '<path d="M6 2.500h8.500L19 7v14.500H6z"/><path d="M14 2.500v5h5M9 12h7M9 15.500h7"/>',
    'folder': '<path d="M3 5.500h6.500l2 2.500H21v11.500H3z"/>',
    'book': '<path d="M4 4.500h6a2 2 0 0 1 2 2V20a2 2 0 0 0-2-1.500H4z"/><path d="M20 4.500h-6a2 2 0 0 0-2 2V20a2 2 0 0 1 2-1.500h6z"/>',
    'camera': '<path d="M3 7.500h4l1.500-2.500h7L17 7.500h4v12H3z"/><circle cx="12" cy="13" r="3.500"/>',
    'link': '<path d="M10 14a4 4 0 0 0 5.660 0l3.500-3.500a4 4 0 0 0-5.660-5.660L12 6.340"/>'
            '<path d="M14 10a4 4 0 0 0-5.660 0l-3.500 3.500a4 4 0 0 0 5.660 5.660L12 17.660"/>',
    'refresh': '<path d="M20 12a8 8 0 1 1-2.340-5.660"/><path d="M20.500 3.500v5h-5"/>',
    'download': '<path d="M12 3.500V15M6.500 10 12 15.500 17.500 10M4 20.500h16"/>',
    'upload': '<path d="M12 16V4.500M6.500 10 12 4.500 17.500 10M4 20.500h16"/>',
}
NAMES = tuple(ICONS)


def svg(name, colour, weight=1.8):
    """The SVG text of an icon in a colour (six hex digits), with lines of the weight given (in the icon's 24 units)."""
    return (f'<svg viewBox="0 0 24 24"><g fill="none" stroke="#{colour}" stroke-width="{weight:g}">'
            + ICONS[name].replace('{c}', '#' + colour) + '</g></svg>')
