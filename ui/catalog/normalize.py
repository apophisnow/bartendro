"""Apply reviewed category edges and preferences to the 120-drink collection."""
import json
from pathlib import Path

# Classification is independent of permission to pour as the parent.
FAMILIES = {
    'Whiskey': (['Bourbon', 'Rye Whiskey', 'Irish Whiskey', 'Scotch Whisky'], []),
    'Scotch Whisky': (['Blended Scotch'], ['Islay Single Malt']),
    'Orange Liqueur': (['Triple Sec', 'Orange Curaçao'], []),
    'Brandy': (['Cognac'], ['Apple Brandy', 'Apricot Brandy', 'Peach Brandy', 'Cherry Brandy', 'Calvados']),
    'Vodka': ([], ['Citrus Vodka', 'Vanilla Vodka', 'Vodka, Bacon Infused', 'Vodka, Blavad Black']),
    'Gin': ([], ['Old Tom Gin']),
    'Tequila': ([], ['Tequila, Coffee Infused', 'Tequila, Jalapeño Infused']),
    'Sparkling Wine': (['Champagne', 'Prosecco'], []),
    'Port': (['Tawny Port'], []),
    'Creme de Cacao': (['White Crème de Cacao', 'Brown Crème de Cacao'], []),
    'Creme de Menthe': (['White Crème de Menthe', 'Green Crème de Menthe'], []),
    'Rum, Dark': ([], ['Goslings Black Seal Rum', 'Blackstrap Rum', 'Dark Jamaican Rum']),
    'Aged Rum': (['Aged Jamaican Rum'], []),
    'Rum, Light': ([], ['Overproof White Jamaican Rum']),
    'Triple Sec': (['Cointreau'], []),
    'Orange Curaçao': ([], ['Grand Marnier']),
}


def apply(db):
    recipes = json.loads(Path(__file__).with_name('recipes.json').read_text())
    ids = {name.strip(): key for key, name in db.execute('select id,name from ingredient')}
    for category, strength in [('Orange Liqueur', 30), ('Scotch Whisky', 40)]:
        if category not in ids:
            ids[category] = db.execute('''insert into ingredient
                (name, brand, desc, abv, type, external, exclude_from_shots)
                values (?, '', '', ?, 1, 0, 0)''', (category, strength)).lastrowid
    for parent, (allowed, blocked) in FAMILIES.items():
        for child in allowed + blocked:
            if child in ids and parent in ids:
                db.execute('''update ingredient set parent_id=?,can_substitute=?
                              where id=? and coalesce(parent_id,0)=0''',
                           (ids[parent], child in allowed, ids[child]))
    for name, recipe in recipes.items():
        for category, product in recipe.get('preferences', {}).items():
            if product not in ids or category not in ids:
                continue
            for (key,) in db.execute('''select d.id from drink d join drink_name n on d.name_id=n.id
                                        where n.name=? and d.id between 1001 and 1120''', (name,)):
                option = 'recipe_choices_' + str(key)
                if db.execute('select 1 from option where key=?', (option,)).fetchone():
                    continue
                db.execute('update drink_ingredient set ingredient_id=? where drink_id=? and ingredient_id=?',
                           (ids[category], key, ids[product]))
                db.execute('insert into option(key,value) values(?,?)', (option, json.dumps({
                    str(ids[category]): dict(mode='prefer', preferred=ids[product], alternatives=[])})))
