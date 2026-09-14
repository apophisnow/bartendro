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
from flask_login import login_required
from werkzeug.exceptions import BadRequest
from sqlalchemy import text

from bartendro import app, db
from bartendro.model.drink_log import DrinkLog
from bartendro.model.shot_log import ShotLog
from spectree import Response as Spec
from bartendro.spec import api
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
@login_required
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

    drinks = _rows(
        "SELECT COUNT(*) AS n, COALESCE(SUM(size), 0) AS ml FROM drink_log "
        "WHERE time >= :begin AND time <= :end", begin=begin, end=end)[0]
    shots = _rows(
        "SELECT COUNT(*) AS n, COALESCE(SUM(size), 0) AS ml FROM shot_log "
        "WHERE time >= :begin AND time <= :end", begin=begin, end=end)[0]

    top_drinks = _rows("""
        SELECT d.id AS id, n.name AS name,
               COUNT(l.id) AS n, COALESCE(SUM(l.size), 0) AS ml
          FROM drink_log l
          JOIN drink d ON d.id = l.drink_id
          JOIN drink_name n ON n.id = d.name_id
         WHERE l.time >= :begin AND l.time <= :end
      GROUP BY d.id, n.name
      ORDER BY n DESC, n.name ASC
    """, begin=begin, end=end)

    # What actually left the bottles: a drink's lines, weighted by how often it
    # was made, plus any shots of the same thing. Answers the restocking
    # question that counting drinks does not.
    top_ingredients = _rows("""
        SELECT i.id AS id, i.name AS name, SUM(x.n) AS n, SUM(x.ml) AS ml
          FROM (
                SELECT di.ingredient_id AS ingredient_id,
                       COUNT(l.id) AS n, 0 AS ml
                  FROM drink_log l
                  JOIN drink_ingredient di ON di.drink_id = l.drink_id
                 WHERE l.time >= :begin AND l.time <= :end
              GROUP BY di.ingredient_id
                 UNION ALL
                SELECT s.ingredient_id AS ingredient_id,
                       COUNT(s.id) AS n, COALESCE(SUM(s.size), 0) AS ml
                  FROM shot_log s
                 WHERE s.time >= :begin AND s.time <= :end
              GROUP BY s.ingredient_id
               ) x
          JOIN ingredient i ON i.id = x.ingredient_id
      GROUP BY i.id, i.name
      ORDER BY n DESC, i.name ASC
    """, begin=begin, end=end)

    by_day = _rows("""
        SELECT DATE(time, 'unixepoch', 'localtime') AS day,
               COUNT(*) AS n, COALESCE(SUM(size), 0) AS ml
          FROM drink_log
         WHERE time >= :begin AND time <= :end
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
                                         count=int(r.n), volume_ml=int(r.ml))
                         for r in top_ingredients],
        by_day=[DayTally(date=r.day, count=r.n, volume_ml=int(r.ml)) for r in by_day],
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
        SELECT d.id AS id, n.name AS name, COUNT(l.id) AS n
          FROM drink_log l
          JOIN drink d ON d.id = l.drink_id
          JOIN drink_name n ON n.id = d.name_id
         WHERE l.time >= :begin AND l.time <= :end
      GROUP BY d.id, n.name
      ORDER BY n DESC, n.name ASC
         LIMIT 20
    """, begin=begin, end=end)

    return Trending(
        begin=begin,
        end=end,
        drinks=[TrendingDrink(drink_id=r.id, name=r.name, count=r.n) for r in rows],
    )


@app.route('/ws/debug')
@login_required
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
    return {
        'drinks_poured': db.session.query(DrinkLog).count(),
        'shots_poured': db.session.query(ShotLog).count(),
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
