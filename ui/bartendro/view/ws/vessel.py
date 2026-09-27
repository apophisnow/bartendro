# -*- coding: utf-8 -*-
"""Vessels: what each one is, and whose hand it is in.

One module for one table. A glass somebody drinks out of and a jug standing on
pump 3 are the same row playing different parts -- see model/vessel.py -- so
entering one, tagging it, shaping it, claiming it and taking it out of
circulation all happen here, whichever it turns out to be. What is *in* a
vessel and which pump it is on are pump.py's, which reads this module.

A tag in the base of a glass is how a guest says who they are. There is no
password in it -- a password prompt at a party is a thing nobody will do -- so
a swipe both identifies somebody and logs this browser in as them. A guest is
authenticated without being authorised, so what that buys is a name on their
pours and nothing else.

A tag on a wrist says the same thing without saying what they are drinking out
of. Staff tap one and then a PIN, because a tag's number is readable by any
phone that gets near it; a guest taps one and is simply in. What a guest's own
PIN guards, if they set one, is their figures and their details rather than the
door -- see stepup.py.

Nothing here knows or cares where a tag came from. A reader wired to the
machine, a phone with WebNFC, and curl all post the same body, which is what
makes the whole flow testable with no hardware at all.
"""

import json
import queue
import re
from time import time

from flask import Response, request, stream_with_context
from flask_login import current_user, login_user
from spectree import Response as Spec
from werkzeug.exceptions import (BadRequest, Conflict, Forbidden,
                                 NotFound, TooManyRequests,
                                 Unauthorized)

from bartendro import app, db, levels, naming
from bartendro import scanner, stepup
from bartendro.auth import (acting_as_admin, device_required, scanner_required,
                            staff_required)
from bartendro.model.dispenser import Dispenser
from bartendro.model.ingredient import Ingredient
from bartendro.model.refill import Refill
from bartendro.model.vessel import (Vessel, GONE, IN_SERVICE,
                                    SERVICE_STATES, WASHING)
from bartendro.model.vessel_type import VesselType
from bartendro.model.tag import Tag
from bartendro.pinlock import pins
from bartendro.model.pour import Pour
from bartendro.model.user import User, ROLE_GUEST
from bartendro.schema import (Ok, Vessel as VesselOut, VesselClaim,
                              VesselDraft, VesselList, PinLogin, BandEnrolment,
                              Tag as TagOut, TagList, ScanRequest, ScanResult,
                              UserAccount, VesselType as VesselTypeOut,
                              VesselTypeDraft, VesselTypeList, ServiceScan,
                              TagReader, TagReaderDevice)
from bartendro.spec import api
from bartendro.view.ws.misc import session_for

#: How long a claim stands without being renewed. A party ends and nobody goes
#: round releasing glasses, so a claim has to expire on its own -- otherwise
#: the first person to pick up glass 7 next week is served as last week's Karl.
#: Generous, because the cost of it being too short is somebody re-entering
#: their name, and the cost of being too long is a drink logged to a stranger.
CLAIM_SECONDS = 12 * 3600

#: Readers disagree about case and separators for the same tag. "04:A2:24:B1",
#: "04a224b1" and "04-A2-24-B1" are one glass.
_SEPARATORS = re.compile(r'[^0-9A-Za-z]')


def normalise(uid):
    return _SEPARATORS.sub('', uid or '').upper()


def _held_by(glass, now=None):
    """Who is holding this glass, or None if nobody is any more."""
    if not glass.user_id:
        return None
    now = int(time()) if now is None else now
    if now - (glass.claimed_at or 0) > CLAIM_SECONDS:
        return None
    return db.session.get(User, glass.user_id)


def held_glass(user, now=None):
    """The glass this person is holding, or None if they are holding none.

    The other direction from `_held_by`, under the same staleness rule: a
    claim older than CLAIM_SECONDS belongs to nobody, because a party ends and
    nobody goes round releasing glasses.

    Newest claim first. Somebody who picked up a second glass is drinking out
    of that one, and the machine should be measuring against what is in their
    hand rather than against whatever they put down an hour ago -- which is
    also the glass a pour should be stamped with.

    There was a second one of these, `in_hand`, answering the same question for
    the pour log while this one answered it for the overfill check. It filtered
    no service state and did the staleness test in Python rather than in SQL,
    so the two could disagree about a glass in the sink -- and the only reason
    they never did is that taking a glass out of circulation clears its claim.
    Two answers to one question is one too many whether or not they agree.

    Takes whoever is logged in rather than an id, so an anonymous browser is a
    person holding no glass instead of something the caller has to check for.
    """
    if user is None or not getattr(user, 'id', None):
        return None
    now = int(time()) if now is None else now
    return (db.session.query(Vessel)
            .filter(Vessel.user_id == user.id,
                    Vessel.service == IN_SERVICE,
                    Vessel.claimed_at > now - CLAIM_SECONDS)
            .order_by(Vessel.claimed_at.desc())
            .first())


def _nfc(setting, default=True):
    """One of the bar's tag settings, tolerating options not being loaded.

    Same reason the pour path does: a startup failure should show as the
    startup error it is, not as a reader that has quietly stopped working.
    """
    return bool(getattr(getattr(app, 'options', None), setting, default))


def _refuse_if_tags_are_off():
    if not _nfc('nfc_enabled'):
        raise Forbidden("This machine is not reading tags")


def kinds_allowed():
    """The kinds of tag this bar has switched on, in the order they are asked.

    What an unknown tag is taken to be follows from this and nothing else:
    with one kind on there is nothing to ask, and with both the guest is the
    only one who can say which they are holding.
    """
    kinds = []
    if _nfc('nfc_glasses'):
        # The kind is "vessel" and the switch is `nfc_glasses`, which is a
        # seam worth leaving alone: the option is a row in the database and a
        # key the browser reads, and renaming it would be a migration for a
        # word nobody sees. What a guest is offered still reads "A glass".
        kinds.append('vessel')
    if _nfc('nfc_wristbands', default=False):
        kinds.append('band')
    return kinds


def tag_for(uid):
    """Whatever that number means to this bar: a glass, a band, or nothing.

    Retired tags do not answer. A band cut off at the end of a night is not a
    way back in, and a sticker peeled off a broken glass is not a glass.
    """
    return (db.session.query(Tag)
            .filter(Tag.uid == uid, Tag.retired == False)  # noqa: E712
            .first())


def glass_with_tag(uid, in_service_only=False):
    """The glass that tag is stuck to, or None. A band is not a glass."""
    tag = tag_for(uid)
    if tag is None or tag.vessel_id is None:
        return None
    glass = db.session.get(Vessel, tag.vessel_id)
    if in_service_only and glass is not None and glass.service != IN_SERVICE:
        return None
    return glass


#: How much of a glass a drink may fill, where the bar has not said its shapes
#: are exact.
#:
#: A shape is measured once -- off a jug, or off the side of the box -- and
#: then stamped onto forty tumblers, so the number is a good description of the
#: glass and a poor description of any particular one of them. A drink poured
#: to the last millilitre of a number arrived at that way goes on the bar, and
#: the part that lands in the glass is not the drink anybody chose.
#:
#: A tenth, because it is enough to cover the difference between a shape and
#: the glass in somebody's hand and small enough that nobody re-enters their
#: glassware to get a drink out of it. Somebody who did measure exactly turns
#: `exact_glass_sizes` on and gets the number they typed.
POUR_HEADROOM = 0.9


def pour_ceiling(capacity_ml):
    """The most a drink may be, given a glass that holds this much.

    Only ever about a glass somebody is drinking out of. The vessels on the
    pumps are filled to their capacity exactly -- that is what filling a jug
    is -- and shorting every fill by a tenth here would quietly overstate what
    a pour costs and understate what is left. See `_fill_up` in container.py.

    0 in, 0 out: a glass nobody has measured, and nobody holding one, are both
    the ceiling this machine has always had, which is none.
    """
    capacity = int(capacity_ml or 0)
    if capacity <= 0:
        return 0
    if bool(getattr(getattr(app, 'options', None), 'exact_glass_sizes', False)):
        return capacity
    # Floored, so the answer is under the glass rather than a millilitre over.
    return int(capacity * POUR_HEADROOM)


def on_a_pump(vessel_id):
    """The pump this vessel is standing on, or None.

    What makes a vessel a bottle rather than a glass, asked rather than stored
    -- see model/vessel.py. Every caller that wants to know "is this a glass
    somebody could pick up" is really asking this.
    """
    if not vessel_id:
        return None
    return (db.session.query(Dispenser)
            .filter(Dispenser.vessel_id == vessel_id).first())


def standing_on_a_pump():
    """The same question asked of every row at once, as a clause.

    Which is also where the two pages that draw out of this table divide. One
    table holds the lot -- see model/vessel.py -- so the glassware page and the
    dispensers page each have to say which half they mean, and a tagged
    tumbler listed beside the pumps is a row nobody standing there can act on.

    A pump pointing at it is the whole of the rule here, and no longer the
    whole of the division: see `holds_something` below, which is the second
    half. This clause on its own is still what "on a pump" means, and the
    counts on the glassware page still use it for exactly that.
    """
    return Vessel.id.in_(db.session.query(Dispenser.vessel_id)
                         .filter(Dispenser.vessel_id.isnot(None)))


def holds_something():
    """The other half of the division between the two pages.

    This used to be "a pump points at it" and nothing else, on the argument
    that a jug lifted off pump 3 is a jug in the sink and the bar is not
    pouring out of it -- one rule rather than two, and about where a thing is
    standing rather than about its history.

    What that missed is that a jug off a pump is *still full of orange juice*,
    and the page it went back to has nothing to say about juice. Two litres of
    stock would disappear from the only screen that counts stock the moment
    somebody lifted it, and reappear among the tumblers where the one useful
    question about it -- how much is in it -- is not asked. Worse, there was no
    way to put it down: retiring was the only way off a pump, and that throws
    it away.

    So the rule is what a vessel *is*, which a vessel answers itself: something
    with an ingredient in it belongs to the pumps, on one or beside one, and
    something without is glassware. Still one rule, and still read the same way
    from both pages -- it is just the vessel that is asked rather than the
    furniture.
    """
    return Vessel.ingredient_id.isnot(None)


def _refuse_a_taken_tag(uid, glass=None):
    """A uid means one thing. Say which, so the message is worth reading."""
    taken = tag_for(uid)
    if taken is None or (glass is not None and taken.vessel_id == glass.id):
        return
    if taken.is_band:
        raise Conflict("That tag is somebody's wristband")
    if on_a_pump(taken.vessel_id):
        raise Conflict("That tag is on a bottle")
    raise Conflict("That tag is already on a glass")


def _set_service(glass, state):
    """Move a glass on or off the shelf.

    Nobody is holding a glass that has left circulation, so the claim goes
    with it -- otherwise a glass put in the sink stays logged in as whoever
    had it, and the next tap says hello to them.
    """
    if state not in SERVICE_STATES:
        raise BadRequest("A glass is %s" % ", ".join(SERVICE_STATES))
    glass.service = state
    if state != IN_SERVICE:
        glass.user_id = None
        glass.claimed_at = 0


def _user_out(user):
    return UserAccount(
        id=user.id, name=user.name or '', role=user.role or ROLE_GUEST,
        has_password=user.has_password, has_pin=user.has_pin,
        email=user.email or '',
        phone=user.phone or '', weight_lb=user.weight_lb or 0,
        sex=user.sex if user.sex in ('male', 'female') else '',
        photo=user.photo or '',
        created_at=user.created_at or 0, last_seen=user.last_seen or 0)


def _tag_out(tag):
    """One tag, and the one thing it stands for."""
    glass = db.session.get(Vessel, tag.vessel_id) if tag.vessel_id else None
    who = db.session.get(User, tag.user_id) if tag.user_id else None
    return TagOut(
        id=tag.id,
        uid=tag.uid or '',
        kind='band' if tag.is_band else 'vessel',
        vessel_id=tag.vessel_id or 0,
        vessel_label=(glass.label or '') if glass else '',
        user_id=tag.user_id or 0,
        user_name=(who.name or '') if who else '',
        retired=bool(tag.retired),
        created_at=tag.created_at or 0,
    )


def _last_drinks(glass_ids=None):
    """The last drink poured into each glass, by glass id.

    One query for the whole shelf rather than one per row: the glasses page
    draws every glass the bar owns, and a lookup each would be a query per
    line of the list.
    """
    newest = (db.session.query(Pour.vessel_id,
                               db.func.max(Pour.time).label('at'))
              .filter(Pour.vessel_id.isnot(None)))
    if glass_ids is not None:
        newest = newest.filter(Pour.vessel_id.in_(glass_ids))
    newest = newest.group_by(Pour.vessel_id).subquery()

    rows = (db.session.query(Pour.vessel_id, Pour.drink_name)
            .join(newest, db.and_(Pour.vessel_id == newest.c.vessel_id,
                                  Pour.time == newest.c.at))
            .all())
    return {vessel_id: name or '' for vessel_id, name in rows}


def _on_which_pump(vessel_ids):
    """Which pump each of those vessels is standing on, in one query."""
    if not vessel_ids:
        return {}
    rows = (db.session.query(Dispenser.vessel_id, Dispenser.id)
            .filter(Dispenser.vessel_id.in_(vessel_ids)).all())
    return {vessel_id: pump for vessel_id, pump in rows}


def _last_filled(vessel_ids):
    """When each of those was last filled up, by vessel id.

    One query for the whole list rather than one per row, the way the last
    drinks above are read: a bar with thirty vessels would otherwise be a
    query a line.
    """
    if not vessel_ids:
        return {}
    rows = (db.session.query(Refill.vessel_id,
                             db.func.max(Refill.at).label('at'))
            .filter(Refill.vessel_id.in_(vessel_ids),
                    # When something went in, which is not the same as when
                    # somebody pressed the button. Nothing writes a fill of
                    # nothing any more, but the rows one used to write are
                    # still there, and a vessel that reads "filled just now"
                    # with nothing in it is the sentence this was all about.
                    Refill.volume_ml > 0)
            .group_by(Refill.vessel_id).all())
    return {vessel_id: at or 0 for vessel_id, at in rows}


def _out(vessel, last_drinks=None, pumps=None, filled=None):
    """One vessel, with everything the machine knows about it.

    There were two of these, one per page, and they answered different subsets
    of the same row -- so a jug on the shelf could be described by whichever
    file happened to be doing the describing and come out looking like a
    tumbler. One shape, one function; see `Vessel` in schema.py.

    The three lookups are passed in where a caller has a list, because each is
    one query for the whole page and fifteen queries otherwise. On its own it
    does them for the single row, which is what every write path wants.
    """
    if last_drinks is None:
        last_drinks = _last_drinks([vessel.id]) if vessel.id else {}
    if pumps is None:
        pumps = _on_which_pump([vessel.id]) if vessel.id else {}
    if filled is None:
        filled = _last_filled([vessel.id]) if vessel.id else {}
    holder = _held_by(vessel)
    ingredient = (db.session.get(Ingredient, vessel.ingredient_id)
                  if vessel.ingredient_id else None)
    low_at, out_at = levels.thresholds(vessel)
    return VesselOut(
        id=vessel.id,
        nfc_uid=vessel.nfc_uid or '',
        label=vessel.label or '',
        type_id=vessel.type_id or 0,
        type_name=(vessel.type.name if vessel.type else ''),
        capacity_ml=vessel.capacity_ml,
        created_at=vessel.created_at or 0,

        service=vessel.service or IN_SERVICE,
        held_by=_user_out(holder) if holder else None,
        # Zeroed along with the holder, so a screen never shows a time for a
        # claim that has quietly lapsed.
        claimed_at=vessel.claimed_at or 0 if holder else 0,
        # Only while somebody is holding it. What was last poured into a glass
        # is how staff tell one tumbler on a tray from another -- and a glass
        # back on the shelf is not on a tray, it is stock. Leaving it there
        # meant the whole shelf was captioned with drinks nobody was drinking,
        # and half of them belonged to last week. Goes when the claim does,
        # whether it was released or simply lapsed.
        last_drink=last_drinks.get(vessel.id, '') if holder else '',

        dispenser_id=pumps.get(vessel.id, 0),
        ingredient_id=vessel.ingredient_id or 0,
        ingredient_name=naming.full(ingredient.name) if ingredient else '',
        remaining_ml=vessel.remaining_ml or 0,
        filled_ml=vessel.filled_ml or 0,
        cost=vessel.cost or 0,
        filled_at=filled.get(vessel.id, 0),
        low_ml=vessel.low_ml or 0,
        out_ml=vessel.out_ml or 0,
        # What the machine will actually do with this vessel, worked out in the
        # one place that knows the house rules.
        low_at_ml=low_at,
        out_at_ml=out_at,
    )


def vessel_out(vessel):
    """The public shape of one vessel, for the screens outside this file."""
    return _out(vessel)


def on_each_pump(dispensers):
    """The vessel standing on each of those pumps, by dispenser id.

    For the dispensers listing, which draws every pump the machine has: a
    lookup per row would be fifteen queries to answer one question, and the
    usual answer is that there are no vessels at all.
    """
    wanted = {d.vessel_id: d.id for d in dispensers if d.vessel_id}
    if not wanted:
        return {}
    rows = db.session.query(Vessel).filter(Vessel.id.in_(wanted)).all()
    ids = list(wanted)
    pumps = {row.id: wanted[row.id] for row in rows}
    filled = _last_filled(ids)
    drinks = _last_drinks(ids)
    return {wanted[row.id]: _out(row, drinks, pumps, filled) for row in rows}


# --- swiping ----------------------------------------------------------------

def _band_scan(tag, uid):
    """A wristband was read. Log its wearer in, or ask them to prove it.

    A guest is authenticated without being authorised -- the worst a wrong one
    costs is a drink attributed to the wrong person -- so a band is enough.
    Staff are a different proposition: the number on a tag is readable by any
    phone that gets near it, so it is a username and the PIN is the password.

    Somebody with the role and no PIN set is not reachable this way at all.
    Owning a band must not make an account easier to get into than it was.
    """
    wearer = db.session.get(User, tag.user_id)
    if wearer is None:
        return ScanResult(status='unknown', nfc_uid=uid, kinds=kinds_allowed(),
                          session=session_for())

    if wearer.is_staff:
        if not wearer.has_pin:
            raise Forbidden("%s logs in with a password" % wearer.name)
        return ScanResult(status='needs_pin', nfc_uid=uid,
                          person=_user_out(wearer), session=session_for())

    wearer.last_seen = int(time())
    login_user(wearer)
    db.session.commit()
    return ScanResult(status='person', nfc_uid=uid,
                      person=_user_out(wearer), session=session_for())


@app.route('/ws/scan', methods=['POST'])
@device_required(control=True)
@api.validate(json=ScanRequest, resp=Spec(HTTP_200=ScanResult))
def ws_scan():
    """A tag was read. Say what that means, and log in if it means somebody.

    Deliberately open: the screen a guest walks up to is not logged into
    anything, and swiping is how that stops being true.

    A glass out of circulation reads as unknown. It is not a glass in
    service, and saying
    so in a fourth status would give the welcome screen a case it cannot act
    on.
    """
    _refuse_if_tags_are_off()

    uid = normalise(request.context.json.nfc_uid)
    if not uid:
        raise BadRequest("That scan carried no tag")

    tag = tag_for(uid)

    # A band says who somebody is and nothing about what they are drinking out
    # of, so it is a different answer rather than a kind of glass.
    if tag is not None and tag.is_band:
        return _band_scan(tag, uid)

    # A bottle is nobody. Said plainly rather than left to fall through as an
    # unknown tag, which is what a guest at the menu would otherwise be invited
    # to enter as a glass. Stocking the machine happens on the dispensers page,
    # where somebody knows which pump they are standing at.
    #
    # On a pump *or* holding something, which is the same rule the two pages
    # divide on -- see `holds_something`. This asked only about the pump, so a
    # jug of orange juice lifted off pump 3 stopped being a bottle the moment
    # it was set down: the reader called it an unclaimed glass, and swiping it
    # at the menu offered to hand somebody two litres of juice to drink out of.
    vessel = (db.session.get(Vessel, tag.vessel_id)
              if tag is not None and tag.vessel_id else None)
    if vessel is not None and (on_a_pump(vessel.id) or vessel.ingredient_id):
        return ScanResult(status='bottle', nfc_uid=uid,
                          vessel=vessel_out(vessel),
                          session=session_for())

    glass = glass_with_tag(uid, in_service_only=True)
    if glass is None:
        return ScanResult(status='unknown', nfc_uid=uid, kinds=kinds_allowed(),
                          session=session_for())

    holder = _held_by(glass)
    if holder is None:
        return ScanResult(status='unclaimed', nfc_uid=uid, vessel=_out(glass),
                          session=session_for())

    # Swiping again is how a claim stays fresh, so a glass in use all evening
    # does not lapse in the middle of it.
    now = int(time())
    glass.claimed_at = now
    holder.last_seen = now
    login_user(holder)
    db.session.commit()

    return ScanResult(status='claimed', nfc_uid=uid, vessel=_out(glass),
                      session=session_for())


def _person_named(name):
    """The guest with that name, made if nobody has used it.

    One name is one person: a regular coming back claims the row they already
    have rather than collecting a second one, which is what makes their
    evening add up.
    """
    name = (name or '').strip()
    if not name:
        raise BadRequest("We need a name to put on it")

    user = (db.session.query(User)
            .filter(db.func.lower(User.name) == name.lower()).first())
    if user is None:
        user = User(name, ROLE_GUEST, int(time()))
        db.session.add(user)
    return user


def _fill_in(user, claim):
    """Whatever they actually told the form, and nothing they did not.

    Each written only when something was given. A regular coming back is
    claiming their existing row, and a field the bar has since stopped asking
    must not wipe what they told it last time.

    Somebody who has set a PIN or a password is the exception, and gets nothing
    written at all. This path is unauthenticated -- a name is the whole of what
    it asks for -- so anybody who knows that name could otherwise edit the
    account those exist to protect, and `set_pin` below would hand it over
    outright.

    Both, because they are the same promise made twice. A PIN is what a guest
    sets so that the glass in somebody else's hand is not them; a password is
    how staff log in and how a guest used to get their name back. Either one
    means this row is somebody's rather than anybody's.

    Tapping and pouring as them is still open, deliberately: a glass is a
    bearer token and the worst it costs is a drink attributed wrongly. Changing
    who they are is a different thing.
    """
    if user.has_password or user.has_pin:
        user.last_seen = int(time())
        return

    if claim.photo:
        user.photo = claim.photo
    if claim.email:
        user.email = claim.email.strip()
    if claim.phone:
        user.phone = claim.phone.strip()
    if claim.weight_lb and claim.weight_lb > 0:
        user.weight_lb = float(claim.weight_lb)
    if claim.sex in ('male', 'female'):
        user.sex = claim.sex
    if claim.pin:
        user.set_pin(claim.pin)
    user.last_seen = int(time())


def _claim_band(uid, claim):
    """A wristband, claimed by whoever is wearing it.

    The same act as claiming a glass -- "this tag is mine, and here is my
    name" -- with nothing to put the name on but the band itself. Staff and
    admins are refused for the reason they always were: a tag must not be a
    way around a password, and the PIN path is how one becomes a way in.
    """
    user = _person_named(claim.name)
    if user.is_staff:
        raise Conflict("%s logs in with a password" % user.name)

    _fill_in(user, claim)
    db.session.flush()
    db.session.add(Tag(uid, user_id=user.id, created_at=int(time())))
    login_user(user)
    db.session.commit()
    return ScanResult(status='person', nfc_uid=uid,
                      person=_user_out(user), session=session_for())


@app.route('/ws/session/pin', methods=['POST'])
@api.validate(json=PinLogin, resp=Spec(HTTP_200=ScanResult))
def ws_pin():
    """Prove a PIN. Two things want that, and they are the same act.

    With a tag, it finishes what tapping a staff wristband started: the band
    said who, and a tag's number is readable by any phone that gets near it, so
    the PIN is the part that proves it. Deliberately open, like the password
    login beside it -- the screen somebody walks up to is not logged into
    anything, which is the point.

    Without one, it is somebody already logged in reaching for their own
    blood-alcohol estimate or their own details. A guest's PIN is a step-up
    rather than a login: tapping never asks for one, because a keypad between
    somebody and a drink would undo what a tag is for. See stepup.py.

    Slowed rather than counted, and per person rather than per browser -- see
    pinlock.py. Four digits is ten thousand guesses, and a band or a glass left
    on the bar is unlimited attempts at it.
    """
    body = request.context.json
    uid = normalise(body.nfc_uid)

    if uid:
        _refuse_if_tags_are_off()
        tag = tag_for(uid)
        if tag is None or not tag.is_band:
            raise BadRequest("That is not a wristband this bar knows")
        wearer = db.session.get(User, tag.user_id)
        if wearer is None:
            raise BadRequest("That band belongs to nobody")
    else:
        # The person already here, proving they are who the glass says.
        if not current_user.is_authenticated:
            raise Unauthorized("Nobody is logged in")
        # The real row rather than the proxy: login_user below re-resolves
        # what it is handed, and handing it the proxy makes that a loop.
        wearer = current_user._get_current_object()
        if not wearer.has_pin:
            raise BadRequest("%s has no PIN set" % wearer.name)

    now = int(time())
    waiting = pins.blocked_for(wearer.id, now)
    if waiting:
        raise TooManyRequests(
            "Too many wrong PINs. Try again in %d seconds." % waiting)

    if not wearer.check_pin(body.pin):
        wait = pins.failed(wearer.id, now)
        if wait:
            raise TooManyRequests(
                "Too many wrong PINs. Try again in %d seconds." % wait)
        raise Unauthorized("That is not the PIN")

    pins.passed(wearer.id)
    wearer.last_seen = now
    login_user(wearer)
    stepup.remember(wearer)
    db.session.commit()
    return ScanResult(status='person', nfc_uid=uid,
                      person=_user_out(wearer), session=session_for())


@app.route('/ws/vessels/claim', methods=['POST'])
@api.validate(json=VesselClaim, resp=Spec(HTTP_200=ScanResult))
def ws_glass_claim():
    """Put somebody's name on the glass they are holding, and log them in.

    Keyed by the tag rather than by a row id, because the tag is what the
    caller has: it came off the glass a moment ago, and a guest claims the
    glass in their hand rather than a number they looked up.

    A tag the machine has never seen becomes a glass, so somebody can pick one
    up and start drinking without finding a member of staff first. A bar that
    wants its glasses accounted for turns `guests_may_add_glasses` off, and an
    unknown tag is then a message instead.

    A name that is already known claims it for that person, which is how a
    regular gets their evening back rather than a second account. A name nobody
    has used makes a guest.

    Claiming a glass somebody else is holding replaces them: the welcome screen
    has an "I'm somebody else" path, and the glass in your hand is better
    evidence than a claim from two hours ago.
    """
    claim = request.context.json

    uid = normalise(claim.nfc_uid)
    if not uid:
        raise BadRequest("That scan carried no tag")

    # What the tag is. Asked of the guest only when the bar has both kinds on
    # and the machine has never seen this one; with one kind there is nothing
    # to ask, and the screen sends what the bar allows.
    allowed = kinds_allowed()
    if claim.kind in allowed:
        kind = claim.kind
    else:
        kind = allowed[0] if allowed else ''
    if not kind:
        raise Forbidden("This machine is not taking new tags")

    existing = tag_for(uid)
    if existing is not None and existing.is_band:
        raise Conflict("That tag is somebody's wristband")
    # And a vessel standing on a pump is not something to pick up. This is the
    # one guard the merged table needs: without it a guest taps the jug on
    # pump 5, becomes its holder, and every drink they pour is measured against
    # a four-litre reservoir. On a pump, in a hand, or on the shelf -- never
    # two of those.
    if existing is not None and on_a_pump(existing.vessel_id):
        raise Conflict("That tag is on a bottle")

    if kind == 'band':
        return _claim_band(uid, claim)

    glass = glass_with_tag(uid)
    if glass is None:
        # Tolerates options not being loaded, as the pour path does: a
        # startup failure should show as the startup error it is, not as a
        # glass that cannot be claimed.
        settings = getattr(app, 'options', None)
        if not getattr(settings, 'guests_may_add_glasses', True):
            raise Forbidden("Somebody behind the bar needs to add that glass")
        # Unlabelled and of no stated size: a guest knows neither, and a glass
        # somebody is drinking out of is worth more than a tidy row. The
        # glasses page is where it gets a label.
        glass = Vessel(uid, '', 0, int(time()))
        db.session.add(glass)
        db.session.flush()
    elif glass.service != IN_SERVICE:
        raise BadRequest("That glass is out of circulation")

    user = _person_named(claim.name)
    if user.is_staff:
        # Staff and admins log in with a password. Letting a tag claim one
        # would make it a way around that.
        raise Conflict("%s logs in with a password" % user.name)
    _fill_in(user, claim)
    now = int(time())

    db.session.flush()
    glass.user_id = user.id
    glass.claimed_at = now
    login_user(user)
    db.session.commit()

    return ScanResult(status='claimed', nfc_uid=glass.nfc_uid or '',
                      vessel=_out(glass), session=session_for())


@app.route('/ws/vessels/<int:vessel_id>/claim', methods=['DELETE'])
@api.validate(resp=Spec(HTTP_200=ScanResult))
def ws_glass_release(vessel_id):
    """Put a glass down. Anyone may: the worst it costs is a name re-entered."""
    glass = db.session.get(Vessel, vessel_id)
    if glass is None:
        raise NotFound("No such glass: %d" % vessel_id)

    glass.user_id = None
    glass.claimed_at = 0
    db.session.commit()
    return ScanResult(status='unclaimed', nfc_uid=glass.nfc_uid or '',
                      vessel=_out(glass), session=session_for())


@app.route('/ws/vessels/release', methods=['POST'])
@staff_required
@api.validate(resp=Spec(HTTP_200=Ok))
def ws_glasses_release_all():
    """Everything back on the shelf. What closing time looks like."""
    (db.session.query(Vessel).filter(Vessel.user_id != None)  # noqa: E711
     .update({'user_id': None, 'claimed_at': 0}, synchronize_session=False))
    db.session.commit()
    return Ok()


#: How often to send a comment down an idle stream. Long enough not to be
#: chatter, short enough to stay under the proxy's read timeout and to notice
#: a browser that has gone away.
HEARTBEAT_SECONDS = 20


@app.route('/ws/scans')
@device_required(control=True)
def ws_scan_stream():
    """Tags, as the reader on the machine reads them.

    The reader is a keyboard plugged into the Pi; the screen that cares is a
    browser somewhere else. This is the wire between them, and it carries the
    tag and nothing else -- what a tag means is still POST /ws/scan's job, so
    a typed-in tag and a read one go down exactly the same path.

    Server-sent events rather than a websocket: the traffic is one-way and
    occasional, EventSource reconnects on its own, and nothing in the stack
    has to learn a protocol upgrade.

    Deliberately open, like the scan itself -- the screen a guest walks up to
    is not logged into anything.

    Every scan says where it came from, and staff scans go only to staff. A
    phone entering a crate of glasses is not a guest arriving, and a counter
    tablet sent one would open a welcome for a glass nobody is holding -- or,
    worse, log somebody in on the strength of a band being set up in the back.
    Filtered here rather than left to the page, because a screen that is never
    sent a scan cannot act on it whatever its code says.
    """

    hears_staff = (app.config.get('LOGIN_DISABLED')
                   or (current_user.is_authenticated and current_user.is_staff))
    listener = scanner.hub.subscribe()

    @stream_with_context
    def stream():
        try:
            # Said up front so a browser knows it is connected before anybody
            # has waved a glass at anything.
            yield "event: ready\ndata: {}\n\n"
            while True:
                try:
                    tag, source = listener.get(timeout=HEARTBEAT_SECONDS)
                except queue.Empty:
                    # A comment. Keeps the connection open, and is how a write
                    # to a browser that has gone away finally fails.
                    yield ": .\n\n"
                    continue
                if source != scanner.SOURCE_READER and not hears_staff:
                    continue
                yield "event: scan\ndata: %s\n\n" % json.dumps(
                    {"nfc_uid": normalise(tag), "source": source, "at": int(time())})
        finally:
            scanner.hub.unsubscribe(listener)

    return Response(stream(), mimetype='text/event-stream', headers={
        'Cache-Control': 'no-cache',
        # Caddy flushes this stream as it is written, both because the
        # content type says event-stream and because the Caddyfile says so.
        # This header means nothing to it and everything to nginx, which
        # would otherwise hold each scan until a buffer filled -- that is,
        # until the party ended. Kept for whatever ends up in front.
        'X-Accel-Buffering': 'no',
    })


@app.route('/ws/scans', methods=['POST'])
@scanner_required
@api.validate(json=ScanRequest, resp=Spec(HTTP_200=Ok))
def ws_scan_post():
    """A tag read somewhere other than the machine's own reader.

    A phone paired as a scanner, or staff reading with the phone in their
    hand. It publishes into the same hub the reader publishes into, so the
    stream and the glassware page are the real path rather than an imitation
    of it -- but always as staff's, never as the reader's. Only the reader
    plugged into the machine is somebody arriving at the bar; see
    ws_scan_stream for who is sent which.

    Not open. Reading a tag is something you do by holding a glass against the
    machine; inventing one is not, and an open endpoint that puts arbitrary
    tags in front of staff is a nuisance waiting to happen.

    An administrator may say a tap is the reader's, which is how a bench with
    no reader stands in for a guest arriving (scripts/tap.sh). Nobody else may:
    that is the one claim that logs somebody in at the counter, and a scanner
    making it would be a phone that can be anybody.
    """
    body = request.context.json
    uid = normalise(body.nfc_uid)
    if not uid:
        raise BadRequest("That scan carried no tag")

    source = scanner.SOURCE_STAFF
    if body.source == scanner.SOURCE_READER:
        if not acting_as_admin():
            raise Forbidden("Only an administrator can stand in for the reader")
        source = scanner.SOURCE_READER

    scanner.hub.publish(uid, source)
    return Ok()




# --- the glasses themselves -------------------------------------------------

@app.route('/ws/vessels')
@staff_required
@api.validate(resp=Spec(HTTP_200=VesselList))
def ws_vessels_list():
    """The vessels this screen is about, chosen by `?scope=`.

    One listing for one table, where there were two that each filtered the
    other's rows out. A jug lifted off pump 3 fell between them: it holds two
    litres of orange juice, so the glassware page excluded it, and it is on no
    pump, so the dispensers page did too.

      glassware  what somebody drinks out of: on no pump and holding nothing.
      pump       standing on a pump, which is what the dispensers page draws.
      shelf      off a pump and still holding something.
      all        the pumps and the shelf together.

    `pump` is the default, which is what this answered before it had scopes.

    `holds_something` is what splits glassware from the rest. A vessel with an
    ingredient in it belongs to the pumps whether or not it is on one; a vessel
    without is glassware. One rule, read from either side.
    """
    scope = (request.args.get('scope') or 'pump').lower()
    if scope not in ('glassware', 'pump', 'shelf', 'all'):
        raise BadRequest("scope is one of glassware, pump, shelf, all")

    if scope == 'glassware':
        # Every service state, because the glassware page draws the sink and
        # the broken ones too, and sorted by it so they group.
        rows = (db.session.query(Vessel)
                .filter(db.not_(standing_on_a_pump()),
                        db.not_(holds_something()))
                .order_by(Vessel.service, Vessel.label, Vessel.id).all())
    else:
        where = [Vessel.service != GONE]
        if scope == 'pump':
            where.append(standing_on_a_pump())
        elif scope == 'shelf':
            where.append(db.not_(standing_on_a_pump()))
            where.append(holds_something())
        else:
            where.append(db.or_(standing_on_a_pump(), holds_something()))
        rows = (db.session.query(Vessel).filter(*where)
                .order_by(Vessel.label, Vessel.id).all())

    # Three queries for the whole page rather than three per row, which is
    # what makes passing them in worth the argument list. Hoisted out of the
    # comprehension deliberately: inside it they run once per vessel.
    ids = [row.id for row in rows]
    drinks, pumps, filled = _last_drinks(ids), _on_which_pump(ids), _last_filled(ids)
    return VesselList(vessels=[_out(row, drinks, pumps, filled) for row in rows])


@app.route('/ws/vessels', methods=['POST'])
@staff_required
@api.validate(json=VesselDraft, resp=Spec(HTTP_200=VesselList))
def ws_vessel_create():
    """Enter a vessel: a glass off a phone, or a bottle onto the shelf.

    One verb, because it is one table. A tumbler is entered with a shape and a
    size; a bottle is entered with what is in it as well, and then stands on
    the shelf until somebody puts it on a pump. Neither is a different act.

    **A tag is no longer required.** It was, on the argument that an untagged
    vessel's identity is the pump it stands on -- so off a pump it was a row
    nobody could point at. That stopped being true when a bottle taken off a
    pump started going to the shelf instead of being retired: the shelf holds
    untagged bottles now, and a bar with no reader has nowhere else to enter
    the case of vodka it just bought.

    `count` is what that case wants. Six identical bottles is six rows, made
    in one transaction, because six is what is standing in the cupboard and a
    single row with a number in it is a different model -- one that cannot say
    that two of the six are half empty and one is on pump 4.

    A tag with a count above one is refused. A tag names *one* bottle; a
    second bottle carrying it is not a second bottle, and the unique index on
    a live tag would refuse the write anyway, a few rows in and half done.
    """
    # Imported here rather than at the top: pump.py imports this module, and
    # at module level the two would order each other. Same arrangement as the
    # save and the delete below.
    from bartendro.view.ws.pump import _fill_up

    draft = request.context.json

    uid = normalise(draft.nfc_uid)
    if uid:
        if draft.count > 1:
            raise BadRequest(
                "A tag is on one bottle. Enter that one on its own, or leave "
                "the tag off to enter %d." % draft.count)
        _refuse_a_taken_tag(uid)

    if draft.ingredient_id and db.session.get(
            Ingredient, draft.ingredient_id) is None:
        raise BadRequest("No such ingredient")

    # A shape says how big one is, so a crate of tumblers is "rocks" once and
    # then forty taps. Stamped on rather than looked up later: see the model.
    kind = db.session.get(VesselType, draft.type_id) if draft.type_id else None
    if draft.type_id and kind is None:
        raise BadRequest("No such glass type")
    # Null rather than 0 where neither says, which is the distinction the
    # column now carries. An explicit size wins; a shape fills in for one that
    # did not say; nothing said leaves it unmeasured.
    capacity = draft.capacity_ml or (kind.capacity_ml if kind else None)

    now = int(time())
    made = []
    for _ in range(draft.count):
        glass = Vessel(uid, draft.label.strip(), capacity, now,
                       type_id=kind.id if kind else None,
                       # What is in it, for one entered as a bottle rather than
                       # as something to drink out of. Null for a tumbler,
                       # which is every vessel this endpoint used to make.
                       ingredient_id=draft.ingredient_id or None,
                       # Stamped on with the capacity, and for the same reason:
                       # they are facts about the shape, and a vessel keeps its
                       # own copy so re-measuring a shape later resizes nothing
                       # already entered. Only read once it is on a pump.
                       low_ml=(kind.low_ml if kind else 0),
                       out_ml=(kind.out_ml if kind else 0))
        # `Vessel.__init__` builds a tag unconditionally, and a second one
        # carrying the empty string collides with the first on
        # `tag_uid_live_undx`. Dropped rather than never made, for the reason
        # `_untagged` in pump.py gives at length: the row is unflushed and
        # reachable only through the relationship, so clearing it leaves
        # nothing behind, and the alternative is a second constructor that
        # every column added to a vessel has to be remembered in.
        if not uid:
            glass.tag = None
        db.session.add(glass)
        made.append(glass)

    # After the rows exist, because a fill writes a Refill pointing at one.
    # In the same transaction as the rows themselves: half a case entered, at
    # a price, is worse than none of it.
    if draft.fill:
        db.session.flush()
        for glass in made:
            _fill_up(glass, None, now)

    db.session.commit()
    return VesselList(vessels=[_out(row) for row in made])


@app.route('/ws/vessels/<int:vessel_id>', methods=['POST'])
@staff_required
@api.validate(json=VesselDraft, resp=Spec(HTTP_200=VesselOut))
def ws_vessel_save(vessel_id):
    """Correct a vessel: its label, its size, what it holds, where it is.

    One handler, where there were two that patched overlapping halves of the
    same row and disagreed about a third of it. The glassware one could set a
    service state and the dispensers one could not; the dispensers one stamped
    a shape's figures into the blanks and the glassware one did not. Both of
    those are right, so both are here.

    Changing the size does not change what is believed to be left. The two are
    different facts -- how big the jug is, and how much is in it -- and
    somebody correcting a capacity typo is not telling the machine a refill
    happened. Tapping it in is how that gets said.
    """
    # Imported here rather than at the top: pump.py imports this module, and
    # at module level the two would order each other. Same arrangement as the
    # delete below.
    from bartendro.view.ws.pump import holds_now, loaded_with

    container = db.session.get(Vessel, vessel_id)
    if container is None:
        raise NotFound("No such vessel: %d" % vessel_id)

    draft = request.context.json

    # `count` and `fill` belong to entering a vessel and mean nothing to
    # correcting one. Refused rather than ignored: this endpoint and the one
    # above share a draft, and a field that quietly does nothing on one of
    # them is how the two came to disagree about `capacity_ml`, which is why
    # an unmeasured one is NULL rather than 0.
    # Filling a vessel that already exists is `/refill`, which prices it.
    if 'count' in draft.model_fields_set or 'fill' in draft.model_fields_set:
        raise BadRequest(
            "count and fill are for entering a vessel. To fill this one, "
            "post to /ws/vessels/%d/refill." % vessel_id)
    sent = draft.model_fields_set

    if 'nfc_uid' in sent:
        uid = normalise(draft.nfc_uid)
        if not uid:
            raise BadRequest("A vessel needs the tag that is on it")
        if uid != container.nfc_uid:
            _refuse_a_taken_tag(uid)
            container.tag.uid = uid
    if 'label' in sent:
        container.label = draft.label.strip()
    if 'ingredient_id' in sent:
        if draft.ingredient_id and db.session.get(
                Ingredient, draft.ingredient_id) is None:
            raise BadRequest("No such ingredient")
        holds_now(container, draft.ingredient_id)
        # The pump follows the bottle. Somebody who has just said this jug
        # holds cranberry has said what pump 4 pours, and leaving those
        # disagreeing is how a machine starts serving the wrong thing.
        #
        # Unconditionally now, where it used to run only when the new
        # ingredient was a real one: clearing what a jug holds has to empty the
        # pump too, or pump 4 goes on offering cranberry out of a jug that says
        # it holds nothing.
        pump = (db.session.query(Dispenser)
                .filter(Dispenser.vessel_id == container.id).first())
        if pump is not None:
            loaded_with(pump, container)
    if 'type_id' in sent:
        kind = (db.session.get(VesselType, draft.type_id)
                if draft.type_id else None)
        if draft.type_id and kind is None:
            raise BadRequest("No such shape")
        container.type_id = draft.type_id or None
        # Only the blanks. A shape says how big one of these usually is, and
        # `ws_vessel_create` stamps that on as a vessel is entered -- but a jug
        # already carrying figures has been measured or corrected by somebody,
        # and saying what shape it is must not quietly undo that. Filling in
        # what was never answered is the whole use of naming a shape after the
        # fact.
        if kind is not None:
            if not container.capacity_ml:
                container.capacity_ml = kind.capacity_ml
            if not container.low_ml:
                container.low_ml = kind.low_ml or 0
            if not container.out_ml:
                container.out_ml = kind.out_ml or 0
    if 'capacity_ml' in sent:
        # 0 and null both unmeasure it, which is how a size is taken back
        # off. 0 is what the column used to hold for that and what an older
        # browser still sends.
        container.capacity_ml = draft.capacity_ml or None
    # 0 puts either back to the house rule, which is the only way to say "no
    # opinion" once one has been given.
    if 'low_ml' in sent:
        container.low_ml = max(0, draft.low_ml or 0)
    if 'out_ml' in sent:
        container.out_ml = max(0, draft.out_ml or 0)
    if 'service' in sent:
        _set_service(container, draft.service)

    db.session.commit()
    return _out(container)


@app.route('/ws/vessels/service', methods=['POST'])
@staff_required
@api.validate(json=ServiceScan, resp=Spec(HTTP_200=VesselOut))
def ws_glass_service():
    """Scan a glass out of circulation, or back into it.

    The whole point of doing it by tag: somebody clearing a table has a tray
    of glasses and one hand free. They pick the state once on the screen and
    then tap, tap, tap -- rather than finding forty rows in a list.

    A tag the machine has never seen is refused unless the caller says it is a
    glass. This used to enter one as it went, on the grounds that glasses come
    back from a party in a crate and stopping to ask would make this slower
    than the list it replaces -- which was answering the wrong question. The
    machine cannot tell what an unseen number is stuck to. A new glass, a
    wristband, a bottle and a travelcard in somebody's back pocket all arrive
    here identically, and one of those was quietly becoming stock.

    And a glass entered that way had no shape and so no capacity, which is a
    fact about it for as long as it exists: the overfill check is silent on a
    glass nobody has measured, so a crate tapped straight into service could
    never have a pour refused for being too big. If new glasses have got mixed
    in with the dirties, that is exactly the moment to enter them properly.

    So `enter` is somebody having looked at the thing and said. `type_id` is
    what they said it was.
    """
    change = request.context.json
    uid = normalise(change.nfc_uid)
    if not uid:
        raise BadRequest("That scan carried no tag")

    glass = glass_with_tag(uid)
    if glass is None:
        # A tag that already means something else says so plainly, whether or
        # not the caller offered to enter it: it is not an unknown number.
        _refuse_a_taken_tag(uid)
        if not change.enter:
            raise NotFound("Nothing here carries that tag")

        kind = (db.session.get(VesselType, change.type_id)
                if change.type_id else None)
        if change.type_id and kind is None:
            raise BadRequest("No such glass type")
        glass = Vessel(uid, '', kind.capacity_ml if kind else None, int(time()),
                       type_id=kind.id if kind else None,
                       low_ml=(kind.low_ml if kind else 0),
                       out_ml=(kind.out_ml if kind else 0))
        db.session.add(glass)
        db.session.flush()

    _set_service(glass, change.service)
    db.session.commit()
    return _out(glass)


# --- the shapes on the shelf -------------------------------------------------

def _type_out(kind, counts):
    tally = counts.get(kind.id, {})
    on_shelf = tally.get('shelf', 0)
    in_hand = tally.get('hand', 0)
    on_pump = tally.get('pump', 0)
    washing = tally.get(WASHING, 0)
    return VesselTypeOut(
        id=kind.id,
        name=kind.name or '',
        capacity_ml=kind.capacity_ml,
        low_ml=kind.low_ml or 0,
        out_ml=kind.out_ml or 0,
        on_shelf=on_shelf,
        in_hand=in_hand,
        on_pump=on_pump,
        washing=washing,
        gone=tally.get(GONE, 0),
        # Glasses only: the three above. The broken ones are not stock -- they
        # are still rows, because the drinks poured into them happened, but a
        # bar counting whether it has enough is not counting those -- and
        # neither are the ones standing on pumps, which are counted beside the
        # pumps instead. A shape used for both would otherwise report six to a
        # page that can only show four of them.
        total=on_shelf + in_hand + washing,
    )


def _counts_by_type():
    """How many of each shape are where, in one query rather than per row.

    In circulation splits three ways: standing on a pump, in somebody's hand,
    or on the shelf. The first two are the derived roles -- a dispenser
    pointing at it, and a claim -- under the same staleness rule everything
    else uses: a claim nobody released is not a vessel anybody is holding, and
    counting it as one would have the bar looking for glasses sitting in front
    of it.

    On a pump wins over in a hand where both somehow hold. They are meant to be
    exclusive and the claim path enforces it, but a count is the wrong place to
    discover that they are not.
    """
    now = int(time())
    held = db.and_(Vessel.user_id.isnot(None),
                   Vessel.claimed_at > now - CLAIM_SECONDS)
    stood = standing_on_a_pump()
    rows = (db.session.query(Vessel.type_id, Vessel.service, held, stood,
                             db.func.count(Vessel.id))
            .group_by(Vessel.type_id, Vessel.service, held, stood).all())

    out = {}
    for type_id, state, in_hand, on_pump, n in rows:
        if state == IN_SERVICE:
            where = 'pump' if on_pump else 'hand' if in_hand else 'shelf'
        else:
            where = state
        by_place = out.setdefault(type_id, {})
        by_place[where] = by_place.get(where, 0) + n
    return out


@app.route('/ws/vessel-types')
@staff_required
@api.validate(resp=Spec(HTTP_200=VesselTypeList))
def ws_glass_types_list():
    counts = _counts_by_type()
    kinds = db.session.query(VesselType).order_by(VesselType.name).all()
    return VesselTypeList(types=[_type_out(k, counts) for k in kinds])


@app.route('/ws/vessel-types', methods=['POST'])
@staff_required
@api.validate(json=VesselTypeDraft, resp=Spec(HTTP_200=VesselTypeOut))
def ws_glass_type_create():
    draft = request.context.json
    name = draft.name.strip()
    if not name:
        raise BadRequest("A shape needs a name")
    if db.session.query(VesselType).filter(VesselType.name == name).first():
        raise Conflict("There is already a %s" % name)

    kind = VesselType(name, draft.capacity_ml or None, int(time()),
                      low_ml=max(0, draft.low_ml or 0),
                      out_ml=max(0, draft.out_ml or 0))
    db.session.add(kind)
    db.session.commit()
    return _type_out(kind, {})


@app.route('/ws/vessel-types/<int:type_id>', methods=['POST'])
@staff_required
@api.validate(json=VesselTypeDraft, resp=Spec(HTTP_200=VesselTypeOut))
def ws_glass_type_save(type_id):
    """Rename or re-measure a shape.

    Re-measuring changes what the next glass entered is stamped with and
    nothing already on the shelf: those are physical objects somebody has
    measured, and a typo here should not quietly resize forty of them.
    """
    kind = db.session.get(VesselType, type_id)
    if kind is None:
        raise NotFound("No such glass type: %d" % type_id)

    draft = request.context.json
    sent = draft.model_fields_set
    if 'name' in sent:
        name = draft.name.strip()
        if not name:
            raise BadRequest("A shape needs a name")
        clash = (db.session.query(VesselType)
                 .filter(VesselType.name == name,
                         VesselType.id != kind.id).first())
        if clash:
            raise Conflict("There is already a %s" % name)
        kind.name = name
    if 'capacity_ml' in sent:
        kind.capacity_ml = draft.capacity_ml or None
    if 'low_ml' in sent:
        kind.low_ml = max(0, draft.low_ml or 0)
    if 'out_ml' in sent:
        kind.out_ml = max(0, draft.out_ml or 0)

    db.session.commit()
    return _type_out(kind, _counts_by_type())


@app.route('/ws/vessel-types/<int:type_id>', methods=['DELETE'])
@staff_required
@api.validate(resp=Spec(HTTP_200=Ok))
def ws_glass_type_delete(type_id):
    """Forget a shape. The glasses stay, and keep the size they were given."""
    kind = db.session.get(VesselType, type_id)
    if kind is None:
        raise NotFound("No such glass type: %d" % type_id)

    (db.session.query(Vessel).filter(Vessel.type_id == kind.id)
     .update({Vessel.type_id: None}))
    db.session.delete(kind)
    db.session.commit()
    return Ok()


@app.route('/ws/vessels/<int:vessel_id>', methods=['DELETE'])
@staff_required
@api.validate(resp=Spec(HTTP_200=Ok))
def ws_glass_delete(vessel_id):
    """Forget a glass entirely.

    Scanning it out as gone is usually what is wanted: a glass marked gone
    stays out of circulation and keeps its history, where a deleted one is
    gone from the record as well. This is for a tag entered by mistake.

    Its pours are kept and stop naming a glass, the pump it stood on is left
    empty, and its tag goes with it.

    **Refused for a vessel that has ever been filled.** `refill.vessel_id` is
    `nullable=False`, so there is nowhere for those rows to point once this one
    is gone -- and they are the record that liquid went into it, priced, which
    is not a thing to throw away to tidy up a list.

    It did not corrupt anything before, which is worth saying because the three
    other pointers here are cleared by hand precisely because the engine will
    not do it. This one is caught: the `refills` backref nulls the child's
    foreign key on the way out, SQLite refuses a NOT NULL, and the request ends
    as an IntegrityError and a 500. So the choice is between a stack trace and
    a sentence. Marking it out of use is the answer, and it is the answer this
    endpoint already recommends in its own first line.
    """
    # Imported here rather than at the top: container.py imports from this
    # module, and at module level the two would order each other.
    from bartendro.model.refill import Refill
    from bartendro.view.ws.pump import loaded_with

    glass = db.session.get(Vessel, vessel_id)
    if glass is None:
        raise NotFound("No such glass: %d" % vessel_id)

    fills = (db.session.query(Refill)
             .filter(Refill.vessel_id == glass.id).count())
    if fills:
        raise Conflict(
            "That one has been filled %d time%s. Mark it out of use instead, "
            "so what it poured stays on the record."
            % (fills, '' if fills == 1 else 's'))

    # Let go of here rather than by the engine. `pour.vessel_id` and
    # `dispenser.vessel_id` are both declared ON DELETE SET NULL, but SQLite
    # honours that only under PRAGMA foreign_keys ON, which this database does
    # not set -- and cannot, while `dispenser.ingredient_id` uses 0 to mean
    # "nothing loaded" and there is no ingredient 0 for it to point at. Same
    # arrangement as `_delete_drink`: the declaration says the intent, this
    # does the work. Seven pours on the bar machine are what it did not do for
    # a while.
    #
    # The tag is deleted rather than cleared, because a tag row must point at
    # exactly one thing -- `tag_is_one_thing` enforces it -- so a tag with its
    # glass taken away is not a tag any more.

    # The pour happened; only what it went into is gone.
    (db.session.query(Pour).filter(Pour.vessel_id == glass.id)
     .update({'vessel_id': None}, synchronize_session=False))
    # And the pump it was standing on is empty rather than holding a ghost.
    #
    # Through `loaded_with` rather than a bulk write of `vessel_id`, because the
    # pump has to forget what it *held* as well as what was standing on it.
    # This was the one path left that cleared the pointer and left the mirror
    # behind, so deleting a vessel out from under a loaded pump left the pump
    # still offering its ingredient with nothing there to pour.
    for pump in (db.session.query(Dispenser)
                 .filter(Dispenser.vessel_id == glass.id).all()):
        loaded_with(pump, None)
    for tag in db.session.query(Tag).filter(Tag.vessel_id == glass.id).all():
        db.session.delete(tag)

    db.session.delete(glass)
    db.session.commit()
    return Ok()


# --- wristbands, as staff hand them out --------------------------------------

@app.route('/ws/bands', methods=['POST'])
@staff_required
@api.validate(json=BandEnrolment, resp=Spec(HTTP_200=TagOut))
def ws_band_enrol():
    """Put a tag on somebody, on their behalf.

    A band identifies and never authorises. It says who, the way a name badge
    does, and what follows from being identified is the account's own business:
    a guest is simply in, and staff are asked for the PIN that proves the band
    is theirs.

    Staff still do not claim one the way a guest does. A guest claims a band by
    typing a name, and a name is not evidence -- letting that reach a staff
    account would make the band the whole of the proof. So enrolling is
    somebody else's act: a member of staff holds the band against the reader
    and says whose it is.

    Which makes this the only path by which a staff band exists at all, and the
    reason `needs_pin` was unreachable before it.
    """
    body = request.context.json
    uid = normalise(body.nfc_uid)
    if not uid:
        raise BadRequest("That scan carried no tag")

    who = db.session.get(User, body.user_id)
    if who is None:
        raise NotFound("No such person: %d" % body.user_id)

    # A staff band on an account with no PIN identifies somebody who cannot
    # then prove it, so tapping it does nothing. Rather than refuse and leave
    # whoever is holding the band to go and find the people page, a PIN may be
    # set on the way past -- which is the moment it is actually wanted.
    pin = (body.pin or '').strip()
    if who.is_staff and not who.has_pin:
        if not pin:
            raise BadRequest("%s needs a PIN before a band is any use"
                             % who.name)
        # Setting somebody's PIN is granting a way into their account. Staff
        # hand out bands; only an administrator decides who may get into what,
        # or a member of staff could give an admin account a PIN they chose and
        # then tap their way in as an admin.
        if not acting_as_admin():
            raise Forbidden("Only an administrator can give %s a PIN"
                            % who.name)
        who.set_pin(pin)
    elif pin:
        # Not a silent no-op: somebody typed a PIN expecting it to take, and
        # changing one that already exists is the people page's business, where
        # it is not mixed up with handing out a band.
        raise BadRequest("%s already has a PIN. Change it on the people page"
                         % who.name)

    _refuse_a_taken_tag(uid)

    tag = Tag(uid, user_id=who.id, created_at=int(time()))
    db.session.add(tag)
    db.session.commit()
    return _tag_out(tag)


@app.route('/ws/tags')
@staff_required
@api.validate(resp=Spec(HTTP_200=TagList))
def ws_tags_list():
    """Every tag this bar still answers to, and what each one means."""
    rows = (db.session.query(Tag).filter(Tag.retired == False)  # noqa: E712
            .order_by(Tag.created_at.desc(), Tag.id.desc()).all())
    return TagList(tags=[_tag_out(row) for row in rows])


@app.route('/ws/tags/reader')
@staff_required
@api.validate(resp=Spec(HTTP_200=TagReader))
def ws_tag_reader():
    """What the machine is reading tags with, if anything.

    A read and nothing else: it neither opens nor grabs anything, because the
    reading thread holds the device for the life of the process and taking it
    away to answer a question about it would be an odd way to answer.

    `running` is about the device that was grabbed at startup, and `attached`
    is about what is plugged in now. They disagree exactly when somebody has
    plugged a reader in since -- which is the state worth a sentence on the
    screen, since nothing about it will work until the machine is restarted.
    """
    found = scanner.reader
    return TagReader(
        looked=bool(found.get('looked')),
        running=bool(found.get('running')),
        name=found.get('name') or '',
        path=found.get('path') or '',
        why=found.get('why') or '',
        hints=list(scanner.DEFAULT_NAME_HINTS),
        attached=[TagReaderDevice(name=d['name'], path=d['path'])
                  for d in scanner.attached()],
    )


@app.route('/ws/tags/<int:tag_id>', methods=['DELETE'])
@staff_required
@api.validate(resp=Spec(HTTP_200=Ok))
def ws_tag_retire(tag_id):
    """Stop answering to a number, without losing what it did.

    Retired rather than deleted, like everything else a pour might point at. A
    band cut off at the end of a night is not a way back in, and a sticker
    peeled off a broken glass is not a glass -- but the drinks poured while it
    was either of those still happened.

    The number itself is let go: uniqueness applies to tags that still answer,
    so the same sticker can be entered again on something else. That is
    `tag_uid_live_undx`, a unique index over live rows only.
    """
    tag = db.session.get(Tag, tag_id)
    if tag is None:
        raise NotFound("No such tag: %d" % tag_id)

    tag.retired = True
    db.session.commit()
    return Ok()
