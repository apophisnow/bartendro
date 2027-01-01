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


# --- the picture as it arrived -------------------------------------------------
#
# A crop only ever throws pixels away, so the crop and the picture it came from
# are both kept. Widening a crop later means going back to the original, which
# is a thing nobody can do if the only copy is the narrow one.

def upload(name='x.png', colour='red'):
    holder = png(colour)
    holder.filename = name
    return holder


def test_the_picture_it_was_cut_from_is_kept(store):
    images.save_upload('drinks', 7, 'light', upload(), original=upload(colour='blue'))

    assert files(store) == ['7_light.jpg', '7_light_original.jpg']


def test_the_original_is_found_from_the_picture(store):
    url = images.save_upload('drinks', 7, 'light', upload(), original=upload(colour='blue'))

    found = images.original_of(url)
    assert found.split('?')[0] == '/static/images/drinks/7_light_original.jpg'
    assert '?v=' in found, "or a replacement is never fetched again"


def test_cropping_again_does_not_eat_the_original(store):
    """The whole point of keeping it.

    The second crop is taken *from* the original, so the browser sends only the
    crop. Storing that as the original as well would leave the next adjustment
    working from the last one, and the picture would close in a little further
    every time somebody opened it.
    """
    first = images.save_upload('drinks', 7, 'light', upload(), original=upload(colour='blue'))
    was = images.original_of(first)

    images.save_upload('drinks', 7, 'light', upload(colour='green'))

    assert images.original_of(first) == was


def test_a_picture_stored_before_any_of_this_has_no_original(store):
    url = images._store('drinks', 7, 'light', png('red'), 'png')
    assert images.original_of(url) == ''


def test_a_fetched_picture_is_its_own_original(store):
    """Nothing else can be: the browser never sees it.

    It hands over an address and the machine does the downloading, so what is
    stored is the only copy of what arrived.
    """
    images._store('drinks', 7, 'light', png('red'), 'png', original=True)
    images._store('drinks', 7, 'light', png('red'), 'png')

    assert files(store) == ['7_light.jpg', '7_light_original.jpg']


def test_throwing_the_picture_away_takes_the_original_with_it(store):
    url = images.save_upload('drinks', 7, 'light', upload(), original=upload(colour='blue'))

    images.remove_upload(url)

    assert files(store) == []


def test_a_new_extension_does_not_take_the_original_with_it(store):
    """`7_light.*` must not match `7_light_original.png`.

    Replacing a .jpg with a .png clears the other spellings of the same name,
    and the original's name begins with all of it.
    """
    images.save_upload('drinks', 7, 'light', upload(), original=upload(colour='blue'))
    images.save_upload('drinks', 7, 'light', upload(colour='green'))

    assert '7_light_original.jpg' in files(store)


def test_an_address_of_somebody_elses_choosing_is_not_followed(store):
    """Every other caller hands over an address the machine wrote itself.

    `original_of` is handed one by a browser, so the rule is asserted where it
    is made rather than through what a lookup happens to find: a path that
    walks out of the image store and finds nothing there looks exactly like a
    picture that has no original.
    """
    outside = [
        '/static/images/../../../etc/passwd',
        '/static/images/drinks/../../secrets.png',
        # A folder and a filename, which is the shape a real one has. It is
        # the folder that walks out of the store.
        '/static/images/../secrets.png',
        '/static/images/./secrets.png',
        '/etc/passwd',
        '',
    ]
    for address in outside:
        assert images._stored_path(address) is None, address
        assert images.original_of(address) == ''


def test_an_address_the_machine_wrote_is_followed(store):
    """The refusal has to be about the address and not about being cautious."""
    url = images._store('drinks', 7, 'light', png('red'), 'png')
    assert images._stored_path(url) == os.path.join(str(store), 'drinks', '7_light.jpg')


def test_the_browser_can_ask_where_the_original_is(client, store):
    """Which is how a crop taken last week can be widened this week.

    The page holds the picture's address and nothing else -- the four places
    that store one name theirs four different ways -- so the address is what
    the question is asked with.
    """
    url = images.save_upload('drinks', 7, 'light', upload(), original=upload(colour='blue'))

    res = client.get('/ws/image/original', query_string={'url': url})

    assert res.status_code == 200
    assert res.json['url'].split('?')[0] == '/static/images/drinks/7_light_original.jpg'


def test_a_picture_with_no_original_answers_plainly(client, store):
    """Rather than with a 404, which is a thing going wrong. Nothing is wrong:
    the picture was stored before originals were kept."""
    url = images._store('drinks', 7, 'light', png('red'), 'png')

    res = client.get('/ws/image/original', query_string={'url': url})

    assert res.status_code == 200
    assert res.json['url'] == ''


def test_a_refused_picture_leaves_no_original_behind(store):
    """The pair is written in the order that keeps them in step.

    A file that is not a picture is found out by Pillow, on the way to disk.
    Writing the original first would leave one standing beside whatever was
    there before -- an original of a picture the machine had just refused.
    """
    from werkzeug.exceptions import BadRequest

    with pytest.raises(BadRequest):
        images.save_upload('drinks', 7, 'light', not_a_picture(),
                           original=upload(colour='blue'))

    assert files(store) == []


def test_a_logged_out_browser_is_not_told_what_is_in_the_store(client, store):
    """It answers questions about files, so it asks for a login first.

    Real checks, because the suite otherwise runs with them off: an assertion
    about a refusal is worth nothing against a machine that refuses nobody.
    """
    from bartendro import app

    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False
    try:
        client.delete('/ws/session')
        assert client.get('/ws/session').json['authenticated'] is False

        res = client.get('/ws/image/original', query_string={'url': 'x'})
        assert res.status_code == 401
    finally:
        app.config['LOGIN_DISABLED'] = was_disabled


def test_tablet_copy_replaces_backfills_and_deletes(store):
    from PIL import Image
    upload = io.BytesIO()
    Image.new('RGBA', (1200, 600), (30, 80, 90, 128)).save(upload, format='PNG')
    upload.seek(0)
    upload.filename = 'bottle.png'
    url = images.save_upload('ingredients', 3, 'dark', upload, original=png('red'))
    card = store / 'cards/ingredients/3_dark.webp'
    with Image.open(card) as img:
        assert img.format == 'WEBP' and img.size == (400, 200)
        assert img.getpixel((5, 5))[3] == 128
    assert Image.open(images._stored_path(url)).size == (800, 400)
    card.unlink()
    assert images.backfill_cards() == 1
    assert images.backfill_cards() == 0
    assert card.is_file()
    updated = images.save_upload('ingredients', 3, 'dark', png('blue'))
    assert updated != url and Image.open(card).size == (40, 40)
    images.remove_upload(updated)
    assert not card.exists()


def test_card_cache_only_on_versioned_images(store, monkeypatch):
    from bartendro import app
    monkeypatch.setattr(app, 'static_folder', str(store))
    target = store / 'images/cards/drinks/1_light.webp'
    target.parent.mkdir(parents=True)
    target.write_bytes(b'test')
    client = app.test_client()
    path = '/static/images/cards/drinks/1_light.webp'
    assert 'immutable' in client.get(path + '?v=abcd1234').headers['Cache-Control']
    for suffix in ('', '?v=oops'):
        assert 'immutable' not in client.get(path + suffix).headers.get('Cache-Control', '')
    assert 'immutable' not in client.get(path + 'x?v=abcd1234').headers.get('Cache-Control', '')
