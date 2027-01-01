# -*- coding: utf-8 -*-
"""Saving pictures for drinks and ingredients.

Both are stored the same way and in two variants, because a picture that reads
well on a white card disappears on a black one. The theme the viewer is in
decides which of the two is used; either may be absent, and the other stands in.
"""

import glob
import hashlib
import io
import logging
import os
import re
import tempfile
import urllib.error
import urllib.parse
import urllib.request

from werkzeug.exceptions import BadRequest
from werkzeug.utils import secure_filename

try:
    from PIL import Image, ImageOps, UnidentifiedImageError
    have_pil = True
except ImportError:
    have_pil = False

log = logging.getLogger('bartendro')

# Raster only, and deliberately.
#
# SVG was here, stored verbatim because rasterising a vector only loses
# quality. Which is true, and is not the whole of it: an SVG is a document, it
# may contain a <script>, and these are served from the machine's own origin
# next to the session cookie. Drawing one in an <img> is safe, but the file
# also has an address, and anything navigated to at that address runs there.
#
# The path that made it matter is a guest's photo: `ws_me_photo` is reachable
# by anybody who has tapped a glass, which is the lowest standing the machine
# has. A crisp logo is not worth handing that person a script on the bar
# tablet, so the vector goes and everything left is re-encoded on the way in.
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}
MODES = ('light', 'dark')

# The picture as it arrived, kept beside the one that is shown.
#
# Cropping only ever throws pixels away, so a crop saved over the only copy is
# a decision taken once and never revisited: "widen that a little" means
# finding the file again, and for a picture fetched from the web a year ago it
# means finding the web address again. Keeping both costs a second file under
# the same ceiling and makes the crop something that can be changed its mind
# about.
ORIGINAL = '_original'

# The menu draws these at 200px wide. 800 leaves room for a high-density
# screen and for showing one larger later, while turning a 3000px phone photo
# into something the machine can actually serve over its own 802.11g access
# point -- which is the network it uses at a party, and the slowest one it has.
MAX_EDGE = 800
# A background fills the screen rather than a card, so 800 would be visibly
# soft on the tablet. Still bounded, and for the same reason: this is served
# over the machine's own access point.
BACKGROUND_EDGE = 1920
JPEG_QUALITY = 82

# Fetching a picture by URL saves downloading and re-uploading it by hand.
# Read in chunks against a ceiling so a mistyped link to something enormous
# cannot fill the SD card, and give up quickly rather than holding a request
# open while a slow host thinks about it.
MAX_DOWNLOAD_BYTES = 25 * 1024 * 1024
DOWNLOAD_TIMEOUT = 15
# Identify properly. A bare token like "Bartendro" is rejected outright by
# Wikimedia and several image CDNs, which expect the Mozilla compatibility
# prefix and a contact address before they will serve a non-browser client.
DOWNLOAD_USER_AGENT = ("Mozilla/5.0 (compatible; Bartendro/1.0; "
                       "+https://github.com/partyrobotics/bartendro)")

STATIC_IMAGE_ROOT = os.path.join(os.path.dirname(__file__), '..', 'content',
                                 'static', 'images')


def _allowed(filename):
    return ('.' in filename
            and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS)


def save_upload(subdir, key, mode, file_storage, max_edge=None, original=None):
    """Save one uploaded picture and return the URL it is served from.

    `subdir` is the folder under static/images -- "drinks" or "ingredients" --
    and `key` the row id, so re-uploading replaces rather than accumulating.

    `original` is the picture the crop was taken from, when the browser has
    one. Given nothing it leaves whatever original is already there alone,
    which is what lets a crop be taken again from the same picture without the
    second crop eating the thing it was taken from.
    """
    if mode not in MODES:
        raise BadRequest("mode must be one of: %s" % ", ".join(MODES))
    if file_storage is None or not file_storage.filename:
        raise BadRequest("No file provided")

    ext = _extension(file_storage.filename)
    keeping = original if original is not None and original.filename else None
    # Both names are checked before either file is written, so a refusal is a
    # refusal of the whole upload rather than of its second half.
    original_ext = _extension(keeping.filename) if keeping else None

    # The picture first. `_shrink` is where a file that is not a picture is
    # found out, and a refusal there should leave what was already stored
    # exactly as it was rather than beside an original of something else.
    url = _store(subdir, key, mode, file_storage, ext, max_edge)
    if keeping:
        _store(subdir, key, mode, keeping, original_ext, max_edge, original=True)
    return url


def _extension(filename):
    if not _allowed(filename):
        raise BadRequest("Invalid file type. Allowed: %s"
                         % ", ".join(sorted(ALLOWED_EXTENSIONS)))
    return filename.rsplit('.', 1)[1].lower()


CARD_GROUPS = ('drinks', 'ingredients')


def _card_path(group, stem):
    return os.path.join(STATIC_IMAGE_ROOT, 'cards', group, stem + '.webp')


def _write_card(group, stem, data):
    """Publish a complete tablet image atomically. Keep the source for editing."""
    path = _card_path(group, stem)
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    with Image.open(io.BytesIO(data)) as image:
        image.thumbnail((400, 400), Image.LANCZOS)
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as tmp:
            try:
                image.save(tmp, format='WEBP', quality=82)
                tmp.close()
                os.replace(tmp.name, path)
            finally:
                if os.path.exists(tmp.name):
                    os.unlink(tmp.name)


def backfill_cards():
    """Create missing menu copies. Safe to repeat after a restore."""
    count = 0
    for group in CARD_GROUPS:
        for path in sorted(glob.glob(os.path.join(STATIC_IMAGE_ROOT, group, '*'))):
            stem, ext = os.path.splitext(os.path.basename(path))
            if not re.fullmatch(r'[0-9]+_(light|dark)', stem) or ext[1:].lower() not in ALLOWED_EXTENSIONS:
                continue
            target = _card_path(group, stem)
            if os.path.exists(target) and os.path.getmtime(target) >= os.path.getmtime(path):
                continue
            with open(path, 'rb') as source:
                _write_card(group, stem, source.read())
            count += 1
    return count


def _store(subdir, key, mode, source, ext, max_edge=None, original=False):
    """Shrink, name and write one picture. Returns the URL it is served from."""

    directory = os.path.join(STATIC_IMAGE_ROOT, subdir)
    if not os.path.exists(directory):
        os.makedirs(directory)

    data, ext = _shrink(source, ext, max_edge)

    stem = "%d_%s%s" % (key, mode, ORIGINAL if original else "")
    filename = secure_filename("%s.%s" % (stem, ext))

    if not original and subdir in CARD_GROUPS and have_pil:
        _write_card(subdir, stem, data)

    # Clear any other extension for this same picture first. The name carries
    # the extension, so re-uploading a .jpeg over a .jpg used to leave the
    # original orphaned on disk, referenced by nothing and never cleaned up.
    _remove_other_variants(directory, stem, filename)

    with open(os.path.join(directory, filename), 'wb') as fh:
        fh.write(data)

    # A fingerprint of the contents, because replacing a picture writes the
    # same filename and so hands back the same address. An <img> whose src has
    # not changed never asks again, so the old picture stayed on screen while
    # the new one sat on disk. Same bytes, same address -- so re-saving an
    # unchanged picture still costs nothing.
    return "/static/images/%s/%s?v=%s" % (subdir, filename, _fingerprint(data))


def fetch_url(url):
    """Download a picture and return (bytes, extension).

    Only speaks http and https: the handler list otherwise includes file://,
    which would happily read anything on the machine's disk and store it as a
    drink picture.
    """

    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ('http', 'https'):
        raise BadRequest("The address must start with http:// or https://")
    if not parsed.netloc:
        raise BadRequest("That does not look like a web address")

    request = urllib.request.Request(url, headers={'User-Agent': DOWNLOAD_USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT) as response:
            content_type = (response.headers.get('Content-Type') or '').split(';')[0].strip()

            # Read with a ceiling rather than trusting Content-Length, which a
            # server may understate or omit entirely.
            chunks, total = [], 0
            while True:
                chunk = response.read(64 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_DOWNLOAD_BYTES:
                    raise BadRequest("That picture is larger than %d MB"
                                     % (MAX_DOWNLOAD_BYTES // (1024 * 1024)))
                chunks.append(chunk)
    except urllib.error.HTTPError as e:
        raise BadRequest("The server answered %d for that address" % e.code)
    except urllib.error.URLError as e:
        raise BadRequest("Could not reach that address: %s" % e.reason)
    except OSError as e:
        raise BadRequest("Could not download that picture: %s" % e)

    data = b"".join(chunks)
    if not data:
        raise BadRequest("That address returned an empty file")

    # Prefer the declared type, fall back to the path, and let _shrink have the
    # final say -- plenty of image URLs carry no extension at all.
    ext = None
    if content_type.startswith('image/'):
        ext = {'image/jpeg': 'jpg', 'image/png': 'png',
               'image/webp': 'webp'}.get(content_type)
    if ext is None:
        tail = os.path.splitext(urllib.parse.unquote(parsed.path))[1].lstrip('.').lower()
        ext = tail if tail in ALLOWED_EXTENSIONS else 'jpg'

    if content_type and not content_type.startswith('image/'):
        raise BadRequest("That address is a %s, not a picture" % content_type)

    return data, ext


def save_from_url(subdir, key, mode, url, max_edge=None):
    """Store a picture fetched from the web, exactly as an upload would be.

    `max_edge` included for the same reason `save_upload` takes it: a fetched
    background is the same picture as an uploaded one and wants the same size,
    and a default here would quietly store it at card size instead.
    """

    if mode not in MODES:
        raise BadRequest("mode must be one of: %s" % ", ".join(MODES))
    if not url or not url.strip():
        raise BadRequest("No address provided")

    data, ext = fetch_url(url.strip())

    def holding():
        holder = io.BytesIO(data)
        # _shrink reads .filename when reporting what it could not process.
        holder.filename = "%d_%s.%s" % (key, mode, ext)
        return holder

    # Both, and from the same bytes. The browser never sees this picture -- it
    # hands over an address and the machine does the downloading -- so a crop
    # taken later is taken against what was stored, and this is the only copy
    # there will ever be of what arrived.
    _store(subdir, key, mode, holding(), ext, max_edge, original=True)
    return _store(subdir, key, mode, holding(), ext, max_edge)


def _remove_other_variants(directory, stem, keep):
    # The dot is what keeps this off the original beside it: `7_light.*` does
    # not match `7_light_original.png`.
    for path in glob.glob(os.path.join(directory, "%s.*" % stem)):
        if os.path.basename(path) != keep:
            try:
                os.remove(path)
            except OSError:
                pass


def _shrink(file_storage, ext, max_edge=None):
    """Scale a photo down to something sensible and re-encode it.

    Returns (bytes, extension). Falls back to storing the original untouched
    if Pillow is missing or cannot read the file -- a picture that is merely
    larger than ideal is better than an upload that fails.
    """

    if not have_pil:
        log.warning("Pillow is not installed; storing %s at full size",
                    file_storage.filename)
        return file_storage.read(), ext

    try:
        img = Image.open(file_storage)
        # Phone photos carry their rotation in EXIF rather than in the pixels,
        # so without this a portrait shot is stored on its side.
        img = ImageOps.exif_transpose(img)

        transparent = img.mode in ('RGBA', 'LA') or (
            img.mode == 'P' and 'transparency' in img.info)

        # Only ever shrinks, so a small picture is left at its own size.
        edge = max_edge or MAX_EDGE
        img.thumbnail((edge, edge), Image.LANCZOS)

        buf = io.BytesIO()
        if transparent:
            img.convert('RGBA').save(buf, format='PNG', optimize=True)
            out_ext = 'png'
        else:
            img.convert('RGB').save(buf, format='JPEG',
                                    quality=JPEG_QUALITY, optimize=True,
                                    progressive=True)
            out_ext = 'jpg'
        return buf.getvalue(), out_ext

    except (UnidentifiedImageError, OSError, ValueError) as e:
        # Refused rather than stored untouched, which is what this used to do.
        # The fallback above is for a machine missing Pillow -- a deployment
        # shortcoming, where a photo larger than ideal beats an upload that
        # fails. This is the other case: Pillow is here and has looked at the
        # file and says it is not a picture. Writing those bytes anyway would
        # put whatever they are on disk under an image extension, served from
        # the machine's own origin.
        log.warning("Refused %s: %s", file_storage.filename, e)
        raise BadRequest("That file is not a picture the machine can read")


def _fingerprint(data):
    return hashlib.sha1(data).hexdigest()[:8]


def _stored_path(url):
    """Where a stored address lives on disk, or None if it is not one of ours.

    A folder and a filename and nothing else. The addresses this is normally
    given were written by `_store`, but `original_of` is handed one by a
    browser, and `subdir/../../etc/passwd` is a two-component path too.
    """
    if not url or not url.startswith("/static/images/"):
        return None
    # Stored addresses carry a ?v= fingerprint; the file on disk does not.
    name = url.split('?', 1)[0][len("/static/images/"):]
    parts = name.split('/')
    if len(parts) != 2 or not all(parts):
        return None
    if any(part in ('.', '..') or part != secure_filename(part) for part in parts):
        return None
    # Off the same root the picture was written under, rather than rebuilt from
    # the module's location a second time: two ways of naming one directory is
    # one way too many.
    return os.path.join(STATIC_IMAGE_ROOT, *parts)


def original_of(url):
    """The uncropped picture behind a stored one, or '' where there is none.

    Found by name rather than recorded anywhere: the crop and the picture it
    came from differ by one suffix and share a folder, so there is nothing to
    keep in step and nothing to go stale. Pictures stored before this existed
    simply have no original, and answer as much.
    """
    path = _stored_path(url)
    if path is None:
        return ""

    directory, filename = os.path.split(path)
    stem = os.path.splitext(filename)[0]
    for found in sorted(glob.glob(os.path.join(directory, "%s%s.*" % (stem, ORIGINAL)))):
        try:
            with open(found, 'rb') as fh:
                data = fh.read()
        except OSError:
            continue
        subdir = os.path.basename(directory)
        return "/static/images/%s/%s?v=%s" % (subdir, os.path.basename(found),
                                              _fingerprint(data))
    return ""


def remove_upload(url):
    """Delete a stored picture, and the original it was cut from.

    Both, because the original is only of use for cropping this picture again
    and a picture that has been thrown away is not going to be.
    """
    path = _stored_path(url)
    if path is None:
        return

    directory, filename = os.path.split(path)
    stem = os.path.splitext(filename)[0]
    group = os.path.basename(directory)
    cards = [_card_path(group, stem)] if group in CARD_GROUPS else []
    for doomed in [path] + cards + glob.glob(os.path.join(directory, "%s%s.*" % (stem, ORIGINAL))):
        try:
            os.remove(doomed)
        except OSError:
            pass
