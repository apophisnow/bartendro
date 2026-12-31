"""Recipe-specific choices. One policy per requested ingredient, since
the pour API combines repeated lines by ingredient before dispatch."""
import json
from flask import has_request_context, request
from werkzeug.exceptions import BadRequest
from bartendro import db, composition, substitution
from bartendro.model.option import Option
from bartendro.model.ingredient import Ingredient, TYPE_GARNISH

PREFIX = 'recipe_choices_'


def policies():
    if has_request_context() and hasattr(request, 'recipe_choices'):
        return request.recipe_choices
    result = {row.key: json.loads(row.value) for row in Option.query.filter(
        Option.key.startswith(PREFIX, autoescape=True))}
    if has_request_context():
        request.recipe_choices = result
    return result


def get(drink_id, ingredient_id):
    return policies().get(PREFIX + str(drink_id), {}).get(str(ingredient_id), {})


def save(drink_id, lines, catalogue):
    key = PREFIX + str(drink_id)
    rules = {}
    for line in lines:
        item = catalogue.get(line.ingredient_id)
        if not item:
            raise BadRequest('Unknown ingredient')
        rule = line.choice.model_dump() if line.choice else {}
        if rule:
            if rule['mode'] == 'prefer':
                if rule['preferred'] not in [c.id for c in substitution.candidates(item)[1:]]:
                    raise BadRequest('Select an approved product under this category')
            elif rule['preferred']:
                raise BadRequest('A preferred product needs preference mode')
            options = rule['alternatives'] + rule['guest_alternatives']
            automatic = {c.id for c in substitution.candidates(item)} | set(rule['alternatives'])
            if automatic.intersection(rule['guest_alternatives']):
                raise BadRequest('A guest choice cannot also be an automatic match')
            if rule['mode'] == 'exact' and options:
                raise BadRequest('Exact products cannot have alternatives')
            for k in [rule['preferred'], *options]:
                if k and (k not in catalogue or k == item.id or catalogue[k].external
                          or catalogue[k].type == TYPE_GARNISH):
                    raise BadRequest('Choose a different pumpable product')
            if 0 in options:
                raise BadRequest('Invalid alternative')
        if rules.setdefault(str(item.id), rule) != rule:
            raise BadRequest('Repeated ingredients must use the same policy')
    rules = {k: v for k, v in rules.items() if v}
    row = Option.query.filter_by(key=key).first()
    if rules:
        if not row:
            row = Option(key)
            db.session.add(row)
        row.value = json.dumps(rules)
    elif row:
        db.session.delete(row)
    if has_request_context():
        policies()[key] = rules


def preferred(item, rule):
    if rule.get('mode') == 'prefer':
        return next((i for i in substitution.candidates(item)[1:]
                     if i.id == rule['preferred']), None)


def plan(item, stock, ml, rule):
    if rule.get('mode') == 'exact':
        return [(item, ml)] if item.id in stock else None
    first = preferred(item, rule)
    if first and first.id in stock:
        return [(first, ml)]
    result = composition.plan(item, stock, ml)
    if result:
        return result
    # Match an explicitly listed bottle only. Never expand its descendants.
    for k in rule.get('alternatives', []) + rule.get('guest_alternatives', []):
        if k in stock:
            return [(db.session.get(Ingredient, k), ml)]
    return None


def archived():
    row = Option.query.filter_by(key='merged_products').first()
    return {int(k) for k in json.loads(row.value)} if row else set()
