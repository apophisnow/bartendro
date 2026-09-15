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


def test_rubbish_is_refused(bar):
    as_admin(bar)
    res = bar.post('/ws/background',
                   data={'file': (io.BytesIO(b'not a picture'), 'notes.txt')},
                   content_type='multipart/form-data')
    assert res.status_code == 400
