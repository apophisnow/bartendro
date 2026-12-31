"""Untracked supplies remain available. Only an explicit stockout blocks service."""
import json
import re
from flask import request, has_request_context
from bartendro.model.option import Option

KEY = 'advisor_pantry'
# Solids and garnishes in the shipped methods have no pump volume.
SUPPLIES = {
    'Ice': r'ice|iced', 'Mint': r'mint', 'Basil': r'basil', 'Sugar': r'sugar',
    'Cocktail cherries': r'cherr(?:y|ies)', 'Fresh ginger': r'ginger slices?|slices of ginger',
    'Salt': r'salt', 'Nutmeg': r'nutmeg', 'Coffee beans': r'coffee beans',
    'Limes': r'lime (?:wedges?|wheel|shell|in wedges)', 'Lemons': r'lemon (?:twist|slice|peel|zest|wheel)',
    'Oranges': r'orange (?:half-wheel|twist|slice|peel|zest|wedge)',
    'Pineapple': r'pineapple (?:chunks|spear|wedge|leaves)', 'Chili': r'chili',
    'Cloves': r'cloves', 'Celery': r'celery', 'Hot sauce': r'hot sauce',
    'Blackberries': r'blackberries', 'Raspberries': r'raspberries',
    'Passion fruit': r'half a passion fruit', 'Grapes': r'white grapes',
}


def stock():
    if has_request_context() and hasattr(request, 'pantry'):
        return request.pantry
    row = Option.query.filter_by(key=KEY).first()
    values = json.loads(row.value) if row else {}
    if has_request_context():
        request.pantry = values
    return values


def manual_items(drink, lines):
    result = {}
    for line in lines:
        if line['role'] == 'hand':
            name = line['name']
            result[name] = result.get(name, 0) + (line['ml'] or 0)
    method = ' '.join(step.text.lower() for step in drink.steps)
    for name, pattern in SUPPLIES.items():
        if re.search(r'\b(?:' + pattern + r')\b', method):
            result.setdefault(name, 0)
    return result
