#!/usr/bin/env python
"""Apply reference values from data/ingredient_reference.json to the catalogue.

Several catalogue entries carry abv = 0 despite being alcoholic, which makes
the pour ceiling silently permissive: a Cosmopolitan built from a 0% "Citrus
Vodka" computes as containing no alcohol at all. This corrects those, and
carries bottle sizes so cost per ml can be derived once prices are entered.

Matching is by name, values are only written where they differ, and nothing
here invents a price -- bottle_cost stays whatever you set it to.

    uv run python seed_ingredients.py [--dry-run]
"""

import argparse
import json
import os

os.environ.setdefault("BARTENDRO_SOFTWARE_ONLY", "1")

from bartendro import app, db                        # noqa: E402
from bartendro.model.ingredient import Ingredient    # noqa: E402

REFERENCE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "data", "ingredient_reference.json")

FIELDS = ("abv", "bottle_size_ml", "bottle_cost")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    with open(REFERENCE) as fh:
        reference = json.load(fh)["ingredients"]

    with app.app_context():
        catalogue = {i.name.lower().strip(): i
                     for i in db.session.query(Ingredient).all()}
        changes = 0

        for entry in reference:
            ingredient = catalogue.get(entry["name"].lower().strip())
            if ingredient is None:
                print("  SKIP   %-22s not in the catalogue" % entry["name"])
                continue

            for field in FIELDS:
                if field not in entry:
                    continue
                if not hasattr(ingredient, field):
                    continue
                current = getattr(ingredient, field)
                wanted = entry[field]
                if current == wanted:
                    continue
                print("  set    %-22s %-14s %s -> %s"
                      % (ingredient.name, field, current, wanted))
                setattr(ingredient, field, wanted)
                changes += 1

        print("\n  %d value(s) changed" % changes)
        if args.dry_run:
            db.session.rollback()
            print("  dry run: rolled back")
        else:
            db.session.commit()
            print("  committed")


if __name__ == "__main__":
    main()
