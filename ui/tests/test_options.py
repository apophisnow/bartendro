# -*- coding: utf-8 -*-
"""The settings, and the two lists that have to agree about them.

A setting exists twice: as a field on `SystemOptions`, which is what the API
hands out and what the generated TypeScript is built from, and as an entry in
`bartendro_options`, which is the default a machine starts life with. Adding
one to a single list is the easy mistake, and neither half complains -- the
option simply reads back as whatever pydantic invents, or is stored and never
shown. This is here so that mistake fails a build instead of a party.
"""

import pytest

from bartendro.options import bartendro_options
from bartendro.schema import SystemOptions


def test_every_setting_has_a_default():
    missing = set(SystemOptions.model_fields) - set(bartendro_options)
    assert not missing, (
        "these settings are in SystemOptions but have no default in "
        "bartendro_options, so a fresh machine has no value for them: %s"
        % sorted(missing))


#: Stored, and deliberately never handed back.
#:
#: The rule below is that an option nobody can read is an option nobody can
#: use. A secret is the one case where unreadable is the whole point, so it is
#: an exception that has to be written down rather than one the test infers --
#: a field quietly missing from the response model and a field kept out of it
#: on purpose look identical from here.
#:
#: The wifi pair are set through POST /ws/network and the mail one through
#: POST /ws/email, and each of those endpoints answers whether a password is
#: set without saying what it is.
NEVER_HANDED_BACK = {'wifi_passwd', 'ap_passwd', 'smtp_password'}


def test_every_default_is_a_setting():
    unreachable = (set(bartendro_options) - set(SystemOptions.model_fields)
                   - NEVER_HANDED_BACK)
    assert not unreachable, (
        "these defaults are stored but are in no response model, so nothing "
        "can read them back: %s" % sorted(unreachable))


def test_a_secret_is_not_handed_to_the_browser(client):
    """The settings page fetches this on every load, and does not want these.

    `ws_network_status` two files away goes out of its way not to return them,
    reporting whether one is set so the form can show a placeholder. Two
    endpoints disagreeing about the same secret is one of them being wrong.
    """
    from bartendro import db
    from bartendro.model.option import Option

    for key in NEVER_HANDED_BACK:
        db.session.add(Option(key, 'hunter2'))
    db.session.commit()

    body = client.get('/ws/options').get_json()['options']
    assert NEVER_HANDED_BACK - set(body) == NEVER_HANDED_BACK
    assert 'hunter2' not in str(body)


def test_nor_can_one_be_written_through_the_settings_page(client):
    """The other half. They are set through POST /ws/network, which is the
    only path that has ever set them."""
    refused = client.post('/ws/options',
                          json={'options': {'wifi_passwd': 'hunter2'}})
    assert refused.status_code == 422


def test_defaults_agree_on_the_value():
    """The two lists must not merely both know a setting -- they must agree.

    A machine that has never had the setting changed reads the stored default;
    one whose row is missing falls back to the model's. Different values there
    means the same machine answers differently depending on which.
    """
    differing = {
        name: (bartendro_options[name], field.default)
        for name, field in SystemOptions.model_fields.items()
        if name in bartendro_options and bartendro_options[name] != field.default
    }
    assert not differing, (
        "stored default != model default for: %s" % differing)


def test_the_drinks_screen_can_read_everything_it_is_promised():
    """DisplayOptions is a promise; DISPLAY_OPTIONS is what keeps it.

    The drinks screen is not logged in, so it cannot read /ws/options -- these
    are the settings copied out to it, and the list of keys to copy lives apart
    from the model that describes them. Adding a field to one and not the other
    ships a screen that is told the setting exists and always sees its default,
    which is exactly how "show size option" came to be saved and then ignored.

    Two fields are not options at all and so are not in the list: the absolute
    failsafe, sent so the screen can warn before the machine refuses, and which
    ingredient a tequila shot would come from, worked out from what is loaded.
    """
    from bartendro.schema import DisplayOptions
    from bartendro.view.ws.option import COMPUTED, DISPLAY_OPTIONS

    promised = set(DisplayOptions.model_fields) - COMPUTED
    missing = promised - set(DISPLAY_OPTIONS)
    assert not missing, (
        "the drinks screen is promised these and never sent them: %s"
        % sorted(missing))


def test_nothing_is_copied_out_that_the_screen_cannot_describe():
    from bartendro.schema import DisplayOptions
    from bartendro.view.ws.option import DISPLAY_OPTIONS

    extra = set(DISPLAY_OPTIONS) - set(DisplayOptions.model_fields)
    assert not extra, (
        "copied to the drinks screen but in no model, so it is dropped on the "
        "way out: %s" % sorted(extra))


def test_the_advanced_tools_are_off_to_begin_with():
    """Settings pages fill up with things nobody came for.

    Named rather than left to the pair of tests above, because the value is
    the point: this decides whether a set-up tool sits in front of everybody
    running a bar for the rest of the machine's life.
    """
    assert bartendro_options['show_advanced_tools'] is False
    assert SystemOptions.model_fields['show_advanced_tools'].default is False


# --- saving them ------------------------------------------------------------
#
# None of this had any coverage until now: every save raised AttributeError on
# app.options after the rows were already written, so the endpoint answered 500
# while having done its job. Which means the behaviour below -- all of it
# deliberate, and most of it put there to fix something that went wrong on a
# real machine -- was resting on nobody touching it.

import sqlalchemy


def updates_to_the_option_table(db):
    """Count UPDATE statements actually issued against the option table.

    A list rather than a counter so a failure can say what was written. The
    matcher is case-insensitive on purpose: an earlier attempt at this test
    looked for `UPDATE "OPTION"` and never matched what SQLite emits, so it
    passed whether or not the code under test did the right thing.
    """
    seen = []

    @sqlalchemy.event.listens_for(db.engine, "before_cursor_execute")
    def record(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().lower().startswith("update option"):
            seen.append((statement, parameters))

    return seen


def save(client, **options):
    return client.post('/ws/options', json={'options': options})


def test_saving_a_setting_answers_200_and_writes_it(client):
    assert save(client, max_ingredient_ml=99).status_code == 200
    assert client.get('/ws/options').get_json()['options']['max_ingredient_ml'] == 99


def test_a_save_leaves_the_settings_it_was_not_sent_alone(client):
    """The regression that stranded a headless machine on its own hotspot.

    This endpoint used to empty the option table and rewrite it from the
    payload, so saving one switch from a page that did not happen to include
    the wifi configuration silently threw the wifi configuration away -- and
    the machine came back up on its own access point with nobody near it.
    """
    from bartendro import db
    from bartendro.model.option import Option

    save(client, wifi_mode='client', wifi_ssid='the-house')
    # The password is written by POST /ws/network rather than from here, so it
    # goes in as that endpoint leaves it. It is the row that mattered: a
    # machine that kept its ssid and lost its password is just as stranded.
    db.session.add(Option('wifi_passwd', 'hunter2'))
    db.session.commit()

    save(client, turbo_mode=True)

    after = client.get('/ws/options').get_json()['options']
    assert after['wifi_ssid'] == 'the-house'
    assert after['wifi_mode'] == 'client'
    assert after['turbo_mode'] is True
    assert Option.query.filter_by(key='wifi_passwd').one().value == 'hunter2'


def test_a_flag_survives_the_round_trip_as_a_flag(client):
    """Stored as 1/0, because load_options reads a flag back through int()."""
    save(client, show_advanced_tools=True)
    assert client.get('/ws/options').get_json()['options']['show_advanced_tools'] is True

    save(client, show_advanced_tools=False)
    assert client.get('/ws/options').get_json()['options']['show_advanced_tools'] is False


def test_saving_an_unchanged_value_writes_nothing(client):
    """SD cards wear out, and a live-updating settings page saves constantly.

    The subtle half is the flag: the stored form of True is "1", which never
    equals str(True), so before that was handled every save of a switch
    rewrote its row however many times the card was re-rendered.
    """
    from bartendro import db
    save(client, max_ingredient_ml=42, turbo_mode=True)

    writes = updates_to_the_option_table(db)
    save(client, max_ingredient_ml=42, turbo_mode=True)
    assert writes == [], "rewrote rows that had not changed: %r" % (writes,)

    save(client, max_ingredient_ml=43)
    assert len(writes) == 1, "a real change should have been written once"


def test_the_running_machine_sees_the_change_at_once(client, options):
    """Settings are read from app.options, not from the database, on every pour.

    Without this the new value sits in the table until the next restart, and
    the machine goes on pouring to the old one.
    """
    from bartendro import app
    assert app.options.max_ingredient_ml == 0

    save(client, max_ingredient_ml=150)
    assert app.options.max_ingredient_ml == 150


def test_saving_works_before_the_options_have_been_loaded(client):
    """app.options does not exist until load_options() has run.

    It always has on a real machine -- and when it has not, startup failed and
    before_request refuses everything anyway. But the write should not depend
    on it, and it used to: the row was saved and the request then died 500.
    """
    from bartendro import app
    assert not hasattr(app, 'options')

    assert save(client, drink_size=175).status_code == 200
    assert client.get('/ws/options').get_json()['options']['drink_size'] == 175


# --- loading them at boot ---------------------------------------------------

def test_a_setting_this_version_does_not_know_is_ignored(client, monkeypatch):
    """A row left behind by a downgrade, or by a setting since removed.

    It was meant to be ignored and was not. The `except KeyError: pass` sat
    above the setattr rather than around it, so an unrecognised row fell
    through still holding the *previous* row's value and filed that under this
    row's name -- and raised UnboundLocalError outright when the unknown row
    came first, which is a machine that will not boot.
    """
    from types import SimpleNamespace
    from bartendro import app, db
    from bartendro.model.option import Option
    from bartendro.options import load_options

    # load_options asks the hardware how many dispensers answered.
    monkeypatch.setattr(app, 'driver', SimpleNamespace(count=lambda: 15),
                        raising=False)

    # First, so it is the row that used to leave `value` undefined.
    db.session.add(Option('login_passwd', 'boozemeup'))
    db.session.commit()
    assert db.session.query(Option).first().key == 'login_passwd'

    loaded = load_options()

    assert not hasattr(loaded, 'login_passwd'), \
        "a setting this version has no default for was loaded anyway"
    # And the settings around it are still their own values, not each other's.
    assert loaded.drink_size == 150
    assert loaded.max_ingredient_ml == 120
    assert loaded.ap_ssid == 'bartendro'


def test_a_flag_loads_as_the_number_everything_reads(client, monkeypatch):
    """bool is a subclass of int, so flags have always come back as 1/0.

    Pinned because it is load-bearing and invisible: the branch that looked
    like it handled booleans named an undefined `boolean`, and would have
    raised NameError the first time it ran. It never ran.
    """
    from types import SimpleNamespace
    from bartendro import app, db
    from bartendro.model.option import Option
    from bartendro.options import load_options

    monkeypatch.setattr(app, 'driver', SimpleNamespace(count=lambda: 15),
                        raising=False)
    db.session.add(Option('turbo_mode', 1))
    db.session.commit()

    loaded = load_options()
    assert loaded.turbo_mode == 1
    assert loaded.wifi_ssid == ''


# --- what the drinks screen is handed ------------------------------------------

def test_the_drinks_screen_reads_the_settings_the_bar_chose(client, options):
    """It is not logged in, so this endpoint is the only way it learns anything.

    Until now it answered 500 outside a booted machine, for the same reason
    saving did -- which is why the copying-out above was never covered either.
    """
    options.ask_for_photo = False
    options.ask_for_email = True
    options.ask_for_pin = False

    body = client.get('/ws/display-options').get_json()
    assert body['ask_for_photo'] is False
    assert body['ask_for_email'] is True
    assert body['ask_for_pin'] is False


def test_the_drinks_screen_still_answers_before_the_machine_has_booted(client):
    """Falling back to the shipped defaults, because a customer staring at a
    blank menu learns nothing from a 500."""
    from bartendro import app
    assert not hasattr(app, 'options')

    body = client.get('/ws/display-options').get_json()
    assert body['ask_for_photo'] is True
    assert body['ask_for_email'] is False
    # Not an option at all -- the absolute failsafe, sent so the screen can
    # warn before the machine refuses.
    assert body['max_dispense_ml'] > 0


def test_the_machine_says_what_it_is_called(client, options):
    """The heading on every screen, and the browser tab. A bar running two of
    these has no other way to say which one it is looking at."""
    options.machine_name = 'The Wet Bandit'

    assert client.get('/ws/display-options').get_json()['machine_name'] \
        == 'The Wet Bandit'


def test_a_name_somebody_cleared_is_not_an_empty_heading(client, options):
    """The fallback is here rather than in the browser, so the shipped name is
    written down once -- and a blank heading reads as a broken screen."""
    options.machine_name = '   '

    assert client.get('/ws/display-options').get_json()['machine_name'] \
        == 'Bender 9000'


# --- is there a tequila plumbed in? --------------------------------------------

def _load(dispenser_id, ingredient_id):
    """Plumb an ingredient into a dispenser."""
    from bartendro import db
    from bartendro.model.dispenser import Dispenser
    from bartendro.model.ingredient import Ingredient
    row = Dispenser(db.session.get(Ingredient, ingredient_id))
    row.id = dispenser_id
    db.session.add(row)
    db.session.commit()


def test_no_tequila_is_no_tequila(tree):
    """The tree fixture is whiskey and vodka. The joke must not fire."""
    from bartendro.view.ws.option import loaded_tequila_id
    _load(1, 3)  # Eagle Rare
    assert loaded_tequila_id() == 0


def test_a_tequila_by_name_is_found(tree):
    from bartendro import db
    from bartendro.model.ingredient import Ingredient
    from bartendro.view.ws.option import loaded_tequila_id

    row = Ingredient(name='Tequila', desc='')
    row.id = 40
    db.session.add(row)
    db.session.commit()
    _load(1, 40)
    assert loaded_tequila_id() == 40


def test_a_named_bottle_under_tequila_is_found_and_is_what_pours(tree):
    """A dispenser holds "Espolon Blanco", not the category above it. The shot
    has to pour what is actually in the bottle."""
    from bartendro import db
    from bartendro.model.ingredient import Ingredient
    from bartendro.view.ws.option import loaded_tequila_id

    for id_, name, parent in ((40, 'Tequila', None), (41, 'Espolon Blanco', 40)):
        row = Ingredient(name=name, desc='')
        row.id = id_
        row.parent_id = parent
        db.session.add(row)
    db.session.commit()
    _load(1, 41)

    assert loaded_tequila_id() == 41, "should pour the bottle, not the category"


def test_a_cycle_in_the_tree_does_not_hang_the_drinks_screen(tree):
    """Walking up parents is only safe if the tree really is one. This endpoint
    is public and polled, so a loop here would take the menu down."""
    from bartendro import db
    from bartendro.model.ingredient import Ingredient
    from bartendro.view.ws.option import loaded_tequila_id

    for id_, parent in ((50, 51), (51, 50)):
        row = Ingredient(name='knot %d' % id_, desc='')
        row.id = id_
        row.parent_id = parent
        db.session.add(row)
    db.session.commit()
    _load(1, 50)

    assert loaded_tequila_id() == 0


# --- one row per setting ------------------------------------------------------

def test_a_setting_cannot_exist_twice(client):
    """It could, and a setting with two rows could not be changed.

    `load_options` walks every row calling setattr, so the last one wins. A
    save reaches for `filter_by(key=...).first()`, so the first one is what it
    writes. Between them, pressing a switch reported success, wrote the copy
    nothing reads, and changed nothing -- with no error anywhere to say so.
    """
    import sqlalchemy

    from bartendro import db
    from bartendro.model.option import Option

    db.session.add(Option('turbo_mode', '1'))
    db.session.commit()

    db.session.add(Option('turbo_mode', '0'))
    with pytest.raises(sqlalchemy.exc.IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_the_setting_that_is_there_still_saves(client):
    """The rule is about copies, not about writing."""
    assert save(client, turbo_mode=True).status_code == 200
    assert save(client, turbo_mode=False).status_code == 200
    assert client.get('/ws/options').get_json()['options']['turbo_mode'] is False
