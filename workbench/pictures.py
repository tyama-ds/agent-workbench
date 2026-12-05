"""Pictures that go onto a slide.

A picture file is not put into a deck as it is. Only PNG and JPEG are taken, told by their first bytes and not by
their name; the picture is decoded here and written out again, so what reaches the deck is pixels and nothing
else: the camera's notes (place, time, device), comments, colour profiles and anything appended to the file stay
behind. A photo is turned upright as its notes say, and a very large picture is made smaller, since a slide is
not printed at poster size.
"""
from __future__ import annotations

import hashlib
import io

MAX_BYTES = 20_000_000        # of one picture file
MAX_PIXELS = 40_000_000       # width x height of one picture file
LONGEST = 2400                # pixels of the longer side a picture keeps in the deck
MAX_PER_DECK = 40             # different pictures one deck holds
SUFFIXES = ('.png', '.jpg', '.jpeg')
KEPT = 'kept:'                # "kept:<sha1>" names a picture the file already holds
_PNG, _JPEG = b'\x89PNG\r\n\x1a\n', b'\xff\xd8\xff'


class PictureError(ValueError):
    """A picture that cannot be used; the text is for the model."""


def kind(data):
    """'png', 'jpg' or None, from the first bytes."""
    return 'png' if data[:8] == _PNG else 'jpg' if data[:3] == _JPEG else None


def _open(data):
    from PIL import Image
    form = kind(data)
    if form is None:
        raise PictureError('it is not a PNG or JPEG picture (only these two kinds can be put on a slide; convert the picture first)')
    if len(data) > MAX_BYTES:
        raise PictureError(f'the picture file is larger than {MAX_BYTES // 1_000_000} MB')
    try:
        image = Image.open(io.BytesIO(data), formats=('PNG',) if form == 'png' else ('JPEG',))
    except Exception:                                  # whatever the image library says about bytes that are no picture
        raise PictureError('the picture could not be read (the file is damaged or not a picture)') from None
    width, height = image.size
    if width < 1 or height < 1 or width * height > MAX_PIXELS:
        raise PictureError(f'the picture is {width} x {height} pixels, more than the {MAX_PIXELS // 1_000_000} million that can be used; '
                           'make it smaller first')
    return form, image


def prepare(data):
    """The picture of a file as it goes into a deck: {'blob', 'width', 'height', 'sha1'}."""
    from PIL import Image, ImageOps
    form, image = _open(data)
    try:
        image.load()
        image = ImageOps.exif_transpose(image)             # a photo held sideways is stored lying, with a note; turn it upright
        if image.mode in {'I', 'I;16', 'I;16B', 'I;16L', 'F'}:
            image = image.point(lambda value: value * (1 / 256)).convert('L') if image.mode != 'F' else image.convert('L')
        clear = image.mode in {'RGBA', 'LA', 'PA'} or 'transparency' in image.info
        image = image.convert('RGBA' if clear else 'RGB')
        if max(image.size) > LONGEST:
            image.thumbnail((LONGEST, LONGEST), Image.LANCZOS)
        # Only the pixels go on: a picture made from them anew carries none of the notes of the one that was read
        # (a comment, a text entry, a colour profile), which the library would otherwise write out again.
        image = Image.frombytes(image.mode, image.size, image.tobytes())
        output = io.BytesIO()
        if form == 'png':
            image.save(output, 'PNG')
        else:
            image.save(output, 'JPEG', quality=90)
    except PictureError:
        raise
    except Exception:                                  # a truncated file, a decompression bomb, an unknown variant
        raise PictureError('the picture could not be read (the file is damaged or of an unusual kind)') from None
    blob = output.getvalue()
    return {'blob': blob, 'width': image.size[0], 'height': image.size[1], 'sha1': hashlib.sha1(blob).hexdigest()}


def held(blob):
    """A picture a deck already holds, used once more as it is: {'blob', 'width', 'height', 'sha1'}."""
    _, image = _open(blob)
    return {'blob': blob, 'width': image.size[0], 'height': image.size[1], 'sha1': hashlib.sha1(blob).hexdigest()}


def placed(picture, box, fit):
    """Where a picture goes in a box (left, top, width, height) and what is cut off: ((x, y, w, h), (l, t, r, b) as shares)."""
    left, top, width, height = box
    shape, room = picture['width'] / picture['height'], width / height
    if fit == 'cover':
        # The box is filled; what does not fit is cut off evenly on both sides.
        if shape > room:
            cut = (1 - room / shape) / 2
            return box, (cut, 0.0, cut, 0.0)
        cut = (1 - shape / room) / 2
        return box, (0.0, cut, 0.0, cut)
    if shape > room:
        used = width / shape
        return (left, top + (height - used) / 2, width, used), (0.0, 0.0, 0.0, 0.0)
    used = height * shape
    return (left + (width - used) / 2, top, used, height), (0.0, 0.0, 0.0, 0.0)
