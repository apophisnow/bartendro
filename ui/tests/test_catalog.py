"""The image ships this exact file, including the account setup state."""
import json
from pathlib import Path
import sqlite3

UI = Path(__file__).resolve().parents[1]


def test_catalog():
    recipes = json.loads((UI / 'catalog/recipes.json').read_text())
    assert len(recipes) == 120
    assert sum(bool(r['featured']) for r in recipes.values()) == 24
    assert {r['rank'] for r in recipes.values()} == set(range(51))
    assert sum('iba-world.com/' in r['reference'] for r in recipes.values()) == 102
    db = sqlite3.connect((UI / 'bartendro.db.default').as_uri() + '?mode=ro', uri=True)
    assert not db.execute('pragma foreign_key_check').fetchall()
    assert db.execute('pragma integrity_check').fetchone() == ('ok',)
    assert db.execute('select count(*) from user where password_hash is not null').fetchone() == (0,)
    assert db.execute('select count(*) from pour').fetchone() == (0,)
    assert db.execute("select value from option where key='standard_pour_ml'").fetchall() == [('0',)]
    rows = db.execute("""select d.id,n.name,d.popular,d.steps_before_pour,s.name,d.desc
                         from drink d join drink_name n on n.id=d.name_id
                         join drink_style s on s.id=d.style_id""").fetchall()
    assert len(rows) == len(recipes)
    for key,name,featured,split,section,desc in rows:
        r = recipes[name]
        assert (featured, split, section, desc) == (bool(r['featured']), 1, r['section'], r['flavour'])
        steps = db.execute('select text from drink_step where drink_id=? order by seq', (key,))
        assert [s for s, in steps] == [r['prepare'], r['finish']]
        lines = db.execute("""select trim(i.name),l.value,l.unit,l.manual,s.seq
                              from drink_ingredient l join ingredient i on l.ingredient_id=i.id
                              left join drink_step s on s.id=l.step_id and s.drink_id=l.drink_id
                              where l.drink_id=? order by l.id""", (key,)).fetchall()
        assert lines == [(n,v,1 if unit=='ml' else 3,role!='pump',
                          {'before':1,'after':2,'pump':None}[role])
                         for n,v,unit,role in r['ingredients']], name
        for bottle,ml,unit,manual,seq in lines:
            if bottle in ('Prosecco','Tonic Water','Ginger Beer','Champagne','Soda Water',
                          'Cola','Cream','Pasteurized Egg White','Hot Coffee') or unit == 3:
                assert manual and seq, (name,bottle)


def test_preferred_categories_preserve_the_reference_products():
    db = sqlite3.connect((UI / 'bartendro.db.default').as_uri() + '?mode=ro', uri=True)
    edges = {child.strip(): (parent.strip(), allowed) for child, parent, allowed in db.execute(
        """select c.name,p.name,c.can_substitute from ingredient c
           join ingredient p on p.id=c.parent_id""")}
    assert edges['Cointreau'] == ('Triple Sec', 1)
    assert edges['Bourbon'] == ('Whiskey', 1)
    assert edges['Citrus Vodka'] == ('Vodka', 0)
    rules = db.execute("select key,value from option where key glob 'recipe_choices_*'").fetchall()
    preferences = [(key, k, r) for key, payload in rules
                   for k, r in json.loads(payload).items() if r['mode'] == 'prefer']
    assert len(preferences) == 4
    for key, category, rule in preferences:
        assert rule['mode'] == 'prefer'
        assert db.execute("""select c.name,p.name from drink_ingredient l
            join ingredient c on l.ingredient_id=c.id join ingredient p on p.parent_id=c.id
            where l.drink_id=? and c.id=? and p.id=?""",
                          (key.split('_')[-1], category, rule['preferred'])).fetchone() == (
                              'Triple Sec', 'Cointreau')


def test_all_reviewed_guest_choices_are_exact_and_present():
    db = sqlite3.connect((UI / 'bartendro.db.default').as_uri() + '?mode=ro', uri=True)
    recipes = json.loads((UI / 'catalog/recipes.json').read_text())
    choices = json.loads((UI / 'catalog/guest_choices.json').read_text())
    names = dict(db.execute('select id,trim(name) from ingredient'))
    expected = {(key, i): choices[i] for key, recipe in enumerate(recipes.values(), 1001)
                for i, _, _, stage in recipe['ingredients'] if i in choices and stage == 'pump'}
    actual = {(int(key.split('_')[-1]), names[int(i)]): [names[n] for n in rule['guest_alternatives']]
              for key, value in db.execute("select key,value from option where key glob 'recipe_choices_*'")
              for i, rule in json.loads(value).items() if rule.get('guest_alternatives')}
    assert actual == expected
    assert len(actual) == 36
    assert len({key for key, _ in actual}) == 31
