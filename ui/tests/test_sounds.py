# -*- coding: utf-8 -*-
"""The clips the machine plays, and the ones a bar brings of its own.

A few ship with the frontend build. Anything a bar uploads lands beside the
pictures instead, because it belongs to the machine rather than to the build:
it survives a deploy and it is backed up with everything else put in by hand.

Nothing here re-encodes a sound. A picture is shrunk on the way in because the
machine serves it to a tablet that will draw it 200px wide; a clip has no
equivalent, and re-encoding one is how it comes out worse than it went in. The
only defence is a size ceiling, so that is the part worth testing.
"""
import io

import pytest
from werkzeug.datastructures import FileStorage
from werkzeug.exceptions import BadRequest

from bartendro import app, sounds
from bartendro.model.option import Option


@pytest.fixture
def shelf(tmp_path, monkeypatch):
    """An empty sounds folder that is not the real one."""
    monkeypatch.setattr(sounds, 'STATIC_SOUND_ROOT', str(tmp_path))
    return tmp_path


def upload(name, data=b'ID3fake-audio-bytes'):
    return FileStorage(stream=io.BytesIO(data), filename=name)


# --- names -------------------------------------------------------------------

def test_a_name_survives_well_enough_to_recognise():
    """It is picked out of a list weeks later, so it must not become a hash."""
    assert sounds.clean_name('doorbell.mp3') == 'doorbell.mp3'


def test_a_name_that_cannot_go_in_a_url_is_made_to():
    assert sounds.clean_name("Karl's mix (final)(2).MP3") == 'Karl-s-mix-final-2.mp3'


def test_a_name_that_is_all_punctuation_still_becomes_something():
    assert sounds.clean_name('***.mp3') == 'sound.mp3'


# --- taking one in ------------------------------------------------------------

def test_a_clip_is_saved_and_served_from_the_sounds_folder(shelf):
    url = sounds.save_upload(upload('bell.mp3'))

    assert url == '/static/sounds/bell.mp3'
    assert (shelf / 'bell.mp3').exists()


def test_uploading_twice_keeps_both(shelf):
    """Replacing silently would change a sound already assigned to a moment,
    which is a surprising thing for "upload" to do to somebody's setting."""
    first = sounds.save_upload(upload('bell.mp3'))
    second = sounds.save_upload(upload('bell.mp3'))

    assert first == '/static/sounds/bell.mp3'
    assert second == '/static/sounds/bell-2.mp3'
    assert len(sounds.uploaded()) == 2


def test_something_the_browser_cannot_play_is_refused(shelf):
    with pytest.raises(BadRequest):
        sounds.save_upload(upload('sound.exe'))
    assert sounds.uploaded() == []


def test_a_file_bigger_than_the_ceiling_is_refused(shelf):
    """The machine serves this over its own access point at a party."""
    huge = b'x' * (sounds.MAX_BYTES + 1)
    with pytest.raises(BadRequest):
        sounds.save_upload(upload('long.mp3', huge))
    assert sounds.uploaded() == []


def test_an_empty_file_is_refused(shelf):
    with pytest.raises(BadRequest):
        sounds.save_upload(upload('nothing.mp3', b''))


def test_nothing_at_all_is_refused(shelf):
    with pytest.raises(BadRequest):
        sounds.save_upload(None)


# --- the catalogue ------------------------------------------------------------

def test_shipped_clips_are_offered_and_are_not_deletable(shelf):
    shipped = [row for row in sounds.catalogue() if not row[2]]

    assert [url for url, _, _ in shipped] == list(sounds.SHIPPED)
    assert all(name for _, name, _ in shipped)


def test_an_uploaded_clip_joins_the_list_and_is_deletable(shelf):
    sounds.save_upload(upload('bell.mp3'))
    mine = [row for row in sounds.catalogue() if row[2]]

    assert mine == [('/static/sounds/bell.mp3', 'bell.mp3', True)]


# --- throwing one away --------------------------------------------------------

def test_deleting_takes_the_file_with_it(shelf):
    url = sounds.save_upload(upload('bell.mp3'))

    assert sounds.remove_upload(url) is True
    assert sounds.uploaded() == []


def test_a_url_with_a_path_in_it_cannot_walk_out_of_the_folder(shelf, tmp_path):
    """The name is taken apart and rebuilt rather than trusted."""
    outside = tmp_path.parent / 'precious.mp3'
    outside.write_bytes(b'do not delete me')

    assert sounds.remove_upload('/static/sounds/../precious.mp3') is False
    assert outside.exists()


def test_a_shipped_clip_cannot_be_deleted(shelf):
    assert sounds.remove_upload('/sounds/chime.mp3') is False


# --- through the endpoints ----------------------------------------------------

def test_deleting_a_clip_frees_every_moment_it_was_on(client, options, shelf):
    """A setting pointing at a file that is gone is a moment that has silently
    stopped making a noise, and silence nobody chose is the whole failure this
    screen exists to prevent."""
    url = sounds.save_upload(upload('bell.mp3'))
    app.options.sound_glass_claimed = url
    app.options.sound_shot = url

    res = client.delete('/ws/sounds?url=%s' % url)

    assert res.status_code == 200
    assert app.options.sound_glass_claimed == ''
    assert app.options.sound_shot == ''
    assert Option.query.filter_by(key='sound_shot').first().value == ''


def test_a_shipped_clip_cannot_be_deleted_through_the_endpoint(client, shelf):
    assert client.delete('/ws/sounds?url=/sounds/chime.mp3').status_code == 400


def test_the_list_offers_shipped_and_uploaded_together(client, shelf):
    sounds.save_upload(upload('bell.mp3'))
    body = client.get('/ws/sounds').get_json()

    urls = [s['url'] for s in body['sounds']]
    assert '/sounds/chime.mp3' in urls
    assert '/static/sounds/bell.mp3' in urls


def test_uploading_assigns_nothing(client, options, shelf):
    """Putting a new file straight onto whichever moment somebody happened to
    be looking at would be a surprising thing for "upload" to do."""
    app.options.sound_glass_claimed = '/sounds/chime.mp3'
    before = app.options.sound_glass_claimed
    res = client.post('/ws/sounds',
                      data={'file': (io.BytesIO(b'ID3fake'), 'bell.mp3')},
                      content_type='multipart/form-data')

    assert res.status_code == 200
    assert app.options.sound_glass_claimed == before
