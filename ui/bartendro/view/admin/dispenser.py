# -*- coding: utf-8 -*-
from sqlalchemy import func, asc
import memcache
from bartendro import app, db
from flask import Flask, request, redirect, render_template
from flask_login import login_required
from wtforms import Form, SelectField, IntegerField, validators
from bartendro.model.drink import Drink
from bartendro.model.ingredient import Ingredient
from bartendro.model.dispenser import Dispenser
from bartendro.form.dispenser import DispenserForm
from bartendro.mixer import CALIBRATE_ML
from operator import itemgetter
from bartendro import fsm
from bartendro.mixer import LEVEL_OK

@app.route('/admin')
@login_required
def dispenser():
    driver = app.driver
    count = driver.count()

    saved = int(request.args.get('saved', "0"))
    updated = int(request.args.get('updated', "0"))

    class F(DispenserForm):
        pass

    dispensers = db.session.query(Dispenser).order_by(Dispenser.id).all()
    ingredients = db.session.query(Ingredient).order_by(Ingredient.id).all()
    ingredient_list = [(b.id, b.name) for b in ingredients]
    sorted_ingredient_list = sorted(ingredient_list, key=itemgetter(1))

    if app.options.use_liquid_level_sensors:
        states = [dispenser.level_state for dispenser in dispensers]
    else:
        states = [LEVEL_OK for dispenser in dispensers]

    kwargs = {}
    fields = []
    for i in range(1, 17):
        dis = "dispenser%d" % i
        actual = "actual%d" % i
        setattr(F, dis, SelectField("%d" % i, choices=sorted_ingredient_list)) 
        setattr(F, actual, IntegerField(actual, [validators.NumberRange(min=1, max=100)]))
        kwargs[dis] = "1" # string of selected ingredient
        fields.append((dis, actual))

    form = F(**kwargs)
    for i, dispenser in enumerate(dispensers):
        form["dispenser%d" % (i + 1)].data = "%d" % ingredient_list[dispenser.ingredient_id - 1][0]
        form["actual%d" % (i + 1)].data = dispenser.level_reading

    bstate = app.globals.get_state()
    error = False
    if bstate == fsm.STATE_START:
        state = "Bartendro is starting up."
    elif bstate == fsm.STATE_READY:
        state = "Bartendro is ready!"
    elif bstate == fsm.STATE_LOW:
        state = "Bartendro is ready, but one or more ingredients is low!"
    elif bstate == fsm.STATE_OUT:
        state = "Bartendro is ready, but one or more ingredients is out!"
    elif bstate == fsm.STATE_HARD_OUT:
        state = "Bartendro cannot make any drinks from the available ingredient!"
    elif bstate == fsm.STATE_ERROR:
        state = "Bartendro is out of commission. Please reset Bartendro!"
        error = True
    else:
        state = "Bartendro is in bad state: %d" % bstate

    avail_drinks = app.mixer.get_available_drink_list()
    return render_template("admin/dispenser", 
                           title="Dispensers",
                           calibrate_ml=CALIBRATE_ML, 
                           form=form, count=count, 
                           fields=fields, 
                           saved=saved,
                           state=state,
                           error=error,
                           updated=updated,
                           num_drinks=len(avail_drinks),
                           options=app.options,
                           dispenser_version=driver.dispenser_version,
                           states=states)

@app.route('/admin/save', methods=['POST'])
@login_required
def save():
    cancel = request.form.get("cancel")
    if cancel: return redirect('/admin/dispenser')

    form = DispenserForm(request.form)
    if request.method == 'POST' and form.validate():
        dispensers = db.session.query(Dispenser).order_by(Dispenser.id).all()
        for dispenser in dispensers:
            try:
                dispenser.ingredient_id = request.form['dispenser%d' % dispenser.id]
                #dispenser.level_reading = request.form['actual%d' % dispenser.id]
            except KeyError:
                continue
        db.session.commit()

        mc = app.mc
        mc.delete("top_drinks")
        mc.delete("other_drinks")
        mc.delete("available_drink_list")

    app.mixer.check_levels()
    return redirect('/admin?saved=1')
