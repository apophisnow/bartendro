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

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'svg'}
MODES = ('light', 'dark')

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


def save_upload(subdir, key, mode, file_storage, max_edge=None):
    """Save one uploaded picture and return the URL it is served from.

    `subdir` is the folder under static/images -- "drinks" or "ingredients" --
    and `key` the row id, so re-uploading replaces rather than accumulating.
    """
    if mode not in MODES:
        raise BadRequest("mode must be one of: %s" % ", ".join(MODES))
    if file_storage is None or not file_storage.filename:
        raise BadRequest("No file provided")
    if not _allowed(file_storage.filename):
        raise BadRequest("Invalid file type. Allowed: %s"
                         % ", ".join(sorted(ALLOWED_EXTENSIONS)))

    ext = file_storage.filename.rsplit('.', 1)[1].lower()
    return _store(subdir, key, mode, file_storage, ext, max_edge)


def _store(subdir, key, mode, source, ext, max_edge=None):
    """Shrink, name and write one picture. Returns the URL it is served from."""

    directory = os.path.join(STATIC_IMAGE_ROOT, subdir)
    if not os.path.exists(directory):
        os.makedirs(directory)

    if ext == 'svg':
        # Vector: already small, and rasterising it would only lose quality.
        data, ext = source.read(), 'svg'
    else:
        data, ext = _shrink(source, ext, max_edge)

    filename = secure_filename("%d_%s.%s" % (key, mode, ext))

    # Clear any other extension for this same picture first. The name carries
    # the extension, so re-uploading a .jpeg over a .jpg used to leave the
    # original orphaned on disk, referenced by nothing and never cleaned up.
    _remove_other_variants(directory, key, mode, filename)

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
        ext = {'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp',
               'image/svg+xml': 'svg'}.get(content_type)
    if ext is None:
        tail = os.path.splitext(urllib.parse.unquote(parsed.path))[1].lstrip('.').lower()
        ext = tail if tail in ALLOWED_EXTENSIONS else 'jpg'

    if content_type and not content_type.startswith('image/') and ext != 'svg':
        raise BadRequest("That address is a %s, not a picture" % content_type)

    return data, ext


def save_from_url(subdir, key, mode, url):
    """Store a picture fetched from the web, exactly as an upload would be."""

    if mode not in MODES:
        raise BadRequest("mode must be one of: %s" % ", ".join(MODES))
    if not url or not url.strip():
        raise BadRequest("No address provided")

    data, ext = fetch_url(url.strip())
    holder = io.BytesIO(data)
    # _shrink reads .filename when reporting what it could not process.
    holder.filename = "%d_%s.%s" % (key, mode, ext)
    return _store(subdir, key, mode, holder, ext)


def _remove_other_variants(directory, key, mode, keep):
    for path in glob.glob(os.path.join(directory, "%d_%s.*" % (key, mode))):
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
        log.warning("Could not process %s (%s); storing it as uploaded",
                    file_storage.filename, e)
        file_storage.seek(0)
        return file_storage.read(), ext


def _fingerprint(data):
    return hashlib.sha1(data).hexdigest()[:8]


def remove_upload(url):
    """Delete a stored picture. Missing files are not an error."""
    if not url or not url.startswith("/static/images/"):
        return
    # Off the same root the picture was written under, rather than rebuilt from
    # the module's location a second time: two ways of naming one directory is
    # one way too many.
    # Stored addresses carry a ?v= fingerprint; the file on disk does not.
    name = url.split('?', 1)[0][len("/static/images/"):]
    path = os.path.join(STATIC_IMAGE_ROOT, *name.split('/'))
    try:
        os.remove(path)
    except OSError:
        pass
