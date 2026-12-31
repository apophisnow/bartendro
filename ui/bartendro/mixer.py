# -*- coding: utf-8 -*-
import logging
from time import sleep, time
from sqlalchemy import text
from bartendro import db, app
from bartendro import fsm
from bartendro import levels
# What a pump's level_state means, and who is entitled to say. Defined in
# levels.py because it is that module's question now: a sensor sweep is no
# longer the only thing that can answer it. Re-exported here, so the many
# `from bartendro.mixer import LEVEL_OUT` around the tree go on working.
from bartendro.levels import LEVEL_OUT, LEVEL_OK, LEVEL_LOW  # noqa: F401
from bartendro.clean import CleanCycle
from bartendro.pourcomplete import PourCompleteDelay
from bartendro.router.driver import MOTOR_DIRECTION_FORWARD
from bartendro.model.ingredient import Ingredient
from bartendro import substitution, composition
from bartendro.model.dispenser import Dispenser
from bartendro.model.drink_ingredient import DrinkIngredient
from bartendro.model.ingredient_component import IngredientComponent
from bartendro.global_lock import BartendroLock
from bartendro.error import BartendroBrokenError, BartendroCantPourError, BartendroCurrentSenseError, BartendroBusyError  # noqa: F401 -- read as mixer.BartendroBusyError

TICKS_PER_ML = 2.78
CALIBRATE_ML = 60
CALIBRATION_TICKS = TICKS_PER_ML * CALIBRATE_ML

FULL_SPEED = 255
HALF_SPEED = 166
SLOW_DISPENSE_THRESHOLD = 20  # ml
# Absolute failsafe against a corrupt recipe emptying a bottle, not a limit on
# how big a drink may be. Everyday pours are bounded by the max_ingredient_ml
# option instead, which the pour endpoint applies and a batch pour skips.
MAX_DISPENSE = 1000  # ml max dispense per call, per ingredient

# How many times a pump may fail to answer "are you still pouring?" before the
# pour is given up on. Running motors make the line noisy, so a few misses are
# ordinary; an endless run of them means nothing is coming back, and waiting
# forever for a pump that has stopped talking holds the machine open with the
# lock in hand.
MAX_UNANSWERED = 50

# How long a pump may run before it is treated as one that is never going to
# stop on its own.
#
# The board ends a dispense from the interrupt its hall sensor raises and from
# nowhere else, and the firmware has no timeout. So a sensor that reports
# nothing -- a magnet left out after cleaning, a knocked connector, a stalled
# pump -- runs until the power is pulled. That is not hypothetical: it is how
# this machine behaved for an entire evening.
#
# Timed on this machine: about 10 ml/s at full speed, and 4.6 to 4.8 ml/s at
# the half speed normal mode uses throughout -- steady across four pumps and
# volumes from 19 to 44 ml. Flow does not scale with the PWM duty, which is
# why these are measured rather than derived: 166/255 predicts 6.5 ml/s and
# the real figure is a third lower. Two is comfortably under the slowest of
# them, leaving room for a thick syrup or a tired pump, while still catching a
# stuck one in seconds.
#
# Deliberately in millilitres per second rather than ticks: the ceiling is the
# check on the tick maths being wrong, so it must not be computed from the
# same TICKS_PER_ML it is guarding.
MIN_ML_PER_SECOND = 2.0
DISPENSE_GRACE_SECONDS = 5.0

# The backstop, whatever the numbers above say.
#
# No single ingredient may exceed MAX_DISPENSE, and at the rates above 1000 ml
# works out at about 100 s in turbo and about 220 s in normal mode. This sits
# half as long again above the slower of those, so it can never cut short a
# pour the machine was willing to accept -- while still bounding one that has
# gone wrong, including when the per-millilitre estimate has been thrown off
# by a misconfiguration.
MAX_POUR_SECONDS = 360.0

# Fallback only, for a dispenser that will not report its own calibration.
# The real thresholds are per-dispenser, held in the dispenser's EEPROM and set
# from the liquid level admin page. The firmware's own defaults are 90 and 140.
LIQUID_OUT_THRESHOLD = 75
LIQUID_LOW_THRESHOLD = 120

# LEVEL_OUT, LEVEL_OK and LEVEL_LOW were here. They live in levels.py now and
# are imported at the top of this file; see the note there.

log = logging.getLogger('bartendro')


class BartendroLiquidLevelReadError(Exception):
    pass


class Recipe(object):
    ''' Define everything related to dispensing one or more liquids at the same time '''
    def __init__(self):
        self.data = {}
        # Run the pumps at full speed for this one, whatever the bar has set.
        # See _pour_speed: asked for where accuracy is not the point.
        self.fast = False
        self.drink = None   # Use for dispensing drinks
        self.ingredient = None  # Use for dispensing single shots of one ingredient
        # Set only when a particular pump was asked for by name, as the test
        # button on the dispenser screen does. Everything else names an
        # ingredient and lets the mixer pick which bottle of it to use.
        self.dispenser = None
        # Which pump each ingredient actually came out of, by dispenser id,
        # filled in as the pour is planned.
        #
        # The mixer is the only thing that knows. A bar can have two bottles of
        # the same gin plumbed in and exactly one of them pours -- the emptiest
        # first, so one runs dry and can be swapped -- and that choice is made
        # here, inside the lock, from levels read a moment earlier. Anything
        # asking afterwards which pump served a drink would be guessing.
        #
        # Only what actually moved: an ingredient nobody pumps, and a line that
        # came to zero, are not in here.
        self.served_by = {}


class Mixer(object):
    '''The mixer object is the heart of Bartendro. This is where the state of the bot
       is managed, checked if drinks can be made, and actually make drinks. Everything
       else in Bartendro lives for *this* *code*. :) '''

    def __init__(self, driver, mc):
        self.driver = driver
        self.mc = mc
        self.disp_count = self.driver.count()
        self.do_event(fsm.EVENT_START)
        self.err = ""

    def check_levels(self):
        with BartendroLock(app.globals):
            self.do_event(fsm.EVENT_CHECK_LEVELS)

    def _standing_on(self, dispenser):
        """The ingredient on a pump, or None where the pump is bare.

        An empty pump carries `ingredient_id` 0 -- the sentinel `loaded_with`
        writes, since the column is `nullable=False` -- and there is no
        ingredient row 0, so the relationship comes back None. The column is
        what is asked, as everywhere else that asks this: it is the fact, where
        the relationship is a lookup that has to have happened.

        Both callers below built their recipe out of `dispenser.ingredient.id`
        without asking, which on a bare pump read `.id` off that None: a 500
        and a traceback in the log for a state anybody can put the machine in
        by taking a bottle off.
        """
        return dispenser.ingredient if dispenser.ingredient_id else None

    def dispense_shot(self, dispenser, ml):
        ingredient = self._standing_on(dispenser)
        if ingredient is None:
            # Where a test dispense is happy to run a bare pump, a shot is a
            # drink: there is nothing to pour, nothing to charge for and
            # nothing to write in the log against it.
            raise BartendroCantPourError(
                "There is nothing loaded in dispenser %d." % dispenser.id)
        r = Recipe()
        r.data = {ingredient.id: ml}
        r.ingredient = ingredient

        # Published to the state machine only once this thread has the lock.
        #
        # `self.recipe` is one slot on a mixer the whole machine shares, so
        # assigning it before the lock let a pour that was refused overwrite
        # the recipe of the pour that refused it -- which then finished by
        # reading a Drink belonging to a request that had already returned,
        # whose session had gone with it. What the bar saw was a drink poured
        # correctly and reported as a 500, and never written to the pour log.
        with BartendroLock(app.globals):
            self.recipe = r
            self.do_event(fsm.EVENT_MAKE_SHOT)
        return r.served_by

    def dispense_ml(self, dispenser, ml):
        # A bare pump is allowed, and is most of what this is for: run a
        # measured splash through pump 6 to find out which tube in the chain
        # pump 6 actually is, before putting a bottle on it. So the recipe is
        # keyed on 0 -- the same sentinel the pump itself carries -- rather
        # than on an ingredient that is not there.
        #
        # Nothing downstream wants the ingredient. `_state_test_dispense` runs
        # the pump named in `r.dispenser` and uses the key only to say which
        # pump served it, and `levels.drew` already leaves a pump with no
        # vessel alone, there being no bottle to take the millilitres off.
        ingredient = self._standing_on(dispenser)
        r = Recipe()
        r.data = {ingredient.id if ingredient is not None else 0: ml}
        r.ingredient = ingredient
        r.dispenser = dispenser

        with BartendroLock(app.globals):
            self.recipe = r
            self.do_event(fsm.EVENT_TEST_DISPENSE)
        return r.served_by

    def make_drink(self, drink, recipe, fast=False):
        r = Recipe()
        r.data = recipe
        r.drink = drink
        r.fast = fast

        # `drink` is for the record of what was poured -- the log line, and
        # the name in it. Writing the Pour is the caller's job: it knows
        # what was asked for, where this only sees what the pumps were told,
        # and two writers meant the endpoints had to pass None here to avoid
        # being counted twice. Which they did, so every pour was logged as a
        # custom drink with no name against it.
        #
        # What comes back is the other half of that arrangement: which pump
        # served each ingredient, which only the mixer can say, and which the
        # caller cannot work out afterwards because the choice depended on
        # levels read inside the lock.
        #
        # `self.recipe` is assigned inside the lock: see dispense_shot above
        # for what setting it outside cost.
        with BartendroLock(app.globals):
            self.recipe = r
            self.do_event(fsm.EVENT_MAKE_DRINK)
        return r.served_by

    def do_event(self, event):
        cur_state = app.globals.get_state()
        while True:
            next_state = None
            for t_state, t_event, t_next_state in fsm.transition_table:
                if t_state == cur_state and event == t_event:
                    next_state = t_next_state
                    break
            if not next_state:
                log.error("Current state %d, event %d. No next state." % (cur_state, event))
                raise BartendroBrokenError("Bartendro is unable to pour drinks right now. Sorry.")
            # print "cur state: %d event: %d next state: %d" % (cur_state, event, next_state)

            try:
                if next_state == fsm.STATE_PRE_POUR:
                    event = self._state_pre_pour()
                elif next_state == fsm.STATE_CHECK:
                    event = self._state_check()
                elif next_state == fsm.STATE_PRE_SHOT:
                    event = self._state_pre_shot()
                elif next_state == fsm.STATE_READY:
                    event = self._state_ready()
                elif next_state == fsm.STATE_LOW:
                    event = self._state_low()
                elif next_state == fsm.STATE_OUT:
                    event = self._state_out()
                elif next_state == fsm.STATE_HARD_OUT:
                    event = self._state_hard_out()
                elif next_state == fsm.STATE_POURING or next_state == fsm.STATE_POUR_SHOT:
                    event = self._state_pouring()
                elif next_state == fsm.STATE_POUR_DONE:
                    event = self._state_pour_done()
                elif next_state == fsm.STATE_CURRENT_SENSE:
                    event = self._state_current_sense()
                elif next_state == fsm.STATE_ERROR:
                    event = self._state_error()
                elif next_state == fsm.STATE_TEST_DISPENSE:
                    event = self._state_test_dispense()
                else:
                    self._state_error()
                    app.globals.set_state(fsm.STATE_ERROR)
                    log.error("Current state: %d, event %d. Can't find next state." % (cur_state, event))
                    raise BartendroBrokenError("Internal error. Bartendro has had one too many.")

            except BartendroBrokenError:
                self._state_error()
                app.globals.set_state(fsm.STATE_ERROR)
                raise

            except BartendroCantPourError:
                raise

            except BartendroCurrentSenseError as err:
                raise BartendroBrokenError(err)

            cur_state = next_state
            if cur_state in fsm.end_states:
                break

        app.globals.set_state(cur_state)

    def _state_check(self):
        try:
            ll = self._check_liquid_levels()
        except BartendroLiquidLevelReadError:
            raise BartendroBrokenError("Failed to read liquid levels")

        # update the list of drinks we can make
        drinks = self.get_available_drink_list()
        if len(drinks) == 0:
            return fsm.EVENT_LL_HARD_OUT

        if ll == LEVEL_OK:
            return fsm.EVENT_LEVEL_OK

        if ll == LEVEL_LOW:
            return fsm.EVENT_LEVEL_LOW

        return fsm.EVENT_LEVEL_OUT

    def _state_pre_pour(self):
        try:
            ll = self._check_liquid_levels()
        except BartendroLiquidLevelReadError:
            raise BartendroBrokenError("Failed to read liquid levels")

        # update the list of drinks we can make
        drinks = self.get_available_drink_list()
        if len(drinks) == 0:
            raise BartendroCantPourError("Cannot make this drink now.")

        if ll == LEVEL_OK:
            return fsm.EVENT_LEVEL_OK

        if ll == LEVEL_LOW:
            return fsm.EVENT_LEVEL_LOW

        return LEVEL_OUT

    def _state_pre_shot(self):

        if not app.options.use_liquid_level_sensors:
            return fsm.EVENT_LEVEL_OK

        try:
            ll = self._check_liquid_levels()
        except BartendroLiquidLevelReadError:
            raise BartendroBrokenError("Failed to read liquid levels")

        ingredient_id = list(self.recipe.data.keys())[0]
        dispensers = db.session.query(Dispenser).order_by(Dispenser.id).all()
        try:
            # Only to find out whether anything can pour it; a shot refuses
            # solely when every bottle of it is empty, not when the first is.
            self._choose_dispenser(dispensers, ingredient_id)
        except BartendroCantPourError:
            if ll == LEVEL_OK:
                app.globals.set_state(fsm.STATE_OK)
            elif ll == LEVEL_LOW:
                app.globals.set_state(fsm.STATE_LOW)
            elif ll == LEVEL_OUT:
                app.globals.set_state(fsm.STATE_OUT)
            else:
                app.globals.set_state(fsm.STATE_HARD_OUT)
            raise

        return fsm.EVENT_LEVEL_OK

    def _state_ready(self):
        self.driver.set_status_color(0, 1, 0)
        return fsm.EVENT_DONE

    def _state_low(self):
        self.driver.led_idle()
        self.driver.set_status_color(1, 1, 0)
        return fsm.EVENT_DONE

    def _state_out(self):
        self.driver.led_idle()
        self.driver.set_status_color(1, 0, 0)
        return fsm.EVENT_DONE

    # TODO: Make the hard out blink the status led
    def _state_hard_out(self):
        self.driver.led_idle()
        self.driver.set_status_color(1, 0, 0)
        return fsm.EVENT_DONE

    def _state_current_sense(self):
        return fsm.EVENT_DONE

    def _state_error(self):
        self.driver.led_idle()
        self.driver.set_status_color(1, 0, 0)
        return fsm.EVENT_DONE

    def _state_pouring(self):
        self.driver.led_dispense()

        recipe = {}
        size = 0
        log_lines = {}

        # Nothing here asks whether an ingredient is external. It used to skip
        # every one of them outright, which made the flag mean "never pumped"
        # rather than "need not be pumped" -- so a bottle of something marked
        # external could stand on a pump all night and never be reached.
        #
        # What arrives here is what the pour endpoint was asked for, and that
        # is built from the lines the machine said it could pour. An external
        # ingredient nothing is holding never reaches this loop, because it was
        # never offered as one of them.
        dispensers = db.session.query(Dispenser).order_by(Dispenser.id).all()
        for ingredient_id in sorted(self.recipe.data.keys()):
            i = self._choose_dispenser(dispensers, ingredient_id)
            disp = dispensers[i]

            ml = self.recipe.data[ingredient_id]
            if ml <= 0:
                log_lines[i] = "  %-2d %-32s %d ml (not dispensed)" % (i, "%s (%d)" % (disp.ingredient.name, disp.ingredient.id), ml)
                continue

            if ml > MAX_DISPENSE:
                raise BartendroCantPourError("Cannot make drink. Invalid dispense quantity: %d ml. (Max %d ml)" % (ml, MAX_DISPENSE))

            recipe[i] = ml
            # The row id rather than the chain position: it is what a refill
            # and a container point at, and it is what the pour log has to
            # carry to be worth anything later.
            self.recipe.served_by[ingredient_id] = disp.id
            size += ml
            log_lines[i] = "  %-2d %-32s %d ml" % (i, "%s (%d)" % (disp.ingredient.name, disp.ingredient.id), ml)
            self.driver.set_motor_direction(i, MOTOR_DIRECTION_FORWARD)

        self._dispense_recipe(recipe)

        if self.recipe.drink:
            log.info("Made cocktail: %s" % self.recipe.drink.name.name)
        else:
            log.info("Made custom drink:")
        for line in sorted(log_lines.keys()):
            log.info(log_lines[line])
        log.info("%s ml dispensed. done." % size)

        return fsm.EVENT_POUR_DONE

    def _state_test_dispense(self):

        ingredient_id = list(self.recipe.data.keys())[0]
        ml = self.recipe.data[ingredient_id]

        dispensers = db.session.query(Dispenser).order_by(Dispenser.id).all()
        wanted = self.recipe.dispenser
        if wanted is not None:
            # Test runs the pump that was pressed. Looking it up by ingredient
            # instead would run the first bottle of that thing, which is the
            # wrong pump whenever two of them hold the same bottle -- and the
            # point of the test is to watch a particular one turn.
            index = next((i for i, d in enumerate(dispensers) if d.id == wanted.id), None)
        else:
            index = self._choose_dispenser(dispensers, ingredient_id)

        if index is None or not self.driver.has_dispenser(index):
            raise BartendroCantPourError("Cannot test dispenser. Incorrect dispenser.")

        self.recipe.served_by[ingredient_id] = dispensers[index].id
        self._dispense_recipe({index: ml})

        return fsm.EVENT_POUR_DONE

    def _state_pour_done(self):
        # Uploaded now, shown by the idle that PourCompleteDelay sends: a pump
        # that went wrong during this drink should be flashing by the time
        # anybody picks the glass up, but not before the drink-done green.
        self._relight(show=False)
        self.driver.led_complete()
        PourCompleteDelay(self).start()

        return fsm.EVENT_POST_POUR_DONE

    def reset(self):
        self.driver.led_idle()
        app.globals.set_state(fsm.STATE_START)
        self.do_event(fsm.EVENT_START)

    def clean(self):
        CleanCycle(self, "all").clean()

    def clean_right(self):
        CleanCycle(self, "right").clean()

    def clean_left(self):
        CleanCycle(self, "left").clean()

    def liquid_level_test(self, dispenser, threshold):
        if app.globals.get_state() == fsm.STATE_ERROR:
            return
        if not app.options.use_liquid_level_sensors:
            return

        log.info("Start liquid level test: (disp %s thres: %d)" % (dispenser, threshold))

        if not self.driver.update_liquid_levels():
            raise BartendroBrokenError("Failed to update liquid levels")
        sleep(.01)

        level = self.driver.get_liquid_level(dispenser)
        log.info("initial reading: %d" % level)
        if level <= threshold:
            log.info("liquid is out before starting: %d" % level)
            return

        last = -1
        self.driver.start(dispenser)
        while level > threshold:
            if not self.driver.update_liquid_levels():
                raise BartendroBrokenError("Failed to update liquid levels")
            sleep(.01)
            level = self.driver.get_liquid_level(dispenser)
            if level != last:
                log.info("  %d" % level)
            last = level

        self.driver.stop(dispenser)
        log.info("Stopped at level: %d" % level)
        sleep(.1)
        level = self.driver.get_liquid_level(dispenser)
        log.info("motor stopped at level: %d" % level)

    def get_available_drink_list(self):
        if app.globals.get_state() == fsm.STATE_ERROR:
            return []

        can_make = self.mc.get("available_drink_list")
        if can_make:
            return can_make

        # Read in chain order and filter here rather than in SQL, because the
        # row's position *is* the pump it stands for -- a WHERE clause that
        # drops rows renumbers the ones after it, and then a bottle that is
        # merely low would be read against the wrong pump.
        #
        # level_state: 0 out, 1 ok, 2 low -- so "not empty" is 1 or 2. The
        # column used to be called `out`, and when it was renamed this raw SQL
        # was missed, so switching the sensors on took the server down with
        # "no such column: out".
        rows = db.session.query(Dispenser).order_by(Dispenser.id).all()
        ingredients = []
        for i, row in enumerate(rows[:self.disp_count]):
            if not self.driver.has_dispenser(i):
                continue
            # Asked of levels rather than of the sensor setting: a pump
            # carrying a measured vessel can be out on a machine with no
            # sensors at all, and a menu that went on offering it would be
            # offering a drink the pour then refuses.
            if levels.state_of(row) not in (LEVEL_OK, LEVEL_LOW):
                continue
            ingredients.append((row.ingredient_id,))

        # A loaded bottle also answers for the categories above it, so a recipe
        # asking for Whiskey is makeable from the Eagle Rare that is plumbed in.
        # Walking up from what is loaded rather than down from every recipe
        # keeps this to one pass over the dispensers.
        ingredient_dict = {}
        for row in ingredients:
            loaded = db.session.get(Ingredient, row[0])
            if loaded is None:
                continue
            for satisfied in substitution.satisfied_by(loaded):
                ingredient_dict[satisfied] = 1

        # Nobody pumps these, so nothing can be out of them
        sql = text("SELECT id FROM ingredient WHERE external = 1")
        ext_ingredients = db.session.query(text("id")).from_statement(sql).all()
        for row in ext_ingredients:
            ingredient_dict[row[0]] = 1

        # And the ones that are made rather than poured. Sweet and sour counts
        # as available when syrup and a citrus are, so a bar that can make it
        # is offered the sours it can make.
        available = set(ingredient_dict)
        for mix in db.session.query(Ingredient).filter(
                Ingredient.id.in_(db.session.query(IngredientComponent.ingredient_id))).all():
            if composition.can_make(mix, available):
                ingredient_dict[mix.id] = 1

        # Only the lines the pumps were ever going to deliver. A recipe can say
        # a line is somebody's job -- a squeeze of lemon poured in by hand so it
        # sits on top, a dash, a cherry -- and this list is about what the
        # machine is out of, so being out of a thing nobody plumbed in is not a
        # fact about it.
        #
        # `is_dispensable` rather than a rule of our own: it is the same
        # property the menu asks, so the two agree about which lines count.
        # They did not, and the disagreement ran one way -- the menu offered a
        # drink with a by-hand ingredient in it, this list left the drink out,
        # and `_state_pre_pour` refuses every pour while the list is empty. A
        # bar with gin and syrup on the pumps and a lemon on the counter could
        # not pour anything at all, and the refusal named neither the drink nor
        # the lemon.
        rows = (db.session.query(DrinkIngredient)
                .order_by(DrinkIngredient.drink_id, DrinkIngredient.ingredient_id)
                .all())
        from bartendro import preferences
        choices = preferences.policies()
        stock = dict.fromkeys((row[0] for row in ingredients), True)
        wanted = {}
        for line in rows:
            if not line.is_dispensable:
                continue
            rule = choices.get(preferences.PREFIX + str(line.drink_id), {}).get(str(line.ingredient_id))
            key = line.ingredient_id
            if rule and not line.ingredient.external:
                key = -line.id
                if preferences.plan(line.ingredient, stock, 1, rule):
                    ingredient_dict[key] = 1
            wanted.setdefault(line.drink_id, []).append(key)

        # A recipe with nothing to pump is left out rather than counted as one
        # more drink the machine can make: it is a page of instructions, and
        # the question this list answers is what the pumps can still produce.
        can_make = [drink_id for drink_id, ingredients in wanted.items()
                    if self._can_make_drink(ingredients, ingredient_dict)]

        self.mc.set("available_drink_list", can_make)
        return can_make

    # ----------------------------------------
    # Private methods
    # ----------------------------------------

    def _choose_dispenser(self, dispensers, ingredient_id):
        """The one dispenser that pours this ingredient. Index, not id.

        A bar may have two bottles of the same thing plumbed in. Exactly one of
        them pours: asking for 44 ml has to mean 44 ml leaves the machine,
        however many bottles are behind it.

        Which one is picked is a restocking decision. The emptiest bottle goes
        first, so one runs dry and can be swapped, instead of both ending the
        night half full with neither worth changing. A bottle believed empty is
        passed over rather than taking the drink down with it.

        Believed by whom is `levels.state_of`, which used to be asked of the
        sensors and the sensors alone -- so a machine with them switched off,
        which is the default, chose the first bottle of the thing and went on
        choosing it after it had run dry. A pump carrying a measured vessel now
        answers as well. One carrying neither answers OK, which is what leaves
        every machine that tags nothing behaving exactly as it did: the ordering
        below then comes out as the lowest numbered dispenser, which is what
        this returned before there was anything else to ask.
        """
        held = [i for i in range(min(self.disp_count, len(dispensers)))
                if dispensers[i].ingredient_id == ingredient_id
                and self.driver.has_dispenser(i)]
        if not held:
            raise BartendroCantPourError(
                "Cannot make drink. I don't have the required ingredient: %d" % ingredient_id)

        usable = [i for i in held if levels.state_of(dispensers[i]) != LEVEL_OUT]
        if not usable:
            raise BartendroCantPourError(
                "Cannot make drink: Dispenser %s is out of ingredient."
                % " and ".join(str(i + 1) for i in held))

        # LEVEL_LOW ahead of LEVEL_OK on purpose. Ties go to the lower numbered
        # dispenser, so the same bottle keeps being chosen until it is dry
        # rather than the pour wandering between them.
        drain_first = {LEVEL_LOW: 0, LEVEL_OK: 1}
        return min(usable,
                   key=lambda i: (drain_first.get(levels.state_of(dispensers[i]), 2), i))

    def _check_liquid_levels(self):
        """ Ask the dispense to update their own liquid levels and then fetch the levels
            and set the machine state accordingly. """

        if not app.options.use_liquid_level_sensors:
            return LEVEL_OK

        ll_state = LEVEL_OK

        log.info("mixer.check_liquid_levels: check levels")
        # step 1: ask the dispensers to update their liquid levels
        if not self.driver.update_liquid_levels():
            raise BartendroLiquidLevelReadError("Failed to update liquid levels")

        # wait for the dispensers to determine the levels
        sleep(.01)

        # Now ask each dispenser for the actual level
        dispensers = db.session.query(Dispenser).order_by(Dispenser.id).all()

        clear_cache = False
        for i, dispenser in enumerate(dispensers):
            if i >= self.disp_count:
                break
            # An empty position in the chain has no sensor to read, and asking
            # it used to end the sweep -- so an unplugged pump hid the levels
            # of every bottle after it.
            if not self.driver.has_dispenser(i):
                continue

            level = self.driver.get_liquid_level(i)
            if level < 0:
                raise BartendroLiquidLevelReadError("Failed to read liquid levels from dispenser %d" % (i+1))

            # Use this dispenser's own calibration rather than one pair of
            # numbers for the whole machine. The thresholds live in each
            # dispenser's EEPROM and are what the calibration page writes, so
            # comparing against module constants here meant calibrating a
            # dispenser changed what the firmware thought but not what the
            # server decided. Costs one extra round trip per dispenser.
            low_threshold, out_threshold = self.driver.get_liquid_level_thresholds(i)
            if low_threshold < 0 or out_threshold < 0:
                log.warning("dispenser %d would not report its thresholds; "
                            "falling back to the defaults" % (i + 1))
                low_threshold = LIQUID_LOW_THRESHOLD
                out_threshold = LIQUID_OUT_THRESHOLD
            elif out_threshold >= low_threshold:
                # Not fatal -- the checks below still err towards refusing to
                # pour -- but the "low" warning band is unreachable like this,
                # so say so rather than letting it look like it works.
                log.warning("dispenser %d has out(%d) >= low(%d); it will never "
                            "report low, only ok or out"
                            % (i + 1, out_threshold, low_threshold))

            log.info("dispenser %d level: %d (low: %d out: %d, stored: %d)"
                     % (i, level, low_threshold, out_threshold, dispenser.level_state))

            # What the sweep is about to overwrite, so the bar can be told a
            # bottle went low or empty. The same notice the count sends where
            # the sensors are off -- see levels.announce, which decides what is
            # worth saying so that the two paths cannot disagree about it.
            was = dispenser.level_state

            if level <= out_threshold:
                ll_state = LEVEL_OUT
                if dispenser.level_state != LEVEL_OUT:
                    clear_cache = True
                dispenser.level_state = LEVEL_OUT

            elif level <= low_threshold:
                if ll_state == LEVEL_OK:
                    ll_state = LEVEL_LOW

                if dispenser.level_state == LEVEL_OUT:
                    clear_cache = True
                dispenser.level_state = LEVEL_LOW

            else:
                if dispenser.level_state == LEVEL_OUT:
                    clear_cache = True

                dispenser.level_state = LEVEL_OK

            levels.announce(dispenser, was)

        db.session.commit()

        if clear_cache:
            self.mc.delete("top_drinks")
            self.mc.delete("other_drinks")
            self.mc.delete("available_drink_list")
            # A bottle crossed the empty line in one direction or the other,
            # which is the only time the lights need redoing.
            self._relight()

        log.info("Checking levels done. New state: %d" % ll_state)

        return ll_state

    def _pour_speed(self, ml, fast=False):
        """How fast to run a pump for this much liquid.

        A pump overshoots by roughly what it travels between one tick and the
        next, so running it slower buys accuracy at the cost of time. Turbo
        spends that accuracy where it is cheapest -- on the larger amounts,
        where a tick's worth of overshoot is a smaller share of the pour --
        and still creeps through anything small. Normal creeps throughout.

        `fast` is one pour asking for the same trade whatever the bar has set,
        and it is asked for where accuracy is not the point: a glass of water
        handed to somebody who has been turned down. Nobody is measuring it,
        and they are standing there while it creeps out of the pump. It still
        creeps through a small amount, because that rule is about overshoot
        rather than about haste.
        """
        if not (app.options.turbo_mode or fast):
            return HALF_SPEED
        if ml < SLOW_DISPENSE_THRESHOLD:
            return HALF_SPEED
        return FULL_SPEED

    def _speed_for(self, ml):
        """The speed for this much of the pour that is happening now.

        A method rather than the expression inline, so the link between a
        request asking for full speed and a pump being given it is something a
        test can hold: what is left at the call site is one call with no
        decision in it.

        A mixer between pours has no recipe at all -- the slot is filled inside
        the lock when one starts -- and the pumps can be run without one, which
        is how every test of what happens when a pump stops answering reaches
        this. No recipe asks for nothing, which is the machine's own setting.
        """
        pour = getattr(self, 'recipe', None)
        return self._pour_speed(ml, getattr(pour, 'fast', False))

    def _dispense_recipe(self, recipe):
        """Run the pumps and wait for them to finish.

        Everything here is wrapped, because from the first dispense command
        until the last pump reports done, this code is the only thing that
        knows a motor is turning. An error that gets out without stopping
        them leaves the pumps running with nothing anywhere to stop them --
        which is not a hypothetical: a serial read failed mid-pour, the
        exception went straight out through the web request, and the machine
        poured until it was unplugged. The failsafe is not a size limit; it
        is that the stop always happens.
        """
        active_disp = []
        self._started_at = {}
        try:
            self._run_pumps(recipe, active_disp)
        except Exception as err:
            if active_disp:
                names = ", ".join(str(d + 1) for d in active_disp)
                log.error("Pour failed with pumps running on %s: %s", names, err)
                self.driver.emergency_stop(active_disp)
                # Every pump that was running when this went wrong. Stopping a
                # motor does not clear the board's "still pouring" flag, so
                # each of these is stuck until the machine is switched off and
                # on -- which is the one thing a light can usefully say, given
                # the sentence below only reaches whoever pressed the button.
                for disp in active_disp:
                    self.driver.mark_faulted(disp, "stopped mid-dispense by the failsafe")
                # Stopping a pump does not clear the count it was part way
                # through; see _refuse_stuck_pumps.
                log.error("Dispenser(s) %s were stopped mid-dispense and will refuse "
                          "to pour until the machine is switched off and on.", names)
            if isinstance(err, (BartendroBrokenError, BartendroCantPourError,
                                BartendroCurrentSenseError)):
                raise
            # A serial read that failed used to travel all the way out to the
            # web request, past every handler that would have put the machine
            # into its error state.
            log.error("Pour failed: %s", err)
            raise BartendroBrokenError(
                "Something went wrong while pouring and the pumps were stopped: %s" % err)

    def _run_pumps(self, recipe, active_disp):
        self._refuse_stuck_pumps(recipe)
        for disp in recipe:
            if not recipe[disp]:
                continue
            # Rounded, not truncated. Truncating threw away up to a whole
            # tick on every pour, always downwards, so every drink came out
            # very slightly short and a mix shared between pumps lost a little
            # from each part.
            ticks = int(round(recipe[disp] * TICKS_PER_ML))
            speed = self._speed_for(recipe[disp])

            self.driver.set_motor_direction(disp, MOTOR_DIRECTION_FORWARD)
            # Counted as running before the command is judged: a dispense whose
            # acknowledgement was lost or corrupted may have reached the board
            # and started the motor regardless, and a pump that is running has
            # to be stopped whether or not we believe we started it.
            active_disp.append(disp)
            self._started_at[disp] = time()
            if not self.driver.dispense_ticks(disp, ticks, speed):
                raise BartendroBrokenError("Dispense error. Dispense %d ticks, speed %d on dispenser %d failed." % (ticks, speed, disp + 1))

            sleep(.01)

        for disp in active_disp:
            unanswered = 0
            last_answer = None
            # From when this pump was told to go, not from when we got round
            # to watching it. They all run at once, so timing them in turn made
            # the last pump look instant and the first look like it took the
            # whole drink.
            started = self._started_at.get(disp, time())
            deadline = started + _dispense_deadline(recipe.get(disp, 0))
            while True:
                (is_dispensing, over_current) = self.driver.is_dispensing(disp)
                if is_dispensing != last_answer:
                    log.info("Dispenser %d: dispensing=%s over_current=%s after %.1fs",
                             disp + 1, is_dispensing, over_current, time() - started)
                    last_answer = is_dispensing

                # If we get errors here, try again. Running motors can cause noisy comm lines
                if is_dispensing < 0 or over_current < 0:
                    unanswered += 1
                    if unanswered > MAX_UNANSWERED:
                        log.error("Dispenser %d did not answer %d times running. "
                                  "Shutting it off.", disp + 1, unanswered)
                        raise BartendroBrokenError(
                            "Dispenser %d stopped answering while it was pouring." % (disp + 1))
                    log.error("Is dispensing test on dispenser %d failed. Ignoring." % (disp + 1))
                    sleep(.2)
                    continue

                if over_current:
                    raise BartendroCurrentSenseError("One of the pumps did not operate properly. Your drink is broken. Sorry. :(")

                if is_dispensing == 0:
                    log.info("Dispenser %d finished %d ml in %.1fs",
                             disp + 1, recipe.get(disp, 0), time() - started)
                    # A pump that has just poured what it was asked for is
                    # working, whatever it did last time.
                    self.driver.clear_fault(disp)
                    break

                if time() > deadline:
                    log.error("Dispenser %d still reported pouring %d ml after %.1fs. "
                              "Shutting it off.", disp + 1, recipe.get(disp, 0),
                              _dispense_deadline(recipe.get(disp, 0)))
                    raise BartendroBrokenError(
                        "Dispenser %d did not stop on its own after %d ml and was shut "
                        "off. Its flow sensor is probably not reporting -- check that "
                        "pump before using it again." % (disp + 1, recipe.get(disp, 0)))

                sleep(.1)

    def _relight(self, show=True):
        """Put the pump lights back in step with what is known about them.

        Imported here rather than at the top: the view module imports this one.
        Never worth failing anything over -- a light is a light.
        """
        try:
            from bartendro.view.ws.dispenser import show_dispenser_lights
            show_dispenser_lights(show=show)
        except Exception as err:  # noqa: BLE001
            log.warning("Could not relight the dispensers: %s", err)

    def _refuse_stuck_pumps(self, recipe):
        """Refuse before pouring if a pump is stuck mid-dispense.

        Older boards clear their dispensing flag in exactly two places: the
        interrupt that sees its tick target reached, and the current sense
        trip. Stopping the motor does neither -- `set_motor_speed(0)` turns
        the pump off and leaves the flag standing. So a pump stopped part way
        through a pour is left believing it is still pouring, and

            if (dispensing || ticks == 0)
                return;

        means it then ignores every dispense command it is ever given while
        answering "still going" to every question about it. Older firmware requires a
        power cycle to clear that latch. Updated boards clear it on a
        commanded stop or router reset. Restarting the server alone is
        no guarantee that the motor has stopped.

        Found the hard way. An interrupted pour left two pumps like this, the
        next pour waited on them forever, stopping that one left a third the
        same way, and the machine quietly lost a pump at a time until it was
        switched off and on. Asking first turns that into a sentence saying
        what to do.
        """
        stuck = []
        for disp in sorted(recipe):
            if not recipe[disp]:
                continue
            try:
                dispensing, _over_current = self.driver.is_dispensing(disp)
            except Exception:  # noqa: BLE001 -- a check must not break the pour
                continue
            if dispensing == 1:
                stuck.append(disp)

        if stuck:
            names = ", ".join(str(d + 1) for d in stuck)
            log.error("Refusing to pour: dispenser(s) %s still report an unfinished "
                      "dispense from an earlier pour.", names)
            # Flashing red is the only part of this a person standing at the
            # machine can act on: the sentence goes to whoever pressed the
            # button, and the light says which bottle it is about.
            for disp in stuck:
                self.driver.mark_faulted(disp, "stuck mid-dispense from an earlier pour")
            self._relight()
            raise BartendroCantPourError(
                "Dispenser %s did not finish an earlier pour and is still counting it. "
                "Inspect the pump, then reset it in Maintenance. If the fault persists "
                "on older boards, turn the machine off and on again." % names)

    @staticmethod
    def _can_make_drink(ingredients, ingredient_dict):
        ok = True
        for ingredient in ingredients:
            if ingredient not in ingredient_dict:
                ok = False
        return ok


def _dispense_deadline(ml):
    """How long to let a pump run before deciding it is never going to stop."""
    return min(DISPENSE_GRACE_SECONDS + float(ml) / MIN_ML_PER_SECOND, MAX_POUR_SECONDS)
