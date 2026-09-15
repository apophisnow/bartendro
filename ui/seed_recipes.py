#!/usr/bin/env python
"""Import data/recipes.json into the database.

The JSON file was a stand-in while the schema could not hold a recipe. Now that
it can, this brings its contents across and is safe to re-run: drinks are
matched by name, so importing twice updates rather than duplicates.

It also repairs pour history written while the two stores shared an id space.
Pours of a JSON recipe were logged against the JSON id, which either pointed at
nothing or -- worse -- at an unrelated drink.

    uv run python seed_recipes.py [--dry-run]
"""

import argparse
import json
import os
import sys

os.environ.setdefault("BARTENDRO_SOFTWARE_ONLY", "1")

from bartendro import app, db                                    # noqa: E402
from bartendro.model.drink import Drink                           # noqa: E402
from bartendro.model.drink_name import DrinkName                  # noqa: E402
from bartendro.model.drink_ingredient import DrinkIngredient      # noqa: E402
from bartendro.model.pour import Pour                              # noqa: E402
from bartendro.model.ingredient import Ingredient                 # noqa: E402
from bartendro.model import units                                 # noqa: E402

RECIPES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "data", "recipes.json")


def ingredient_index():
    return {i.name.lower().strip(): i
            for i in db.session.query(Ingredient).all()}


def find_drink(name):
    return (db.session.query(Drink)
            .join(DrinkName, Drink.name_id == DrinkName.id)
            .filter(db.func.lower(db.func.trim(DrinkName.name)) == name.lower().strip())
            .first())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="report what would change without writing")
    args = ap.parse_args()

    with open(RECIPES_FILE) as fh:
        recipes = json.load(fh)

    with app.app_context():
        catalogue = ingredient_index()
        id_map = {}          # json id -> database drink id
        created = updated = 0

        for recipe in recipes:
            missing = [i["name"] for i in recipe["ingredients"]
                       if i["name"].lower().strip() not in catalogue]
            if missing:
                print("  SKIP %-14s missing ingredients: %s"
                      % (recipe["name"], ", ".join(missing)))
                continue

            drink = find_drink(recipe["name"])
            if drink:
                action = "update"
                updated += 1
            else:
                action = "create"
                created += 1
                # Drink() creates its own blank DrinkName and wires the
                # relationship, so fill that one in rather than adding a second
                # -- assigning name_id directly is overwritten on flush.
                drink = Drink()
                drink.name.name = recipe["name"]
                drink.name.sortname = recipe["name"].lower()
                drink.name.is_common = False
                drink.popular = False
                db.session.add(drink)
                db.session.flush()

            drink.desc = recipe.get("desc", "")
            drink.style = recipe.get("style", "")
            drink.sugg_size = recipe.get("sugg_size", 120)
            drink.available = bool(recipe.get("available", True))
            drink.image_light = recipe.get("image_light", "")
            drink.image_dark = recipe.get("image_dark", "")

            # Replace the ingredient lines outright rather than diffing them.
            for row in list(drink.ingredients):
                db.session.delete(row)
            db.session.flush()

            for item in recipe["ingredients"]:
                ing = catalogue[item["name"].lower().strip()]
                db.session.add(DrinkIngredient(
                    drink=drink, ingredient=ing,
                    value=float(item.get("parts", 1)),
                    unit=units.UNIT_PARTS))

            db.session.flush()
            id_map[recipe["id"]] = drink.id
            print("  %-6s %-14s json_id=%-3s -> drink_id=%s  (%d ingredients)"
                  % (action, recipe["name"], recipe["id"], drink.id,
                     len(recipe["ingredients"])))

        # Repair pour history written against JSON ids.
        real_ids = {d.id for d in db.session.query(Drink.id).all()}
        repaired = orphaned = 0
        for pour in db.session.query(Pour).filter(Pour.drink_id != None).all():  # noqa: E711
            if pour.drink_id in real_ids:
                continue
            target = id_map.get(pour.drink_id)
            if target:
                print("  relink pour %s: %s -> %s"
                      % (pour.id, pour.drink_id, target))
                pour.drink_id = target
                # The name travels with the id, or the pour would read as one
                # drink and link to another.
                pour.drink_name = db.session.get(Drink, target).name.name
                repaired += 1
            else:
                orphaned += 1

        print("\n  %d created, %d updated, %d pours relinked, %d still orphaned"
              % (created, updated, repaired, orphaned))

        if args.dry_run:
            db.session.rollback()
            print("  dry run: rolled back")
        else:
            db.session.commit()
            print("  committed")


if __name__ == "__main__":
    main()
