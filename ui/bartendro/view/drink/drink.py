# -*- coding: utf-8 -*-
from bartendro import app, db
from flask import Flask, request, render_template
from bartendro.model.drink import Drink
from bartendro.model.drink_ingredient import DrinkIngredient
from bartendro.model.custom_drink import CustomDrink
from bartendro.model.ingredient import Ingredient, ingredient_types
from bartendro.model.ingredient import INGREDIENT_TYPE_UNKNOWN, INGREDIENT_TYPE_ALCOHOL, INGREDIENT_TYPE_TART, INGREDIENT_TYPE_SWEET
from bartendro.model.ingredient_group import IngredientGroup
from bartendro.model.ingredient_group_member import IngredientGroupMember
from bartendro.model.drink_name import DrinkName
from bartendro.model.dispenser import Dispenser
from bartendro import constant 

@app.route('/drink/<int:id>')
def normal_drink(id):
    return drink(id, 0)

@app.route('/drink/<int:id>/go')
def lucky_drink(id):
    return drink(id, 1)

def drink(id, go):
    """If go is True, tell the web page to pour the drink right away. No dallying!"""

    # can we make this drink??
    can_make = id in app.mixer.get_available_drink_list()

    drink = db.session.query(Drink) \
                          .filter(Drink.id == id) \
                          .first() 

    ingredients = db.session.query(Ingredient) \
                          .join(DrinkIngredient.ingredient) \
                          .filter(DrinkIngredient.drink_id == drink.id)

    custom_drink = db.session.query(CustomDrink) \
                          .filter(drink.id == CustomDrink.drink_id) \
                          .first()
    drink.process_ingredients()

    has_non_alcohol = False
    has_alcohol = False
    has_sweet = False
    has_tart = False
    show_sobriety = 0 #drink.id == 46
    for ingredient in ingredients:
        if ingredient.type == INGREDIENT_TYPE_ALCOHOL: 
            has_alcohol = True
        else:
            has_non_alcohol = True
        if ingredient.type == INGREDIENT_TYPE_SWEET: has_sweet = True
        if ingredient.type == INGREDIENT_TYPE_TART: has_tart = True

    show_sweet_tart = has_sweet and has_tart
    show_strength = has_alcohol and has_non_alcohol

    if not custom_drink:
        return render_template("drink/index", 
                               drink=drink, 
                               options=app.options,
                               title=drink.name.name,
                               is_custom=0,
                               show_sweet_tart=show_sweet_tart,
                               show_sobriety=show_sobriety,
                               can_change_strength=show_strength,
                               go=go,
                               can_make=can_make)

    dispensers = db.session.query(Dispenser).all()
    disp_ingredients = {}
    for dispenser in dispensers:
        disp_ingredients[dispenser.ingredient_id] = 1

    ingredient_group = db.session.query(IngredientGroup) \
                          .join(DrinkIngredient, DrinkIngredient.ingredient_id == IngredientGroup.abstract_ingredient_id) \
                          .join(IngredientGroupMember) \
                          .filter(Drink.id == id) \
                          .first()

    filtered = []
    for bgb in ingredient_group.ingredient_group_members:
        try:
            dummy = disp_ingredients[bgb.ingredient_id]
            filtered.append(bgb)
        except KeyError:
            pass

    ingredient_group.ingredient_group_members = sorted(filtered, key=lambda ingredient: ingredient.sequence ) 
    return render_template("drink/index", 
                           drink=drink, 
                           options=app.options,
                           title=drink.name.name,
                           is_custom=1,
                           custom_drink=drink.custom_drink[0],
                           ingredient_group=ingredient_group,
                           show_sweet_tart=show_sweet_tart,
                           show_sobriety=show_sobriety,
                           can_change_strength=show_strength,
                           go=go,
                           can_make=can_make)

@app.route('/drink/sobriety')
def drink_sobriety():
    return render_template("drink/sobriety")
