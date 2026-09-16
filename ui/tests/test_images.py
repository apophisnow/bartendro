# -*- coding: utf-8 -*-
"""Storing a picture, and replacing one."""
import io
import os

import pytest

from bartendro import images


def png(colour):
    from PIL import Image
    buf = io.BytesIO()
    Image.new('RGB', (40, 40), colour).save(buf, format='PNG')
    buf.seek(0)
    buf.filename = 'x.png'
    return buf


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(images, 'STATIC_IMAGE_ROOT', str(tmp_path))
    return tmp_path


def files(store, subdir='drinks'):
    directory = os.path.join(str(store), subdir)
    return sorted(os.listdir(directory)) if os.path.isdir(directory) else []


def test_a_replacement_gets_a_new_address(store):
    """Or the screen goes on showing the old picture.

    The filename cannot change -- it is built from the row id -- so without a
    fingerprint the address is identical and the browser never asks again.
    """
    first = images._store('drinks', 7, 'light', png('red'), 'png')
    second = images._store('drinks', 7, 'light', png('blue'), 'png')

    assert first.split('?')[0] == second.split('?')[0], "same file on disk"
    assert first != second, "but a different address"


def test_the_same_picture_keeps_its_address(store):
    """Re-saving something unchanged should not make every cache fetch it."""
    once = images._store('drinks', 7, 'light', png('red'), 'png')
    again = images._store('drinks', 7, 'light', png('red'), 'png')
    assert once == again


def test_only_one_file_is_left_behind(store):
    images._store('drinks', 7, 'light', png('red'), 'png')
    images._store('drinks', 7, 'light', png('blue'), 'png')
    assert len(files(store)) == 1


def test_the_two_themes_are_kept_apart(store):
    images._store('drinks', 7, 'light', png('red'), 'png')
    images._store('drinks', 7, 'dark', png('blue'), 'png')
    assert len(files(store)) == 2


def test_removing_looks_past_the_fingerprint(store):
    """The address carries it; the file on disk does not."""
    url = images._store('drinks', 7, 'light', png('red'), 'png')
    assert '?v=' in url
    assert '?' not in files(store)[0]

    images.remove_upload(url)
    assert files(store) == []


def test_removing_something_already_gone_is_not_an_error(store):
    images.remove_upload('/static/images/drinks/999_light.png?v=deadbeef')


def test_removing_ignores_an_address_from_somewhere_else(store):
    images._store('drinks', 7, 'light', png('red'), 'png')
    images.remove_upload('/etc/passwd')
    images.remove_upload('')
    assert len(files(store)) == 1


# --- what may be stored, and what may not --------------------------------------
#
# An uploaded file ends up served from the machine's own origin, next to the
# session cookie. Drawing one in an <img> is safe whatever it contains, but the
# file also has an address, and anything navigated to at that address runs
# there. So the question is not "does this look like a picture" but "is this a
# picture the machine has re-encoded itself".

def not_a_picture(name='x.png', body=b'<svg xmlns="http://www.w3.org/2000/svg">'
                                      b'<script>alert(1)</script></svg>'):
    holder = io.BytesIO(body)
    holder.filename = name
    return holder


def test_a_vector_is_not_an_allowed_upload(store):
    """It is a document that may contain a script, not a picture."""
    assert 'svg' not in images.ALLOWED_EXTENSIONS


def test_a_guest_cannot_upload_one(store):
    from werkzeug.exceptions import BadRequest

    with pytest.raises(BadRequest):
        images.save_upload('guests', 1, 'light', not_a_picture('me.svg'))


def test_a_file_pillow_cannot_read_is_refused(store):
    """The extension is a claim, not a fact. This is the fact.

    It used to be stored untouched, so naming a script .png put it on disk at
    an address of the machine's own.
    """
    from werkzeug.exceptions import BadRequest

    with pytest.raises(BadRequest):
        images._store('guests', 1, 'light', not_a_picture(), 'png')
    assert files(store, 'guests') == []


def test_a_real_picture_still_goes_through(store):
    """The refusal has to be about the file and not about being cautious."""
    assert images._store('guests', 1, 'light', png('red'), 'png')
    assert files(store, 'guests') == ['1_light.jpg']


def test_nothing_is_ever_served_for_a_browser_to_guess_at(client):
    """The other half: a type nobody is allowed to second-guess."""
    res = client.get('/ws/status')
    assert res.headers.get('X-Content-Type-Options') == 'nosniff'
