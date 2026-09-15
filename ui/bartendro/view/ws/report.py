# -*- coding: utf-8 -*-
"""What the machine has poured, and what it is doing now.

Both read from what is already on the disk here. Pour history is kept locally
and answered locally, so the reports work with nothing else running and
whatever reads them next -- a dashboard, a home automation box -- is getting a
copy rather than the only record.
"""
import json
import os
import platform
import time

from flask import request
from werkzeug.exceptions import BadRequest
from sqlalchemy import text

from bartendro import app, db
from bartendro.model.pour import Pour
from spectree import Response as Spec
from bartendro.spec import api
from bartendro.auth import staff_required
from bartendro.schema import (PourReport, Tally, DrinkTally, IngredientTally,
                              DayTally, Trending, TrendingDrink, DebugInfo,
                              DebugCounts, DebugSystem)
from bartendro.view.ws.misc import STATE_NAMES

# How much of the log to hand over. Enough to see a failure and what led to it,
# short enough to send to a phone over the machine's own access point.
LOG_LINES = 400

DEFAULT_TRENDING_HOURS = 24


def _window():
    """The period a report covers, from either shape of request.

    `hours` for a rolling window, `begin` and `end` for a fixed one. Seconds
    since the epoch throughout, which is what the logs store and what anything
    reading this can convert without knowing the machine's timezone.
    """
    now = int(time.time())

    hours = request.args.get('hours')
    if hours is not None:
        try:
            hours = int(hours)
        except ValueError:
            raise ValueError("hours must be a whole number")
        if hours < 0:
            raise ValueError("hours cannot be negative")
        # Zero means everything, which is how the old trending page read it.
        return (0 if hours == 0 else now - hours * 3600), now

    def stamp(name, fallback):
        raw = request.args.get(name)
        if raw is None:
            return fallback
        try:
            return int(raw)
        except ValueError:
            raise ValueError("%s must be seconds since the epoch" % name)

    begin = stamp('begin', now - DEFAULT_TRENDING_HOURS * 3600)
    end = stamp('end', now)
    if end < begin:
        raise ValueError("end is before begin")
    return begin, end


def _rows(sql, **params):
    return db.session.execute(text(sql), params).all()


@app.route('/ws/reports/pours')
@staff_required
@api.validate(resp=Spec(HTTP_200=PourReport))
def ws_report_pours():
    """Everything poured in a period, by drink, by ingredient and by day.

    Body: {begin, end, drinks: {...}, shots: {...}, top_drinks: [...],
           top_ingredients: [...], by_day: [...]}

    Shots are counted apart from drinks rather than folded in. They are poured
    through a different path and asking "how many drinks" should not quietly
    include fifteen test shots from stocking the machine.
    """
    try:
        begin, end = _window()
    except ValueError as err:
        raise BadRequest(str(err))

    # A pour made to a recipe is a drink; one without is a shot or a custom
    # mix, counted apart so that "how many drinks" is not fifteen test shots
    # from stocking the machine. Told apart by the name rather than the id:
    # deleting a recipe clears the id, and a Martini that was served is still a
    # Martini that was served.
    drinks = _rows(
        "SELECT COUNT(*) AS n, COALESCE(SUM(size_ml), 0) AS ml FROM pour "
        "WHERE drink_name != '' AND time >= :begin AND time <= :end",
        begin=begin, end=end)[0]
    shots = _rows(
        "SELECT COUNT(*) AS n, COALESCE(SUM(size_ml), 0) AS ml FROM pour "
        "WHERE drink_name = '' AND time >= :begin AND time <= :end",
        begin=begin, end=end)[0]

    # Grouped by the name the pour was given at the time, not by joining to the
    # recipe: a recipe that has since been renamed or deleted still shows what
    # it did that night. The id comes along where it still resolves, so the UI
    # can link to a drink that is still on the menu. 0 where it cannot: the
    # recipe has been deleted, and 0 is how an absent id is written everywhere
    # else here.
    top_drinks = _rows("""
        SELECT COALESCE(MAX(p.drink_id), 0) AS id, p.drink_name AS name,
               COUNT(p.id) AS n, COALESCE(SUM(p.size_ml), 0) AS ml
          FROM pour p
         WHERE p.drink_name != ''
           AND p.time >= :begin AND p.time <= :end
      GROUP BY p.drink_name
      ORDER BY n DESC, p.drink_name ASC
    """, begin=begin, end=end)

    # What actually left the bottles -- read from what the pumps were told,
    # rather than worked out from the recipes as they stand now. It counts the
    # bottle that poured, so a night of substitutions says Buffalo Trace where
    # the recipe said Eagle Rare, which is what restocking needs to know.
    #
    # This used to join the log to drink_ingredient, so editing a recipe
    # rewrote the past; and every drink ingredient came back as zero
    # millilitres, because the old log kept a total and nothing else.
    #
    # The cost alongside it works the same way and for the same reason: the
    # price written on the line is what that pour actually cost, and the
    # bottle's current price is the fallback for a line recorded before costs
    # were kept. `unpriced` counts the lines neither could answer for, so a
    # sum over half the evening is never presented as the bill.
    top_ingredients = _rows("""
        SELECT i.id AS id, i.name AS name,
               COUNT(DISTINCT pi.pour_id) AS n, COALESCE(SUM(pi.ml), 0) AS ml,
               COALESCE(SUM(COALESCE(
                   pi.cost,
                   CASE WHEN i.bottle_ml > 0 AND i.bottle_cost > 0
                        THEN pi.ml * i.bottle_cost / i.bottle_ml END,
                   0)), 0) AS cost,
               SUM(CASE WHEN pi.cost IS NULL
                         AND NOT (i.bottle_ml > 0 AND i.bottle_cost > 0)
                        THEN 1 ELSE 0 END) AS unpriced
          FROM pour_ingredient pi
          JOIN pour p ON p.id = pi.pour_id
          JOIN ingredient i ON i.id = pi.ingredient_id
         WHERE p.time >= :begin AND p.time <= :end
      GROUP BY i.id, i.name
      ORDER BY n DESC, i.name ASC
    """, begin=begin, end=end)

    by_day = _rows("""
        SELECT DATE(time, 'unixepoch', 'localtime') AS day,
               COUNT(*) AS n, COALESCE(SUM(size_ml), 0) AS ml
          FROM pour
         WHERE drink_name != '' AND time >= :begin AND time <= :end
      GROUP BY day
      ORDER BY day ASC
    """, begin=begin, end=end)

    return PourReport(
        begin=begin,
        end=end,
        drinks=Tally(count=drinks.n, volume_ml=int(drinks.ml)),
        shots=Tally(count=shots.n, volume_ml=int(shots.ml)),
        top_drinks=[DrinkTally(drink_id=r.id, name=r.name,
                               count=r.n, volume_ml=int(r.ml)) for r in top_drinks],
        top_ingredients=[IngredientTally(ingredient_id=r.id, name=r.name,
                                         count=int(r.n), volume_ml=int(r.ml),
                                         cost=round(float(r.cost), 2),
                                         cost_known=not int(r.unpriced))
                         for r in top_ingredients],
        by_day=[DayTally(date=r.day, count=r.n, volume_ml=int(r.ml)) for r in by_day],
        cost=round(sum(float(r.cost) for r in top_ingredients), 2),
        cost_known=all(not int(r.unpriced) for r in top_ingredients),
    )


@app.route('/ws/trending')
@api.validate(resp=Spec(HTTP_200=Trending))
def ws_trending():
    """What has been poured lately, for a screen nobody is logged into.

    A deliberately narrow view of the same history: which drinks, how many
    times, and nothing else. The full report needs a login because volumes and
    ingredient totals say how the bar is stocked and how hard the night went;
    "the Negroni is going well" says nothing anyone minds a guest seeing.
    """
    try:
        begin, end = _window()
    except ValueError as err:
        raise BadRequest(str(err))

    rows = _rows("""
        SELECT COALESCE(MAX(p.drink_id), 0) AS id, p.drink_name AS name,
               COUNT(p.id) AS n
          FROM pour p
         WHERE p.drink_name != ''
           AND p.time >= :begin AND p.time <= :end
      GROUP BY p.drink_name
      ORDER BY n DESC, p.drink_name ASC
         LIMIT 20
    """, begin=begin, end=end)

    return Trending(
        begin=begin,
        end=end,
        drinks=[TrendingDrink(drink_id=r.id, name=r.name, count=r.n) for r in rows],
    )


@app.route('/ws/debug')
@staff_required
@api.validate(resp=Spec(HTTP_200=DebugInfo))
def ws_debug():
    """The machine's own account of itself, for when it is misbehaving.

    Gathered rather than computed: each part is wrapped, because the reason
    someone is on this page is usually that something here is broken, and a
    page that cannot render because the driver is unreachable is the one
    failure it must not have.
    """
    def attempt(fn, otherwise=None):
        try:
            return fn()
        except Exception as err:  # noqa: BLE001 -- the point is to report it
            return otherwise if otherwise is not None else "unavailable: %s" % err

    log_path = os.path.join(app.root_path, '..', 'logs', 'bartendro.log')

    def tail():
        with open(log_path, 'r', errors='replace') as handle:
            return "".join(handle.readlines()[-LOG_LINES:])

    return DebugInfo(
        version=attempt(_version, ''),
        state=attempt(lambda: STATE_NAMES.get(app.globals.get_state(), 'unknown')),
        startup_error=getattr(app, 'startup_err', '') or '',
        software_only=bool(getattr(app, 'software_only', 0)),
        dispensers=attempt(lambda: app.driver.found(), 0),
        dispenser_positions=attempt(lambda: app.driver.count(), 0),
        startup_log=attempt(lambda: app.driver.get_startup_log(), ''),
        log=attempt(tail),
        log_path=os.path.normpath(log_path),
        counts=DebugCounts(**attempt(_counts, {})),
        system=DebugSystem(**attempt(_system, {})),
    )


def _version():
    path = os.path.join(app.root_path, '..', 'version.txt')
    with open(path) as handle:
        return handle.read().strip()


def _counts():
    """Drinks against everything else. A pour with no name is the everything
    else: a shot, or a custom mix somebody built by hand."""
    return {
        'drinks_poured': db.session.query(Pour).filter(Pour.drink_name != '').count(),
        'shots_poured': db.session.query(Pour).filter(Pour.drink_name == '').count(),
    }


def _system():
    out = {
        'hostname': platform.node(),
        'python': platform.python_version(),
        'platform': platform.platform(),
    }
    try:
        with open('/proc/uptime') as handle:
            out['uptime_seconds'] = int(float(handle.read().split()[0]))
    except Exception:
        pass
    try:
        out['load'] = [round(x, 2) for x in os.getloadavg()]
    except Exception:
        pass
    try:
        stat = os.statvfs(app.root_path)
        out['disk_free_mb'] = int(stat.f_bavail * stat.f_frsize / 1048576)
    except Exception:
        pass
    return out
