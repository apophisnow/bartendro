# -*- coding: utf-8 -*-
import logging
from bartendro import app, db
from bartendro.model.option import Option

log = logging.getLogger('bartendro')

bartendro_options = {
    # Run with no router board attached, pretending every pour worked. Read at
    # startup, so changing it takes a restart -- the serial port and the
    # dispenser count are settled once, when the driver opens.
    'simulate_hardware': False,
    'use_liquid_level_sensors': False,
    'must_login_to_dispense': False,
    # Who may log in is the user table's business now. There were two rows
    # here, in plain text, which meant /ws/options handed the admin password to
    # the browser on every settings load.
    #
    # What this machine is called: the heading on every screen and the name in
    # the browser tab. It was the string "Bender 9000" typed into two files, so
    # a bar running two of these had two machines with the same name over both
    # of them and no way to say which was which but walking over to one.
    #
    # Blank is not the empty heading it looks like -- the screens fall back to
    # this, because a bar with no name over the door reads as a broken screen.
    'machine_name': "Bender 9000",
    #
    # Ounces or millilitres, for everything anybody reads: menu, recipes,
    # reports, the lot. Volumes are stored in millilitres whatever this says
    # -- it changes how a number is shown and never what is written down. Off,
    # so the default is ounces.
    'metric': False,
    # What the bar counts money in. One bar, buying in one place, so a symbol
    # is the whole of the currency support that is wanted here.
    'currency_symbol': "$",
    'drink_size': 150,
    'taster_size': 30,
    'shot_size': 30,
    # The measure of one spirit inside a mixed drink, which is not the same
    # number as a shot poured on its own -- a bar may build cocktails on 1.5 oz
    # and still serve a 2 oz shot. Used as the starting amount when adding an
    # ingredient to a recipe written in real measures.
    'standard_pour_ml': 44,
    'test_dispense_ml': 10,
    'show_strength': True,
    # The plain Double switch: twice the standard pour of the base spirit and
    # nothing else. Separate from show_strength, which is the finer-grained
    # strength control -- a bar wants one or the other, rarely both.
    'show_double': True,
    'show_size': True,
    'show_taster': False,
    'strength_steps': 2,
    'use_shotbot_ui': False,
    'show_feeling_lucky': False,
    # Whether a guest tapping a glass the machine has never seen is offered the
    # welcome form, and the glass entered for them. On, because at a party the
    # alternative is somebody finding a member of staff before they can have a
    # drink. Off for a bar that wants its glasses accounted for -- an unknown
    # tag is then a message rather than a new row, and any NFC card in
    # somebody's wallet stops being able to become a glass.
    'guests_may_add_glasses': True,
    # What the welcome screen asks somebody for when they claim a glass.
    #
    # A name is not here because it is not optional: it is the whole point --
    # without one there is nobody to attribute a drink to. The rest are, and a
    # bar that wants a name and nothing else should be able to say so. Asked,
    # never required: a guest who skips the field still gets their drink,
    # because the alternative is somebody standing at a machine that will not
    # serve them until they type an address.
    'ask_for_photo': True,
    'ask_for_email': False,
    # Whether the welcome screen offers a PIN. What it buys is privacy
    # rather than access: tapping still logs somebody straight in, and the
    # PIN is asked for only when they reach their own blood-alcohol figure
    # or their own details. Almost nobody sets one, which is the point.
    'ask_for_pin': True,
    'ask_for_phone': False,
    # Weight and sex are asked for one reason and feed one number: the
    # blood-alcohol estimate. Off by default, because a bar that is not
    # showing that number has no business asking, and because they are the two
    # most personal things on the form.
    'ask_for_weight': False,
    'ask_for_sex': False,
    # Whether anybody is offered the estimate at all. Somebody who has been
    # asked their weight and sex and is then shown nothing has been asked for
    # nothing, so this is what the two above are for.
    'show_bac': True,
    # Where the machine stops serving a guest. 0.15 is the bottom of the stage
    # the published charts call serious impairment -- vomiting likely, gross
    # motor control lost, may not be able to walk unassisted -- so a bar that
    # has not thought about this at all still stops somewhere well short of
    # the stupor that begins at 0.20. 0 switches it off.
    #
    # Guests only, and for the same reason the idle logout is: staff typed a
    # password to get in, every pour they make for somebody else is logged to
    # them, and a bartender locked out of their own machine halfway through
    # service is a worse failure than the one this prevents.
    'bac_cutoff': 0.15,
    # Where the machine says something rather than stopping. The guest is told
    # where the estimate has got to and is served anyway, which is the half of
    # this a bar can offer without deciding anybody's evening for them.
    #
    # Off by default, unlike the cutoff. A cutoff is the bar's own policy about
    # its own service and ships set to something sensible; a warning is the
    # machine speaking to a guest about their body, and at a number like 0.08
    # -- the one everybody reads as the driving limit -- an unasked-for warning
    # would be this thing offering a judgement it says on its own screens it
    # cannot make. So the bar turns it on and picks the number.
    #
    # Above the cutoff it never fires, because the pour is refused first. That
    # is left to fall out rather than be validated away: the two are
    # independent settings and a bar mid-way through changing both should not
    # be argued with.
    'bac_warn': 0.0,
    # What a guest who has been turned down is offered instead, out of
    # whichever pump the bar has marked `allow_when_cutoff`.
    #
    #   'no'     nothing. The refusal is the whole answer.
    #   'told'   a glass of water, and the machine says so.
    #   'quiet'  a glass of water, and nothing is said about why.
    #
    # One setting rather than two flags and a sentence about which wins: the
    # three arrangements are three states, and a control that can only be in
    # one of them cannot be in a fourth that has to be explained away.
    #
    # Nothing happens in any mode until a pump is marked, so this setting on
    # its own changes nothing -- which is the safe direction for a default.
    #
    # 'quiet' is the mode worth being careful about. The machine pours and
    # confirms that something poured, and it does not claim to have made the
    # drink that was asked for -- a bar that wants to avoid a scene can have
    # that, and a machine that says "Cosmopolitan poured" over a glass of
    # water is a machine that lies to somebody in no state to check.
    'cutoff_pour': 'no',
    # What that is: one bottle, or one recipe. "ingredient:90" or "drink:12",
    # and empty for nothing, which is what every machine starts with and what
    # leaves the two modes above with nothing to pour.
    #
    # One value because it is one control and one decision -- "if I have to
    # turn somebody down, give them this". Two id settings with a rule about
    # which of them wins would be three states pretending to be four.
    #
    # A bottle fills the glass in front of them, less whatever headroom the
    # bar leaves; a recipe is made at its own size, like any other drink. The
    # browser works both out, because both are sums it already does for every
    # card on the menu -- and pours them through the ordinary pour endpoint,
    # where a cutoff lets through anything with no alcohol in it. Which is
    # also the rail under this setting: point it at a gin and the pour is
    # refused exactly as the drink it replaced was.
    'cutoff_pour_choice': "",
    # How long a guest identified only by their glass stays logged in without
    # touching anything. Somebody wanting to know whose glass this is taps it,
    # reads the answer and walks off -- and the next person at the machine
    # should not be pouring on their tab. Seconds; 0 never logs them out.
    #
    # Does not apply to staff or admins: they typed a password to get in, and
    # being thrown out of a half-finished recipe is its own bug.
    #
    # A minute rather than the half a minute this shipped with. Thirty seconds
    # is how long it takes to read a menu while talking to somebody, and a bar
    # running with `must_login_to_dispense` found out the hard way: the guest
    # is forgotten with the drink still on the screen in front of them, presses
    # Pour, and the machine answers 401 over fifteen pumps with their lights
    # on. The failure looks like broken hardware and is a clock.
    'guest_idle_seconds': 60,
    # The two sections the menu works out for itself.
    #
    # Every other section is a drink_style row the operator made, named and
    # filled. These two are neither: Popular is whatever has been poured most
    # lately, and Other is whatever nobody has filed. They still appear on the
    # menu as headings, so they need the three things a heading has -- a name,
    # a place in the running order, and whether to draw it at all -- and there
    # is no row to keep them on.
    #
    # Both default on, and to the places they have always occupied: Popular
    # above every section and Other below every one. A setting that changes
    # what a machine already does is a setting nobody asked for. The ranks sit
    # outside the range the sections renumber into (0..n) so that ordering
    # needs one comparator and no rule about who wins a tie.
    'show_popular': True,
    'popular_label': "Popular",
    'popular_rank': -1,
    'show_unfiled': True,
    # "Other" is what the menu has always called it. The key says `unfiled`
    # because that is the mechanism -- recipes in no section -- and the label
    # is the operator's to change.
    'unfiled_label': "Other",
    'unfiled_rank': 1000,
    # Two more the menu can work out, and neither is on to start with.
    #
    # The rule above cuts the other way for these: Popular and Other default on
    # because they are what the menu already did, and these two are headings no
    # machine has ever drawn. Switching them on by default would rearrange
    # every bar's menu to answer a question nobody there had asked.
    #
    # Virgin is every recipe with no alcohol in any line of it -- the same
    # question the cutoff asks of a pour, so a bar that turns this on is
    # showing its guests exactly the shelf a cut-off guest is still served
    # from.
    'show_virgin': False,
    'virgin_label': "Virgin",
    'virgin_rank': 900,
    # Whether a dash of bitters is allowed in one.
    #
    # On, because it is what a bar means by the word: two dashes of Angostura
    # is under a millilitre of 45%, and nobody has ever got drunk on virgin
    # drinks. A section that threw out every recipe seasoned with bitters
    # would be a stricter list than the one the operator thought they were
    # switching on.
    #
    # Off is the reason it is a setting at all. Somebody avoiding alcohol for
    # religious reasons is not asking about the dose, and a heading that says
    # Virgin is the one place on the menu they should not have to ask. The
    # bar's own kind column decides what a bitters is -- see TYPE_BITTERS,
    # which is the shelf's answer and exactly this question.
    'virgin_allows_bitters': True,
    # Hand Crafted is every recipe with a written step in its method: the ones
    # where somebody shakes, stirs, muddles or strains. A recipe that only
    # carries a garnish is not one of them -- the menu offers "add the cherry"
    # on its own, and a section of drinks that need nothing but a cherry is a
    # section about garnishes rather than about craft.
    'show_handcrafted': False,
    'handcrafted_label': "Hand Crafted",
    'handcrafted_rank': 901,
    # A picture behind the drinks menu, and the two knobs that make one
    # usable as a background rather than as decoration competing with the text.
    # The URL of an uploaded image; blank is the plain background.
    'background_image': "",
    # Percent of black laid over it, and pixels of blur under it. Both default
    # to something rather than nothing: a photograph at full contrast behind a
    # menu is unreadable, and the operator who uploads one wants a background,
    # not a wallpaper.
    'background_darken': 45,
    'background_blur': 3,
    # How much of what is behind a card shows through it, as a percentage of
    # opaque. 100 is the plain card the machine has always drawn; lower lets
    # the picture through. Its own setting rather than part of the background,
    # because a bar can want translucent cards over a plain colour too -- and
    # because it is the one appearance knob that changes every screen rather
    # than just the menu.
    'card_opacity': 100,
    # The bar's own colour, as `#rrggbb`. Blank leaves the theme as shipped.
    # One colour and not a palette: everything else that has to agree with it
    # -- the text on a button, the five shades of the chart -- is worked out
    # from it, because asking somebody running a party to also pick a readable
    # foreground is a question about contrast dressed up as one about taste.
    'primary_color': "",
    # Whether the board on the wall says who poured what.
    #
    # On, because a feed of anonymous drinks is barely a feed and announcing
    # the round is most of what the board is for. Off is for a room where that
    # is not wanted -- a venue, a shared space, a party with people who did not
    # choose to be at it -- and it settles the question for everybody at once.
    #
    # The guest's own `hide_on_wall` is the other half and the finer one. This
    # is the bar's answer; that is each person's, and either being no is no.
    'wall_shows_names': True,
    # Tags, and what the bar lets them mean.
    #
    # Off entirely for a machine with no reader, or one whose bar would rather
    # people just pressed the buttons. The reader is opened at startup, so
    # turning this on takes a restart; everything else here is read as it
    # happens.
    'nfc_enabled': True,
    # A tag in the base of a glass, which is what the machine could always do.
    'nfc_glasses': True,
    # A tag on a wrist, which says who somebody is and nothing about what they
    # are drinking out of. Off, because a bar that has not bought wristbands
    # should not be asked which kind of tag it has just seen.
    'nfc_wristbands': False,
    # Whether the dispensers page offers Forward, Reverse and Stop: running a
    # pump by hand, for as long as somebody holds the button.
    #
    # Off, because it is the only thing on that page that pours an amount
    # nobody asked for and nobody counts -- `drew` ignores a hand-run pump,
    # since the machine cannot know how long the button was held -- so a bottle
    # emptied this way leaves a count saying it is full. Everything needed
    # during service is measured instead: a shot, a test dispense, a fill.
    #
    # Worth having for the bar that is one person and a machine they built, and
    # not worth a row of buttons beside the stocking controls in a busy one.
    'manual_pump_control': False,
    # Whether a glass's stated size is the amount a drink may fill it to.
    #
    # Off, and a drink is held to a fraction under it -- see POUR_HEADROOM in
    # view/ws/vessel.py. A shape is entered once, off a measuring jug or off the
    # side of the box, and then stamped onto forty tumblers; a drink poured to
    # the last millilitre of a number arrived at that way goes on the bar. The
    # fraction is what nobody wants to think about while entering a crate.
    #
    # It has never applied to the vessels on the pumps and does not now: a jug
    # is filled to its shape's capacity because that is what somebody does with
    # a jug, and shorting every fill by a tenth would quietly overstate what a
    # pour costs and understate what is left.
    'exact_glass_sizes': False,
    # Whether a screen has to be paired before it may pour, read tags, or see
    # how the night is going. Off, because every machine that upgrades into
    # this already has screens it has never been introduced to, and turning it
    # on for them would be a bar that stops serving.
    #
    # It only ever gates anonymous requests: staff and admins are asked for a
    # password instead, which is the stronger thing. See bartendro/pairing.py.
    'devices_must_be_paired': False,
    # What the machine plays, and when. One option per moment rather than a
    # table: there are a handful of them, they are set once and changed
    # rarely, and a table with five rows in it is a table somebody has to
    # remember exists.
    #
    # Each holds the URL of a clip -- one of the few shipped under /sounds/,
    # or one the bar uploaded under /static/sounds/. Blank is silence, which
    # is a setting rather than a failure: a bar that wants the machine to shut
    # up should be able to say so one moment at a time.
    #
    # The two that start with something are the two the machine used to make
    # unconditionally, so an existing bar hears no change.
    'sound_glass_claimed': "/sounds/chime.mp3",
    # A glass with nobody's name on it: the welcome screen is about to ask who
    # is holding it. Both the glass the machine knows and nobody has claimed,
    # and -- where guests may add their own -- the tag it has never seen.
    #
    # Staff enrolling a crate of tumblers never hear this, because they do it
    # on the scan glassware page and the welcome overlay lives on the menu.
    'sound_glass_unassigned': "",
    # Staff at the glassware page, tapping a tray of them. Confirmation that
    # a tap landed, for somebody whose eyes are on the crate and not the
    # tablet.
    'sound_glass_scanned': "",
    'sound_bac_cutoff': "/sounds/cutoff.mp3",
    'sound_lucky_drink': "",
    'sound_shot': "",
    # A shot of tequila you did not ask for, occasionally, when feeling lucky.
    # Off, because a bar that has not asked for this will not enjoy it.
    'bill_murray': False,
    #: Percent of lucky presses that go this way, when it is on at all.
    'bill_murray_chance': 10,
    'turbo_mode': False,
    # Largest amount of any one ingredient an ordinary drink may pour. This is
    # the everyday sanity check -- a recipe asking for half a litre of gin is
    # a mistake, not an order. Batch pours deliberately bypass it; the hard
    # failsafe in mixer.MAX_DISPENSE still applies to everything.
    'max_ingredient_ml': 120,
    # Whether the settings page offers the tools that are only wanted while
    # setting a machine up or working out what is wrong with one. Off, because
    # every entry on that page is something somebody has to read past to find
    # what they came for, and these are not what anybody came for.
    'show_advanced_tools': False,
    # Email. Where the machine sends from, when the bar has given it
    # somewhere to send. See bartendro/mail.py.
    #
    # The host alone decides whether any of this is on: everything else has a
    # workable default, and asking for four fields before anything can be sent
    # is how a feature gets switched off by accident. Blank is off.
    'smtp_host': "",
    'smtp_port': 587,
    # 'starttls' (587, what almost every provider wants), 'ssl' (implicit TLS
    # on 465) or 'none' for a relay on the local network that offers neither.
    'smtp_security': "starttls",
    # Blank means no login at all, which is that same local relay. Anywhere
    # else it is an address.
    'smtp_username': "",
    # Never handed to the browser, like the wifi passwords: this model is what
    # /ws/options answers with, so a field on it is a secret sent on every
    # settings load. Written through POST /ws/email, which says whether one is
    # set without saying what it is.
    'smtp_password': "",
    # What the machine sends as. Blank falls back to the username, which for
    # most providers is the address they will accept anyway.
    'smtp_from': "",
    # Where a notice about the machine goes -- a bottle running out, which is
    # the thing nobody sees because nobody is standing there. Blank is a bar
    # that would rather not be emailed, which is a setting and not a gap.
    'smtp_notify': "",
    # Network: run our own access point, or join an existing one. See
    # bartendro/network.py -- 'client' is only honoured if wifi_ssid is set.
    'wifi_mode': "ap",
    'wifi_ssid': "",
    'wifi_passwd': "",
    'wifi_hidden': False,
    'ap_ssid': "bartendro",
    'ap_passwd': ""
}


class BadConfigOptionsError(Exception):
    pass


class Options(object):
    '''A simple placeholder for options'''

    def add(self, key, value):
        self.__attr__


def store_options(values):
    """Write settings to the table and to the copy the machine is reading.

    Both halves, always, because they answer different questions and a caller
    that does one is a bug nobody sees: the table is what survives a restart,
    and `app.options` -- built by load_options() at boot -- is what every
    handler actually reads. /ws/display-options answers the customer screen
    from the in-memory copy, so a row written without it means a rename or a
    reorder that the menu only picks up the next time the machine comes up.

    Here rather than inside the settings endpoint because a second writer now
    exists: arranging the menu sets the two dynamic sections' names and
    positions, which are settings rather than rows. Two copies of this loop
    would be two chances to forget the second half, and one of them would
    quietly lose the skip-writes-that-change-nothing rule below.

    Does not commit. The caller does, so this can be part of a larger write
    without leaving half of it behind on a failure.
    """

    in_memory = getattr(app, 'options', None)

    for key, value in values.items():
        # The column is text and load_options() reads a flag back with int(),
        # so a bool is stored as 1/0. Without this the skip below never fires
        # for a flag: the stored form of True is "1", which never matches
        # str(True), and every save of a switch rewrites the row.
        if isinstance(value, bool):
            value = int(value)

        option = Option.query.filter_by(key=key).first()
        if option:
            # Skip writes that change nothing, so a live-updating UI does not
            # churn the card re-saving values that already match.
            if str(option.value) == str(value):
                continue
            option.value = value
        else:
            db.session.add(Option(key, value))
        if in_memory is not None:
            setattr(in_memory, key, value)


def setup_options_table():
    '''Check to make sure the options table is present'''

    if not db.engine.dialect.has_table(db.engine.connect(), "option"):
        log.info("Creating options table")
        option = Option()
        option.__table__.create(db.engine)

    # Try and see if we have a legacy config.py kicking around. If so,
    # import the options and save them in the DB
    try:
        import config
    except ImportError:
        config = None

    # Figure out which, if any options are missing from the options table
    options = db.session.query(Option).all()
    opt_dict = {}
    for o in options:
        opt_dict[o.key] = o.value

    # Now populate missing keys from old config or defaults
    for opt in bartendro_options:
        if not opt in opt_dict:
            log.info("option %s is not in DB." % opt)
            try:
                value = getattr(config, opt)
                log.info("Get option from legacy: %s" % value)
            except AttributeError:
                value = bartendro_options[opt]
                log.info("Get option from defaults: %s" % value)

            log.info("Adding option '%s'" % opt)
            o = Option(opt, value)
            db.session.add(o)

    db.session.commit()

    # This should go someplace else, but not right this second
def load_options():
    '''Load options from the db and make them into a nice an accessible modules'''

    setup_options_table()

    options = Options()
    for o in db.session.query(Option).all():
        if o.key not in bartendro_options:
            # A row this version has no setting for: left behind by a
            # downgrade, or by a setting that has since been removed. It was
            # meant to be ignored, and the `except KeyError: pass` above the
            # setattr did not ignore it -- it fell through still holding the
            # *previous* row's value and filed that under this row's name, and
            # raised UnboundLocalError outright if the very first row was one
            # of these. Skipped properly now. The same mistake in the endpoint
            # that reads these out was fixed separately; this was its twin.
            log.info("Ignoring option '%s', which this version has no setting "
                     "for" % o.key)
            continue

        default = bartendro_options[o.key]
        # bool is a subclass of int, so a flag lands here and comes back as
        # 1/0 -- which is what everything reading app.options has always got.
        # float is not, so it needs a branch of its own and has to come after
        # the int one rather than before it.
        if isinstance(default, int):
            value = int(o.value)
        elif isinstance(default, float):
            value = float(o.value)
        elif isinstance(default, str):
            value = str(o.value)
        else:
            raise BadConfigOptionsError(o.key)

        setattr(options, o.key, value)

    if app.driver.count() == 1:
        setattr(options, "i_am_shotbot", True)
        setattr(options, "use_shotbot_ui", True)
    else:
        setattr(options, "i_am_shotbot", False)

    return options
