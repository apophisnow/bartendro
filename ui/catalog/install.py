"""Build a new SQLite database from a Bartendro 0001 backup. Never edit the source."""
import argparse
import json
import math
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parent
RECIPES = json.loads((ROOT / 'recipes.json').read_text())
BOTTLES = json.loads((ROOT / 'ingredients.json').read_text())
SECTIONS = ['Stirred', 'Sours', 'Highballs', 'Tropical', 'Sparkling',
            'Coffee & cream', 'Wine & aperitifs']
DASH_ML = .92
# Only specific, equivalent products can satisfy a generic request.
PRODUCTS = {
    'Kahlua': 'Coffee Liqueur', 'Chambord': 'Raspberry Liqueur',
    'Cointreau': 'Triple Sec', 'Baileys': 'Irish Cream',
    'Vermouth, Dry': 'Dry Vermouth', 'Tequila, Silver': 'Tequila',
    'Tequila, Gran Centenario': 'Tequila', 'Grenadine': 'Grenadine',
}
BITTERS = {'Bitters, Angostura', 'Peychaud’s Bitters', 'Orange Bitters'}


def install(db):
    if db.execute('SELECT version_num FROM alembic_version').fetchall() != [('0001',)]:
        raise ValueError('Expected Bartendro schema 0001')
    if db.execute('SELECT count(*) FROM drink').fetchone()[0] != 83:
        raise ValueError('Expected the original 83-recipe catalog')
    db.execute('PRAGMA foreign_keys=ON')
    db.execute('BEGIN IMMEDIATE')
    # Historical pours retain their own snapshot of the old name and quantities.
    for table in ('custom_drink', 'drink_ingredient', 'drink_step', 'drink',
                  'drink_name', 'drink_style'):
        db.execute('DELETE FROM ' + table)
    # The legacy 44 ml override would replace the base in most measured recipes.
    db.execute("UPDATE option SET value='0' WHERE key='standard_pour_ml' AND value='44'")
    db.execute("INSERT OR IGNORE INTO option(key,value) VALUES('standard_pour_ml','0')")
    ids = {}
    products = {}
    for key, raw, brand in db.execute('SELECT id,name,brand FROM ingredient').fetchall():
        name = raw.strip()
        if name in PRODUCTS and (brand or '').strip() not in ('', 'Generic'):
            products[name] = key
            if name in ('Grenadine', 'Vermouth, Dry', 'Tequila, Silver'):
                db.execute('UPDATE ingredient SET name=? WHERE id=?',
                           ((brand.strip() + ' ' + name), key))
                continue
        ids[name] = key
    machine = {n for r in RECIPES.values() for n, _, _, role in r['ingredients']
               if role == 'pump'}
    for name, abv in {**BOTTLES, 'Irish Cream': 17}.items():
        if name in ids:
            # Correct unbranded legacy estimates, keeping the user's bottle prices and IDs.
            if name in ('Tequila', 'Gin'):
                db.execute("UPDATE ingredient SET abv=? WHERE id=? AND abv=30", (abv, ids[name]))
            continue
        kind = 3 if name in BITTERS else 1 if abv else 2
        ids[name] = db.execute(
            """INSERT INTO ingredient(name,brand,desc,abv,type,external,exclude_from_shots)
               VALUES (?,?,?,?,?,?,?)""",
            (name, '', '', abv, kind, name not in machine and name != 'Irish Cream',
             kind != 1)).lastrowid
    for name, key in products.items():
        db.execute('UPDATE ingredient SET parent_id=? WHERE id=? AND coalesce(parent_id,0)=0',
                   (ids[PRODUCTS[name]], key))
    # Discard the fictional ingredient only if it has no inventory or history.
    db.execute("""DELETE FROM ingredient WHERE name='Nungaberry Juice'
        AND id NOT IN (SELECT ingredient_id FROM dispenser UNION SELECT ingredient_id FROM pour_ingredient
        UNION SELECT ingredient_id FROM vessel WHERE ingredient_id IS NOT NULL
        UNION SELECT ingredient_id FROM refill WHERE ingredient_id IS NOT NULL)""")
    for rank, section in enumerate(SECTIONS, 1):
        db.execute('INSERT INTO drink_style(id,name,sort_order) VALUES(?,?,?)',
                   (rank, section, rank))
    for rank, (name, recipe) in enumerate(RECIPES.items(), 1):
        key = 1000 + rank  # Do not reuse a deleted recipe's image path or cached ID.
        lines = recipe['ingredients']
        volume = sum(amount * (DASH_ML if unit == 'dash' else 1)
                     for _, amount, unit, _ in lines)
        db.execute('INSERT INTO drink_name VALUES(?,?,?,1)', (key, name, name.casefold()))
        db.execute("""INSERT INTO drink(id,name_id,desc,sugg_size,style_id,sort_order,
                      steps_before_pour,popular,available) VALUES(?,?,?,?,?,?,1,?,1)""",
                   (key, key, recipe['flavour'], math.ceil(volume),
                    SECTIONS.index(recipe['section']) + 1, rank, bool(recipe['featured'])))
        steps = {'pump': None}
        for seq, (role, field) in enumerate([('before','prepare'), ('after','finish')], 1):
            steps[role] = db.execute('INSERT INTO drink_step(drink_id,seq,text) VALUES(?,?,?)',
                                     (key, seq, recipe[field])).lastrowid
        for bottle, amount, unit, role in lines:
            if not 0 < amount <= 500:
                raise ValueError(name)
            db.execute("""INSERT INTO drink_ingredient
                       (drink_id,ingredient_id,value,unit,manual,step_id) VALUES(?,?,?,?,?,?)""",
                       (key, ids[bottle], amount, {'ml':1,'dash':3}[unit],
                        role != 'pump', steps[role]))
    if __package__:
        from .normalize import apply
    else:
        from normalize import apply
    apply(db)
    if db.execute('PRAGMA foreign_key_check').fetchall():
        raise ValueError('Broken foreign keys')
    db.commit()


def build(source, target):
    with target.open('xb'):
        target.chmod(0o600)
    try:
        with sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True) as original, \
                sqlite3.connect(target) as copy:
            original.backup(copy)
            install(copy)
            copy.execute('VACUUM')
            if copy.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                raise ValueError('Integrity check failed')
    except Exception:
        target.unlink()
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('target', type=Path)
    args = parser.parse_args()
    build(args.source, args.target)
