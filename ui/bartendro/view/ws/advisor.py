"""Inventory facts for the staff planner. No endpoint here controls hardware."""
import json
from collections import Counter
from functools import lru_cache
from itertools import islice, product
from pathlib import Path
from time import time

from flask import request, session
from flask_login import current_user
from spectree import Response as Spec
from werkzeug.exceptions import BadRequest, NotFound

from bartendro import app, composition, db, levels, naming, pantry, substitution, preferences
from bartendro.auth import staff_required
from bartendro.model.dispenser import Dispenser
from bartendro.model.drink import Drink
from bartendro.model.ingredient import Ingredient, TYPE_GARNISH
from bartendro.model.option import Option
from bartendro.model.pour import Pour, PourIngredient
from bartendro.schema import AdvisorData, Ok, PantryChange
from bartendro.spec import api
from bartendro.view.ws.drink import (_all_drinks, _dispenser_map, _drink_json,
                                      _has_pump, _pourable)

DAY = 86400
WINDOW = 30


@lru_cache(maxsize=1)
def references():
    path = Path(__file__).resolve().parents[3] / 'catalog' / 'recipes.json'
    return json.loads(path.read_text()) if path.exists() else {}


def routes(item, seen=frozenset()):
    """One bottle, approved descendants, then recipes for a blend.

    Bound expansion of deeply nested user-defined blends. A returned route
    must still work through the same resolver as an actual pour.
    """
    if item.id in seen:
        return []
    choices = [(c.id,) for c in substitution.candidates(item)
               if not c.external and c.type != TYPE_GARNISH]
    groups = composition._groups([c for c in item.components if c.parts > 0])
    parts = []
    for group in groups:
        options = [routes(c.component, seen | {item.id}) for c in group if c.component]
        if group[0].share_mode == 'and':
            parts.extend(options)
        else:
            parts.append([v for option in options for v in option])
    if parts:
        for combo in islice(product(*parts), 128):
            keys = tuple(sorted(set().union(*combo)))
            if keys not in choices and composition.can_make(item, set(keys)):
                choices.append(keys)
    return choices


@app.route('/ws/advisor/pantry', methods=['POST'])
@staff_required
@api.validate(json=PantryChange, resp=Spec(HTTP_200=Ok))
def update_pantry():
    change = request.context.json
    row = Option.query.filter_by(key=pantry.KEY).first()
    if row is None:
        row = Option(pantry.KEY, '{}')
        db.session.add(row)
    values = json.loads(row.value)
    if change.stocked is None:
        values.pop(change.name, None)
    else:
        values[change.name] = change.stocked
    row.value = json.dumps(values)
    db.session.commit()
    return Ok()


@app.route('/ws/advisor/interest/<int:drink_id>', methods=['POST'])
@api.validate(resp=Spec(HTTP_200=Ok))
def record_interest(drink_id):
    """One indication per browser, recipe and UTC day. No query strings or identities."""
    if current_user.is_authenticated and current_user.is_staff:
        return Ok()
    day = int(time() // DAY)
    seen = session.get('interest', {})
    if seen.get(str(drink_id)) == day:
        return Ok()
    d = db.session.get(Drink, drink_id)
    if not d or not d.available or (d.style and not d.style.shown):
        raise NotFound()
    if _drink_json(d, _dispenser_map(), {})['available']:
        raise BadRequest('Already available')
    key = 'advisor_interest_' + str(day)
    row = Option.query.filter_by(key=key).first()
    if not row:
        row = Option(key, '{}')
        db.session.add(row)
        for old in Option.query.filter(Option.key.startswith('advisor_interest_')):
            if old.key.removeprefix('advisor_interest_').isdigit() and int(old.key.split('_')[-1]) <= day - WINDOW:
                db.session.delete(old)
    counts = Counter(json.loads(row.value))
    counts[str(drink_id)] += 1
    row.value = json.dumps(counts)
    db.session.commit()
    session['interest'] = {k: day for k, v in seen.items() if v == day} | {str(drink_id): day}
    return Ok()


@app.route('/ws/advisor')
@staff_required
@api.validate(resp=Spec(HTTP_200=AdvisorData))
def inventory_advisor():
    cutoff = int(time()) - DAY * WINDOW
    requests = Counter()
    for row in Option.query.filter(Option.key.in_(
            ['advisor_interest_' + str(int(time() // DAY) - i) for i in range(WINDOW)])):
        requests.update(json.loads(row.value))
    history = dict(db.session.query(Pour.drink_id, db.func.count(Pour.id))
                   .filter(Pour.time >= cutoff).group_by(Pour.drink_id))
    usage = dict(db.session.query(PourIngredient.ingredient_id, db.func.sum(PourIngredient.ml))
                 .join(Pour).filter(Pour.time >= cutoff).group_by(PourIngredient.ingredient_id))
    slots = []
    for index, pump in enumerate(Dispenser.query.order_by(Dispenser.id)):
        if not _has_pump(index):
            continue
        vessel = levels.counting(pump)
        remaining = max(0, vessel.remaining_ml-levels.thresholds(vessel)[1]) if vessel else None
        slots.append(dict(id=pump.id, bottle=pump.ingredient_id or 0, remaining=remaining,
                          empty=not _pourable(pump), daily=usage.get(pump.ingredient_id, 0)/WINDOW))
    stock = _dispenser_map()
    bottles = []
    retired = preferences.archived()
    for i in Ingredient.query.all():
        if i.id in retired:
            continue
        options = routes(i)
        blends = {}
        for keys in options:
            if len(keys) > 1:
                shares = Counter()
                for item, amount in composition.plan(i, dict.fromkeys(keys, True), 1) or []:
                    shares[str(item.id)] += amount
                blends[','.join(map(str, keys))] = dict(shares)
        bottles.append(dict(id=i.id, name=naming.full(i.name).strip(),
                            size=i.bottle_ml or 0, price=i.bottle_cost or 0,
                            pumpable=not i.external and i.type != TYPE_GARNISH,
                            alternatives=options, blends=blends, review=[c.id for c in i.children if not c.can_substitute]))
    recipes = []
    for d in _all_drinks():
        if d.style and not d.style.shown:
            continue
        data = _drink_json(d, stock, {})
        ref = references().get(data['name'], {})
        needs, flows = Counter(), Counter()
        for line in data['ingredients']:
            if line['role'] == 'hand':
                continue
            k = line['ingredient_id']
            needs[str(k)] += line['ml'] or 0
            if line['made_from']:
                for part in line['made_from']:
                    flows[str(part['ingredient_id'])] += part['ml']
            elif line['dispensed']:
                flows[str((line['poured_as'] or line)['ingredient_id'])] += line['ml'] or 0
        recipes.append(dict(id=d.id, name=data['name'], photo=d.image_light or d.image_dark or '',
                            featured=bool(ref.get('featured')), rank=ref.get('rank', 0),
                            classic='iba-world.com' in ref.get('reference', ''),
                            pours=history.get(d.id, 0), requests=requests[str(d.id)],
                            choices={str(line['ingredient_id']): line['choice']
                                     for line in data['ingredients'] if line['choice']},
                            needs=dict(needs), flows=dict(flows),
                            manual=pantry.manual_items(d, data['ingredients']),
                            preparation=bool(d.steps)))
    return AdvisorData(slots=slots, bottles=bottles, recipes=recipes, pantry=pantry.stock())
