"""How the human likes the screen to look: kept beside the settings, changeable at any time.

These preferences are separate from model, folder and limit settings.
They can be saved while a team is running. The selected workers and their
manners only apply when explicitly included in a new run.
"""
import json
import os
import re
import tempfile
from pathlib import Path

from . import personas

DEFAULT = {'face_style': 'auto', 'face_anime': False}
FACE_STYLES = ('auto', 'flat', 'real', 'anime')


def checked(value) -> dict:
    """The value as it is kept: exactly the known keys, of the known kinds."""
    # pm_face (the character chosen for the coordinator, a short id) may be given; without it, faces are dealt.
    if not isinstance(value, dict) or set(value) - {'pm_face', 'worker_cast'} != set(DEFAULT):
        raise ValueError('preferences: face_style と face_anime が必要です')
    chosen = value.get('pm_face', '')
    if not isinstance(chosen, str) or (chosen and re.fullmatch(r'[a-z]{1,24}', chosen) is None):
        raise ValueError('preferences.pm_face: 顔のキャラクターの ID（英小文字）です')
    if value['face_style'] not in FACE_STYLES:
        raise ValueError('preferences.face_style: auto, flat, real, anime のいずれかです')
    if type(value['face_anime']) is not bool:
        raise ValueError('preferences.face_anime: bool が必要です')
    # The anime pictures are used only where they were ticked: a choice of them without the tick does not stand.
    style = 'auto' if value['face_style'] == 'anime' and not value['face_anime'] else value['face_style']
    cast = personas.checked_cast(value.get('worker_cast', []), chosen)
    return {'face_style': style, 'face_anime': value['face_anime'], **({'pm_face': chosen} if chosen else {}),
            **({'worker_cast': cast} if cast else {})}


class Preferences:
    def __init__(self, directory: Path, *, redact=lambda value: value):
        self._redact = redact
        self.path = Path(directory) / 'ui-preferences.json'
        self.value = dict(DEFAULT)
        try:
            self.value = checked(json.loads(self.path.read_text(encoding='utf-8')))
        except (OSError, ValueError):
            pass  # none saved yet, or not readable as preferences: the defaults (anime not in use)

    def public(self):
        value = dict(self.value)
        if 'worker_cast' in value:
            value['worker_cast'] = personas.visible_cast(value['worker_cast'], self._redact)
        return value

    def save(self, value) -> dict:
        value = checked(value)
        if 'worker_cast' in value:
            value['worker_cast'] = personas.visible_cast(value['worker_cast'], self._redact)
        self._write(value)
        return self.public()

    def scrub(self, redact):
        """Use the caller's mask, including keys about to be registered."""
        rows = self.value.get('worker_cast')
        if rows:
            masked = personas.visible_cast(rows, redact)
            if masked != rows:
                self._write({**self.value, 'worker_cast': masked})

    def _write(self, value):
        handle, name = tempfile.mkstemp(prefix='ui-preferences-', suffix='.tmp', dir=self.path.parent)
        try:
            with os.fdopen(handle, 'w', encoding='utf-8') as stream:
                json.dump(value, stream, ensure_ascii=False)
            os.replace(name, self.path)
        finally:
            Path(name).unlink(missing_ok=True)
        self.value = value


# --- the sizes of the screen's parts ------------------------------------------------------------------------
# Each part of the main screen is fixed (as designed) or free (the human drags its edge); a rail can be put away.
# Kept by the application like the faces, in a file of its own: the page keeps nothing in the browser.
LAYOUT_PARTS = {'left': True, 'right': True, 'team': False, 'feed': False, 'monitor': False}   # part -> can be put away
LAYOUT_DEFAULT = {part: {'free': False, 'size': None, 'collapsed': False} for part in LAYOUT_PARTS}


def checked_layout(value) -> dict:
    """The layout as it is kept: every known part, each with free, size and collapsed of the known kinds."""
    if not isinstance(value, dict) or set(value) != set(LAYOUT_PARTS):
        raise ValueError('layout: left, right, team, feed, monitor が必要です')
    result = {}
    for part, rail in LAYOUT_PARTS.items():
        row = value[part]
        if not isinstance(row, dict) or set(row) != {'free', 'size', 'collapsed'} or type(row['free']) is not bool \
                or type(row['collapsed']) is not bool:
            raise ValueError(f'layout.{part}: free, size, collapsed が必要です')
        size = row['size']
        if size is not None and (type(size) is not int or not 80 <= size <= 4000):
            raise ValueError(f'layout.{part}.size: 80〜4000 の整数、または null です')
        result[part] = {'free': row['free'], 'size': size, 'collapsed': row['collapsed'] and rail}
    return result


class ScreenLayout:
    def __init__(self, directory: Path):
        self.path = Path(directory) / 'ui-layout.json'
        self.value = checked_layout(LAYOUT_DEFAULT)
        try:
            self.value = checked_layout(json.loads(self.path.read_text(encoding='utf-8')))
        except (OSError, ValueError):
            pass  # none saved yet, or not readable as a layout: everything fixed, as designed

    def save(self, value) -> dict:
        value = checked_layout(value)
        temporary = self.path.with_name(self.path.name + '.tmp')
        temporary.write_text(json.dumps(value), encoding='utf-8')
        os.replace(temporary, self.path)
        self.value = value
        return {part: dict(row) for part, row in value.items()}
