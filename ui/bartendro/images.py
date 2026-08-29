# -*- coding: utf-8 -*-
"""Saving pictures for drinks and ingredients.

Both are stored the same way and in two variants, because a picture that reads
well on a white card disappears on a black one. The theme the viewer is in
decides which of the two is used; either may be absent, and the other stands in.
"""

import os

from werkzeug.exceptions import BadRequest
from werkzeug.utils import secure_filename

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'svg'}
MODES = ('light', 'dark')

STATIC_IMAGE_ROOT = os.path.join(os.path.dirname(__file__), '..', 'content',
                                 'static', 'images')


def _allowed(filename):
    return ('.' in filename
            and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS)


def save_upload(subdir, key, mode, file_storage):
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
    filename = secure_filename("%d_%s.%s" % (key, mode, ext))

    directory = os.path.join(STATIC_IMAGE_ROOT, subdir)
    if not os.path.exists(directory):
        os.makedirs(directory)
    file_storage.save(os.path.join(directory, filename))

    return "/static/images/%s/%s" % (subdir, filename)


def remove_upload(url):
    """Delete a stored picture. Missing files are not an error."""
    if not url or not url.startswith("/static/images/"):
        return
    path = os.path.join(os.path.dirname(__file__), '..', 'content',
                        url.lstrip('/'))
    try:
        os.remove(path)
    except OSError:
        pass
