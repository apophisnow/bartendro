# -*- coding: utf-8 -*-
"""The picture behind the drinks menu."""
import io
import time

import pytest

from bartendro import app, db, images
from bartendro.model.option import Option
from bartendro.model.user import User, ROLE_ADMIN, ROLE_STAFF


@pytest.fixture
def bar(client, options, tmp_path, monkeypatch):
    # Written somewhere disposable, as test_images.py does. Without this the
    # suite uploads into the repository's own content directory and leaves the
    # pictures there.
    monkeypatch.setattr(images, 'STATIC_IMAGE_ROOT', str(tmp_path))

    was_disabled = app.config.get('LOGIN_DISABLED')
    app.config['LOGIN_DISABLED'] = False
    now = int(time.time())
    for name, role, password in (('karl', ROLE_ADMIN, 'boozemeup'),
                                 ('jo', ROLE_STAFF, 'pumps')):
        user = User(name, role, now)
        user.set_password(password)
        db.session.add(user)
    db.session.commit()
    yield client
    app.config['LOGIN_DISABLED'] = was_disabled


def as_admin(client):
    client.post('/ws/session', json={'name': 'karl', 'password': 'boozemeup'})
    return client


def a_picture(name='bar.png'):
    """A real PNG, small enough to be cheap and large enough to be shrunk."""
    from PIL import Image
    buf = io.BytesIO()
    Image.new('RGB', (2400, 1200), (20, 30, 40)).save(buf, 'PNG')
    buf.seek(0)
    return {'file': (buf, name)}


def another_picture(name='bar.png'):
    """A different picture. Same size and format, so the two are stored under
    one name and can only be told apart by their contents."""
    from PIL import Image
    buf = io.BytesIO()
    Image.new('RGB', (2400, 1200), (200, 10, 10)).save(buf, 'PNG')
    buf.seek(0)
    return {'file': (buf, name)}


def stored(key):
    row = Option.query.filter_by(key=key).first()
    return row.value if row else None


def test_only_an_admin_may_paper_the_walls(bar):
    assert bar.post('/ws/background', data=a_picture(),
                    content_type='multipart/form-data').status_code == 401
    bar.post('/ws/session', json={'name': 'jo', 'password': 'pumps'})
    assert bar.post('/ws/background', data=a_picture(),
                    content_type='multipart/form-data').status_code == 403


def test_a_picture_is_stored_and_the_menu_is_told_about_it(bar):
    as_admin(bar)
    res = bar.post('/ws/background', data=a_picture(),
                   content_type='multipart/form-data')
    assert res.status_code == 200
    url = res.get_json()['url']
    assert url.startswith('/static/images/background/')

    assert stored('background_image') == url
    # The drinks screen is not logged in, so this is the only way it learns.
    shown = bar.get('/ws/display-options').get_json()
    assert shown['background_image'] == url
    assert shown['background_darken'] == 45
    assert shown['background_blur'] == 3


def test_a_background_is_kept_larger_than_a_drink_photograph(bar):
    """It fills a screen rather than a card. 800px would be visibly soft."""
    from PIL import Image
    as_admin(bar)
    url = bar.post('/ws/background', data=a_picture(),
                   content_type='multipart/form-data').get_json()['url']

    import os
    name = url.split('?', 1)[0][len('/static/images/'):]
    path = os.path.join(images.STATIC_IMAGE_ROOT, name)
    assert max(Image.open(path).size) == images.BACKGROUND_EDGE
    assert images.BACKGROUND_EDGE > images.MAX_EDGE


def test_removing_it_goes_back_to_plain(bar):
    """And takes the file with it: nothing points at it any more."""
    import os
    as_admin(bar)
    bar.post('/ws/background', data=a_picture(), content_type='multipart/form-data')
    assert bar.delete('/ws/background').status_code == 200
    assert stored('background_image') == ''
    assert bar.get('/ws/display-options').get_json()['background_image'] == ''

    directory = os.path.join(images.STATIC_IMAGE_ROOT, 'background')
    assert os.listdir(directory) == [], "the picture is still on the card"


def test_replacing_it_leaves_one_picture_behind_not_two(bar):
    """An SD card fills up.

    There is only ever one background, so it is stored under one name and a
    replacement lands on top of it -- and an upload in a different format has
    its predecessor cleared, since the name carries the extension.
    """
    import os
    as_admin(bar)
    bar.post('/ws/background', data=a_picture('one.png'),
             content_type='multipart/form-data')
    bar.post('/ws/background', data=a_picture('two.jpg'),
             content_type='multipart/form-data')

    directory = os.path.join(images.STATIC_IMAGE_ROOT, 'background')
    assert len(os.listdir(directory)) == 1, os.listdir(directory)


def test_a_replacement_of_the_same_format_is_not_deleted_on_its_way_in(bar):
    """The address carries a fingerprint; the file it names does not.

    There is one background and it is stored under one name, so a replacement
    of the same format differs from its predecessor only in the ?v=. Comparing
    the stored addresses made that look like a second file and removed the one
    just written, leaving the option pointing at nothing -- a blank screen
    where the operator had just watched a picture upload.
    """
    import os
    as_admin(bar)
    bar.post('/ws/background', data=a_picture(),
             content_type='multipart/form-data')
    url = bar.post('/ws/background', data=another_picture(),
                   content_type='multipart/form-data').get_json()['url']

    name = url.split('?', 1)[0][len('/static/images/'):]
    assert os.path.exists(os.path.join(images.STATIC_IMAGE_ROOT, name))
    assert stored('background_image') == url


# --- fetched rather than uploaded --------------------------------------------
#
# The tablet at the bar is the one screen with no camera roll to upload from,
# so an address is how a background usually arrives. Stubbed at `fetch_url`:
# what is worth testing here is that the picture goes through the same storing
# as an upload, not that urllib works.

@pytest.fixture
def from_the_web(monkeypatch):
    def answer(data):
        monkeypatch.setattr(images, 'fetch_url', lambda url: (data, 'png'))
    return answer


def test_an_address_is_fetched_and_stored_like_an_upload(bar, from_the_web):
    from_the_web(a_picture()['file'][0].getvalue())
    as_admin(bar)
    res = bar.post('/ws/background',
                   data={'url': 'https://example.com/bar.png'},
                   content_type='multipart/form-data')
    assert res.status_code == 200
    url = res.get_json()['url']
    assert url.startswith('/static/images/background/')
    assert stored('background_image') == url
    assert bar.get('/ws/display-options').get_json()['background_image'] == url


def test_a_fetched_background_is_kept_at_background_size(bar, from_the_web):
    """The size is the endpoint's to choose, and the two ways in must agree --
    a fetched picture stored at card size is soft on the tablet and nothing
    says why."""
    from PIL import Image
    import os
    from_the_web(a_picture()['file'][0].getvalue())
    as_admin(bar)
    url = bar.post('/ws/background',
                   data={'url': 'https://example.com/bar.png'},
                   content_type='multipart/form-data').get_json()['url']

    name = url.split('?', 1)[0][len('/static/images/'):]
    path = os.path.join(images.STATIC_IMAGE_ROOT, name)
    assert max(Image.open(path).size) == images.BACKGROUND_EDGE


def test_only_an_admin_may_fetch_one(bar, from_the_web):
    from_the_web(a_picture()['file'][0].getvalue())
    address = {'url': 'https://example.com/bar.png'}
    assert bar.post('/ws/background', data=address).status_code == 401
    bar.post('/ws/session', json={'name': 'jo', 'password': 'pumps'})
    assert bar.post('/ws/background', data=address).status_code == 403


def test_an_address_that_is_not_a_web_address_is_refused(bar):
    """file:// would read the machine's own disk and serve it back."""
    as_admin(bar)
    for address in ('file:///etc/passwd', 'notes.png', ''):
        res = bar.post('/ws/background', data={'url': address},
                       content_type='multipart/form-data')
        assert res.status_code == 400, address


def test_rubbish_fetched_from_the_web_is_refused(bar, from_the_web):
    """Coming off an address is not evidence of being a picture."""
    from_the_web(b'not a picture')
    as_admin(bar)
    assert bar.post('/ws/background',
                    data={'url': 'https://example.com/x.png'},
                    content_type='multipart/form-data').status_code == 400


def test_rubbish_is_refused(bar):
    as_admin(bar)
    res = bar.post('/ws/background',
                   data={'file': (io.BytesIO(b'not a picture'), 'notes.txt')},
                   content_type='multipart/form-data')
    assert res.status_code == 400


# --- how solid a card is -----------------------------------------------------

def test_card_opacity_reaches_the_screen_that_draws_the_cards(bar):
    """It is the drinks screen that has to know, and it is not logged in.

    Kept apart from the picture settings because it is not one of them: a bar
    can want cards you can see through over a plain colour, and a machine with
    no background at all still draws cards.
    """
    assert bar.get('/ws/display-options').get_json()['card_opacity'] == 100

    as_admin(bar)
    assert bar.post('/ws/options',
                    json={'options': {'card_opacity': 70},
                          'logout': False}).status_code == 200

    assert stored('card_opacity') == '70'
    assert bar.get('/ws/display-options').get_json()['card_opacity'] == 70


def test_a_plain_machine_draws_solid_cards(bar):
    """The default is the screen the machine has always drawn. An operator who
    never opens the setting should not be able to tell it exists."""
    assert bar.get('/ws/display-options').get_json()['card_opacity'] == 100
    assert stored('card_opacity') is None, "nothing written until somebody sets it"


def test_the_bar_colour_reaches_the_screen_that_draws_with_it(bar):
    """One colour, stored as text. What it touches is the screen's business --
    buttons, the focus ring, the chart -- and the table only keeps the choice."""
    assert bar.get('/ws/display-options').get_json()['primary_color'] == ''

    as_admin(bar)
    assert bar.post('/ws/options',
                    json={'options': {'primary_color': '#ff8800'},
                          'logout': False}).status_code == 200

    assert stored('primary_color') == '#ff8800'
    assert bar.get('/ws/display-options').get_json()['primary_color'] == '#ff8800'


def test_clearing_the_colour_goes_back_to_the_shipped_theme(bar):
    """Blank rather than a grey, because the shipped theme is two greys -- one
    for light and one for dark -- and no single value can mean both."""
    as_admin(bar)
    bar.post('/ws/options', json={'options': {'primary_color': '#ff8800'},
                                  'logout': False})
    bar.post('/ws/options', json={'options': {'primary_color': ''},
                                  'logout': False})

    assert stored('primary_color') == ''
    assert bar.get('/ws/display-options').get_json()['primary_color'] == ''
