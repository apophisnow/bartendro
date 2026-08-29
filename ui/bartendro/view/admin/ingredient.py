# -*- coding: utf-8 -*-
from bartendro import app, db
from sqlalchemy import func, asc
from flask import Flask, request, redirect, render_template
from flask_login import login_required
from bartendro.model.drink import Drink
from bartendro.model.ingredient import Ingredient
from bartendro.model.ingredient_group import IngredientGroup
from bartendro.form.ingredient import IngredientForm

@app.route('/admin/ingredient')
@login_required
def admin_ingredient():
    form = IngredientForm(request.form)
    ingredients = Ingredient.query.order_by(asc(func.lower(Ingredient.name)))
    return render_template("admin/ingredient", options=app.options, ingredients=ingredients, form=form, title="Ingredient")

@app.route('/admin/ingredient/edit/<id>')
@login_required
def admin_ingredient_edit(id):
    saved = int(request.args.get('saved', "0"))
    ingredient = Ingredient.query.filter_by(id=int(id)).first()
    form = IngredientForm(obj=ingredient)
    ingredients = Ingredient.query.order_by(asc(func.lower(Ingredient.name)))
    return render_template("admin/ingredient", options=app.options, ingredient=ingredient, ingredients=ingredients, form=form, title="Ingredient", saved=saved)

@app.route('/admin/ingredient/save', methods=['POST'])
@login_required
def admin_ingredient_save():

    cancel = request.form.get("cancel")
    if cancel: return redirect('/admin/ingredient')

    form = IngredientForm(request.form)
    if request.method == 'POST' and form.validate():
        id = int(request.form.get("id") or '0')
        if id:
            ingredient = Ingredient.query.filter_by(id=int(id)).first()
            ingredient.update(form.data)
        else:
            ingredient = Ingredient(data=form.data)
            db.session.add(ingredient)

        db.session.commit()
        mc = app.mc
        mc.delete("top_drinks")
        mc.delete("other_drinks")
        mc.delete("available_drink_list")
        return redirect('/admin/ingredient/edit/%d?saved=1' % ingredient.id)

    ingredients = Ingredient.query.order_by(asc(func.lower(Ingredient.name)))
    return render_template("admin/ingredient", options=app.options, ingredients=ingredients, form=form, title="")
