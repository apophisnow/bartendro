# -*- coding: utf-8 -*-
from sqlalchemy import func, asc
from operator import itemgetter
from bartendro import app, db
from flask import Flask, request, redirect, render_template
from flask_login import login_required
from bartendro.model.drink import Drink
from bartendro.model.ingredient import Ingredient
from bartendro.model.dispenser import Dispenser
from bartendro.model.drink_ingredient import DrinkIngredient
from bartendro.model.drink_name import DrinkName

@app.route('/admin/drink')
@login_required
def admin_drink_new():
    drinks = db.session.query(Drink).join(DrinkName).filter(Drink.name_id == DrinkName.id) \
                                 .order_by(asc(func.lower(DrinkName.name))).all()

    ingredients = db.session.query(Ingredient).order_by(asc(func.lower(Ingredient.name))).all()
    ingredient_list = [(b.id, b.name) for b in ingredients] 
    dispensers = db.session.query(Dispenser).order_by(Dispenser.id).all()
    return render_template("admin/drink", options=app.options, 
                                          title="Drinks",
                                          ingredient_list=ingredient_list,
                                          drinks=drinks,
                                          dispensers=dispensers,
                                          count=app.driver.count())
