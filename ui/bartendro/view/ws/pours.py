# -*- coding: utf-8 -*-
"""What has been poured, in the order it was poured.

Distinct from the reports next door, which answer "how much" -- totals, top
drinks, a chart by day. This answers "what happened": one row per drink, newest
first, with the name it had at the time and whose hand it went into.

Two doors onto one query, because the two callers differ in exactly one way.
A guest looking at their own evening may see their own rows and nobody else's,
and must not be able to ask for anybody else's by changing a number in the
address. Staff may see the lot and filter it. Rather than one endpoint deciding
per request whether the caller is allowed to mean that user_id, "me" is its own
address and cannot be got wrong.
"""

from flask import request
from flask_login import current_user
from spectree import Response as Spec
from werkzeug.exceptions import BadRequest, Unauthorized

from bartendro import app, db, naming
from bartendro.auth import staff_required
from bartendro.model.vessel import Vessel
from bartendro.model.ingredient import Ingredient
from bartendro.model.pour import Pour, PourIngredient
from bartendro.model.user import User
from bartendro.schema import PourEntry, PourHistory, PourLine
from bartendro.spec import api

#: Rows per request unless asked otherwise. A party is a few hundred drinks, so
#: this is generous for a night and small enough that the Pi is not serialising
#: a year of history into one response.
DEFAULT_LIMIT = 100
MAX_LIMIT = 500


def _limit():
    raw = request.args.get('limit')
    if raw is None:
        return DEFAULT_LIMIT
    try:
        limit = int(raw)
    except ValueError:
        raise BadRequest("limit must be a whole number")
    if limit < 1:
        raise BadRequest("limit must be at least 1")
    return min(limit, MAX_LIMIT)


def _history(user_id=None, limit=DEFAULT_LIMIT):
    """The most recent pours, newest first, with what went into each.

    One extra row is fetched rather than counted, so the caller can be told
    there is more without a second COUNT(*) over the whole table.
    """
    query = db.session.query(Pour)
    if user_id is not None:
        query = query.filter(Pour.user_id == user_id)
    rows = query.order_by(Pour.time.desc(), Pour.id.desc()).limit(limit + 1).all()

    more = len(rows) > limit
    rows = rows[:limit]
    if not rows:
        return PourHistory(pours=[], more=False)

    # Names resolved in one pass each rather than per row: a hundred pours is a
    # hundred round trips otherwise, on a machine with an SD card for a disk.
    ids = [row.id for row in rows]
    lines = {}
    for line, ingredient in (db.session.query(PourIngredient, Ingredient)
                             .outerjoin(Ingredient,
                                        Ingredient.id == PourIngredient.ingredient_id)
                             .filter(PourIngredient.pour_id.in_(ids)).all()):
        # What the line wrote down at the time, falling back to the catalogue
        # as it stands for a pour made before either was recorded. The
        # fallback is a guess and is the best one available; `cost_known` is
        # what stops a guessed price being added into a total.
        cost = line.cost
        if cost is None and ingredient is not None:
            per_ml = ingredient.cost_per_ml
            cost = per_ml * (line.ml or 0) if per_ml is not None else None
        abv = line.abv
        if abv is None and ingredient is not None:
            abv = ingredient.abv or 0

        lines.setdefault(line.pour_id, []).append(
            PourLine(ingredient_id=line.ingredient_id or 0,
                     name=naming.full(ingredient.name) if ingredient else '',
                     ml=line.ml or 0,
                     abv=abv or 0,
                     cost=cost or 0,
                     cost_known=cost is not None))

    people = {u.id: u.name for u in db.session.query(User)
              .filter(User.id.in_([r.user_id for r in rows if r.user_id])).all()} \
        if any(r.user_id for r in rows) else {}
    glasses = {g.id: (g.label or '') for g in db.session.query(Vessel)
               .filter(Vessel.id.in_([r.vessel_id for r in rows if r.vessel_id])).all()} \
        if any(r.vessel_id for r in rows) else {}

    entries = []
    for row in rows:
        mine = lines.get(row.id, [])
        # A drink is priced only when every part of it is. One unpriced
        # ingredient makes the sum an understatement, and an understatement
        # presented as a total is worse than admitting the gap.
        known = bool(mine) and all(line.cost_known for line in mine)
        entries.append(PourEntry(
            id=row.id,
            time=row.time or 0,
            drink_id=row.drink_id or 0,
            drink_name=row.drink_name or '',
            size_ml=row.size_ml or 0,
            user_id=row.user_id or 0,
            user=people.get(row.user_id, ''),
            glass=glasses.get(row.vessel_id, ''),
            ingredients=mine,
            cost=round(sum(line.cost for line in mine), 4) if known else 0,
            cost_known=known,
        ))

    return PourHistory(
        more=more,
        pours=entries,
        cost=round(sum(e.cost for e in entries if e.cost_known), 2),
        priced=sum(1 for e in entries if e.cost_known),
    )


@app.route('/ws/pours/me')
@api.validate(resp=Spec(HTTP_200=PourHistory))
def ws_my_pours():
    """Your own evening.

    Open to anybody logged in, which includes a guest -- being able to see what
    you have had is most of what being known by your glass buys you.
    """
    if not current_user.is_authenticated:
        raise Unauthorized("Nobody is logged in")
    return _history(user_id=current_user.id, limit=_limit())


@app.route('/ws/pours')
@staff_required
@api.validate(resp=Spec(HTTP_200=PourHistory))
def ws_pours():
    """Everything poured, newest first, optionally for one person.

    Staff, not admin: knowing what has been poured is working the bar, not
    configuring it -- and somebody asking "did that go through?" is usually the
    person holding the shaker.
    """
    raw = request.args.get('user_id')
    user_id = None
    if raw not in (None, '', 'all'):
        try:
            user_id = int(raw)
        except ValueError:
            raise BadRequest("user_id must be a whole number")
    return _history(user_id=user_id, limit=_limit())
