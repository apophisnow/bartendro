# -*- coding: utf-8 -*-
"""How drunk the machine thinks somebody is.

Two doors, split the way the pour history next door is split and for the same
reason: your own is its own address and cannot be got wrong, and everybody
else's needs a privilege. That matters more here than it does for a list of
drinks -- this is a guess about somebody's body, and a guest being able to ask
for it by changing a number in the address would be a worse leak than the
drinks list it is derived from.

The arithmetic is all in bartendro/bac.py, which has no database in it. This
module's whole job is turning pours into grams of ethanol and attaching the
result to a person.
"""

from time import time

from flask_login import current_user
from spectree import Response as Spec
from werkzeug.exceptions import Forbidden, Unauthorized

from bartendro import app, bac, db, stepup
from bartendro.auth import admin_required
from bartendro.model.ingredient import Ingredient
from bartendro.model.pour import Pour, PourIngredient
from bartendro.model.user import User
from bartendro.schema import BacEstimate, BarBac, UserBac
from bartendro.spec import api


def _ethanol_by_pour(user_ids, since):
    """Grams of ethanol per pour, for the people named, since a moment.

    One query for all of them rather than one each: a party is a few hundred
    pours and a couple of dozen people, on a machine with an SD card for a
    disk.

    The strength written on the line is preferred over the catalogue's, which
    is the point of recording it -- but a pour made before that was recorded
    has none, and the catalogue as it stands is then the best guess going.
    """

    rows = (db.session.query(Pour.user_id, Pour.time, PourIngredient.ml,
                             PourIngredient.abv, Ingredient.abv)
            .join(PourIngredient, PourIngredient.pour_id == Pour.id)
            .outerjoin(Ingredient,
                       Ingredient.id == PourIngredient.ingredient_id)
            .filter(Pour.user_id.in_(user_ids), Pour.time >= since)
            .all())

    # Keyed by person, then by pour time -- the model wants one figure per
    # drink, not one per ingredient, because a body absorbs the glass rather
    # than its parts.
    out = {}
    for user_id, when, ml, line_abv, catalogue_abv in rows:
        abv = line_abv if line_abv is not None else (catalogue_abv or 0)
        grams = bac.ethanol_g(ml or 0, abv)
        if not grams:
            continue
        per_person = out.setdefault(user_id, {})
        per_person[when or 0] = per_person.get(when or 0, 0.0) + grams
    return out


def _estimate_for(user, drinks, now):
    out = bac.estimate([(when, grams) for when, grams in drinks.items()],
                       weight_lb=user.weight_lb or 0,
                       sex=user.sex or '',
                       now=now)
    out['pours'] = len(drinks)
    out['last_pour'] = max(drinks) if drinks else 0
    return out


def current_bac(user, now=None):
    """One person's estimate, right now."""
    now = int(time()) if now is None else now
    since = now - bac.LOOKBACK_HOURS * 3600
    drinks = _ethanol_by_pour([user.id], since).get(user.id, {})
    return _estimate_for(user, drinks, now)


def cut_off(user, now=None):
    """Whether the bar's own limit says this person has had enough.

    Returns their estimate when it does and None when it does not, so the
    caller can say what the number was -- a refusal nobody can see the reason
    for is a machine that looks broken.

    Guests only, deliberately, and for the same reason the idle logout is.
    Staff typed a password to get in; every drink they pour for somebody else
    is logged to them, so their estimate climbs with the evening's service
    rather than with their own drinking, and a bartender locked out of the
    machine halfway through a party is a worse failure than the one this
    prevents. Whoever is running the bar is expected to know when to stop.
    """

    # `app.options` itself is absent only before load_options has run, which
    # on a real machine means startup failed and before_request is already
    # refusing everything. The setting inside it is read by name rather than
    # with a fallback, so a handler quietly depending on an option nobody has
    # added raises where the tests can see it.
    options = getattr(app, 'options', None)
    if options is None:
        return None
    limit = float(options.bac_cutoff or 0)
    if limit <= 0:
        return None
    if user is None or not getattr(user, 'is_authenticated', False):
        # Nobody swiped, so there is nobody to cut off. An unattributed pour
        # is an ordinary thing here and is not the place to start refusing.
        return None
    if getattr(user, 'is_staff', False):
        return None

    estimate = current_bac(user, now)
    return estimate if estimate['bac'] >= limit else None


@app.route('/ws/bac/me')
@api.validate(resp=Spec(HTTP_200=BacEstimate))
def ws_my_bac():
    """Your own, which is the only one you may ask for.

    Open to anybody logged in, guests included: being known by the glass in
    your hand is what buys you this, and it is the same information as the
    drinks list they can already see, arithmetic applied.
    """
    if not current_user.is_authenticated:
        raise Unauthorized("Nobody is logged in")
    # Somebody who set a PIN asked for this to be theirs rather than whoever
    # is holding their glass. Nobody else is ever asked; see stepup.py.
    if stepup.needed():
        raise Forbidden("Your PIN first")

    now = int(time())
    since = now - bac.LOOKBACK_HOURS * 3600
    drinks = _ethanol_by_pour([current_user.id], since).get(current_user.id, {})
    return BacEstimate(**_estimate_for(current_user, drinks, now))


@app.route('/ws/bac')
@admin_required
@api.validate(resp=Spec(HTTP_200=BarBac))
def ws_bar_bac():
    """Everybody the machine has poured for today, worst first.

    Administrators, matching the people page this is shown on -- that page is
    already the one place a whole guest list is visible at once, and this adds
    a guess about each of their bodies to it.

    Only people who have actually been poured something appear. An account
    entered last month for somebody who has not turned up is not at 0.00, it
    is absent, and a list of every guest who ever came reading "0.00" would
    bury the three people the number is for.
    """

    now = int(time())
    since = now - bac.LOOKBACK_HOURS * 3600
    ids = [row[0] for row in
           db.session.query(Pour.user_id).filter(Pour.user_id.isnot(None),
                                                 Pour.time >= since)
           .distinct().all()]
    if not ids:
        return BarBac(people=[])

    by_user = _ethanol_by_pour(ids, since)
    people = db.session.query(User).filter(User.id.in_(ids)).all()

    out = []
    for person in people:
        drinks = by_user.get(person.id, {})
        if not drinks:
            continue
        out.append(UserBac(user_id=person.id, name=person.name or '',
                           photo=person.photo or '',
                           **_estimate_for(person, drinks, now)))

    out.sort(key=lambda p: (-p.bac, p.name.lower()))
    return BarBac(people=out)
