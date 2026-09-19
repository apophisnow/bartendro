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
from datetime import datetime, timedelta

from flask import request
from werkzeug.exceptions import BadRequest
from sqlalchemy import text

from bartendro import app, db, naming
from bartendro.model.pour import Pour
from spectree import Response as Spec
from bartendro.spec import api
from bartendro.auth import device_required, staff_required
from bartendro.schema import (PourReport, PublicDashboard, RecentPour, Tally,
                              DrinkTally, IngredientTally, Bucket, UserTally,
                              Trending, TrendingDrink, DebugInfo, DebugCounts,
                              DebugSystem)
from bartendro.view.ws.misc import STATE_NAMES

# How much of the log to hand over. Enough to see a failure and what led to it,
# short enough to send to a phone over the machine's own access point.
LOG_LINES = 400

DEFAULT_TRENDING_HOURS = 24

#: How many of the newest pours the wall display is sent.
#:
#: Ten or so is what fits on a screen across a room before the type has to
#: shrink past reading distance, which is the only constraint that matters --
#: a feed nobody can read from the sofa is a feed that is not doing its job.
FEED_LENGTH = 10


def _what_it_was(row):
    """What to call this pour, in the sentence the wall reads out.

    Three things end up in that table and only one of them arrives named.

      a drink    poured to a recipe, and the name was copied onto the row when
                 it happened so a rename since cannot rewrite it.
      a shot     one bottle, one measure, no recipe -- so the bottle is the
                 only thing there is to call it, and "a shot of Tequila" is
                 what the person pouring it would have said.
      a mix      several bottles and no recipe. Named for what it is rather
                 than listed, because a feed read across a room has time for a
                 phrase and not for an inventory.

    `naming.full` for the bottle, so it is called what the shots screen calls
    it rather than what it is filed under.
    """
    if row.drink:
        return row.drink
    if int(row.lines or 0) == 1 and row.bottle:
        return 'shot of %s' % naming.full(row.bottle)
    return 'custom drink'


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


# --- the shape of an evening ------------------------------------------------
#
# A chart of a party needs hours; a chart of a month needs days. One helper
# picks between them so the two dashboards cannot disagree about what a
# column means, and so neither has to guess from the spacing of the points.

#: Up to this long, an hour is the interesting unit. A party is an evening.
HOURLY_SPAN = 48 * 3600
#: Past this many columns a chart is a smear -- on a phone they are under two
#: pixels each with a gap between them, which draws as a grey line whatever is
#: in it. Days are grouped in twos, threes, weeks, whatever brings it back
#: under. It also keeps the payload sensible over the machine's own access
#: point, though that is the lesser reason.
MAX_BUCKETS = 120


def _granularity(span):
    """How wide a column should be for a window this long."""
    if span <= HOURLY_SPAN:
        return 'hour', 1
    days = max(1, span // 86400 + 1)
    return 'day', max(1, -(-days // MAX_BUCKETS))


def _starts_at(when, bucket):
    """The start of the slice a moment falls in, in the machine's own time.

    Local rather than UTC because the reader is standing next to the machine
    and a night that ran to two in the morning should read as one evening,
    not as two days split at a boundary nobody in the room experienced.
    """
    local = datetime.fromtimestamp(when)
    if bucket == 'hour':
        return local.replace(minute=0, second=0, microsecond=0)
    return local.replace(hour=0, minute=0, second=0, microsecond=0)


def _series(begin, end):
    """The period as chart columns, every gap filled in.

    Bucketed here rather than by SQL because an hour nobody drank in produces
    no row to group, and a chart that closes those gaps silently turns a quiet
    spell into a busy one -- the flat patch is the information.

    Returns (granularity, span, buckets). An empty log is an empty list rather
    than a range of zeroes: there is nothing to say, and saying it in three
    hundred columns is worse than not drawing a chart.
    """

    rows = _rows(
        "SELECT time, size_ml FROM pour "
        " WHERE time >= :begin AND time <= :end ORDER BY time ASC",
        begin=begin, end=end)
    if not rows:
        return 'hour', 1, []

    # "All time" asks from zero, which would otherwise chart from 1970 to now.
    # The first pour is the real start of the period being drawn.
    first = int(rows[0].time)
    last = max(int(rows[-1].time), min(end, int(time.time())))
    bucket, span = _granularity(last - first)

    step = timedelta(hours=1) if bucket == 'hour' else timedelta(days=span)
    totals = {}
    for row in rows:
        start = _starts_at(int(row.time), bucket)
        if bucket == 'day' and span > 1:
            # Which group of days this one falls in, counted from the first.
            origin = _starts_at(first, bucket)
            start = origin + timedelta(days=((start - origin).days // span) * span)
        count, ml = totals.get(start, (0, 0))
        totals[start] = (count + 1, ml + (row.size_ml or 0))

    # Walk the calendar rather than adding seconds: an hour is always 3600 of
    # them but a day is not always 86400, and the clocks go back once a year.
    out = []
    cursor = _starts_at(first, bucket)
    stop = _starts_at(last, bucket)
    while cursor <= stop:
        count, ml = totals.get(cursor, (0, 0))
        out.append(Bucket(at=int(cursor.timestamp()), count=count,
                          volume_ml=int(ml)))
        cursor += step

    return bucket, span, out


def _top_users(begin, end):
    """Who drank what, most first.

    Two queries rather than one. Joining the pour log to its ingredients to
    total the cost multiplies the pour rows, so counting drinks and totalling
    money in the same statement counts every drink once per ingredient in it.
    """

    counts = _rows("""
        SELECT u.id AS id, u.name AS name, u.photo AS photo,
               COUNT(p.id) AS n, COALESCE(SUM(p.size_ml), 0) AS ml
          FROM pour p
          JOIN user u ON u.id = p.user_id
         WHERE p.time >= :begin AND p.time <= :end
      GROUP BY u.id, u.name, u.photo
      ORDER BY n DESC, LOWER(u.name) ASC
    """, begin=begin, end=end)

    spend = {r.id: r for r in _rows("""
        SELECT p.user_id AS id,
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
         WHERE p.user_id IS NOT NULL
           AND p.time >= :begin AND p.time <= :end
      GROUP BY p.user_id
    """, begin=begin, end=end)}

    out = []
    for row in counts:
        money = spend.get(row.id)
        priced = money is not None and not int(money.unpriced)
        out.append(UserTally(
            user_id=row.id, name=row.name or '', photo=row.photo or '',
            count=int(row.n), volume_ml=int(row.ml),
            cost=round(float(money.cost), 2) if priced else 0,
            cost_known=priced))
    return out


@app.route('/ws/reports/pours')
@staff_required
@api.validate(resp=Spec(HTTP_200=PourReport))
def ws_report_pours():
    """Everything poured in a period, by drink, by ingredient and by day.

    Body: {begin, end, drinks: {...}, shots: {...}, top_drinks: [...],
           top_ingredients: [...], top_users: [...], series: [...]}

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

    bucket, span, series = _series(begin, end)
    people = _rows(
        "SELECT COUNT(DISTINCT user_id) AS n FROM pour "
        " WHERE user_id IS NOT NULL AND time >= :begin AND time <= :end",
        begin=begin, end=end)[0]

    return PourReport(
        begin=begin,
        end=end,
        drinks=Tally(count=drinks.n, volume_ml=int(drinks.ml)),
        shots=Tally(count=shots.n, volume_ml=int(shots.ml)),
        top_drinks=[DrinkTally(drink_id=r.id, name=r.name,
                               count=r.n, volume_ml=int(r.ml)) for r in top_drinks],
        # naming.full, because the stored name carries braces around the
        # words a short label can do without -- "Lemon {Juice}" -- and those
        # are the editor's business. Read straight out of SQL they went to
        # the report, and from there onto a dashboard.
        top_ingredients=[IngredientTally(ingredient_id=r.id,
                                         name=naming.full(r.name),
                                         count=int(r.n), volume_ml=int(r.ml),
                                         cost=round(float(r.cost), 2),
                                         cost_known=not int(r.unpriced))
                         for r in top_ingredients],
        top_users=_top_users(begin, end),
        people=int(people.n),
        series=series,
        bucket=bucket,
        bucket_span=span,
        cost=round(sum(float(r.cost) for r in top_ingredients), 2),
        cost_known=all(not int(r.unpriced) for r in top_ingredients),
    )


@app.route('/ws/trending')
@device_required()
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


@app.route('/ws/dashboard')
@device_required()
@api.validate(resp=Spec(HTTP_200=PublicDashboard))
def ws_public_dashboard():
    """What may go on a screen the whole room can see.

    Public on purpose, and narrow on purpose. A guest may see what the bar is
    pouring and how the night is going; they may not see how much of which
    bottle has gone, or what any of it cost. The report next door answers both
    and needs a login for exactly that reason.

    So this is its own endpoint rather than a filtered copy of that one. A
    field added to the report later must not appear on a wall because nobody
    remembered to exclude it -- the same reasoning that made the drinks
    screen's options an allowlist.

    **`recent` carries names, and that is a deliberate change.** The rule was
    "no names at all", which is the right default and was the wrong answer for
    the one thing a room wants off a wall: what is being poured, for whom, as
    it happens. A bar announcing "Bob poured a Tequila Sunrise" on a screen is
    doing what a bartender does out loud, to the same audience.

    It is bounded to the newest few pours rather than a tally per person, so
    the wall says what just happened and never how much anybody has had. See
    `bac.py` and the People page for the figures that do say that, both of
    which need a login.
    """
    try:
        begin, end = _window()
    except ValueError as err:
        raise BadRequest(str(err))

    totals = _rows("""
        SELECT COUNT(*) AS n, COALESCE(SUM(size_ml), 0) AS ml,
               COALESCE(SUM(CASE WHEN drink_name != '' THEN 1 ELSE 0 END), 0) AS drinks,
               COALESCE(SUM(CASE WHEN drink_name != '' THEN size_ml ELSE 0 END), 0) AS drink_ml,
               COUNT(DISTINCT user_id) AS people
          FROM pour
         WHERE time >= :begin AND time <= :end
    """, begin=begin, end=end)[0]

    top = _rows("""
        SELECT COALESCE(MAX(p.drink_id), 0) AS id, p.drink_name AS name,
               COUNT(p.id) AS n
          FROM pour p
         WHERE p.drink_name != ''
           AND p.time >= :begin AND p.time <= :end
      GROUP BY p.drink_name
      ORDER BY n DESC, p.drink_name ASC
         LIMIT 10
    """, begin=begin, end=end)

    # Newest first, which is the order it is read in and saves the screen
    # reversing a list it was handed backwards.
    # The photo rides along with the name and on the same terms: this board
    # says who poured what, and a face is how a room recognises somebody far
    # quicker than a word. Joined from the user rather than stored on the pour,
    # so somebody who changes their picture changes it everywhere at once --
    # including on a drink they poured an hour ago.
    #
    # Every pour, not only the ones with a recipe behind them. This used to
    # filter on `drink_name != ''`, on the grounds that a nameless pour was
    # somebody stocking the machine -- but a test dispense has never been
    # written to this table at all (see ws/dispenser.py, which pours without
    # recording anything). So the only nameless pours in here are shots and
    # custom mixes, both of which are somebody ordering a drink, and the feed
    # was quietly dropping them.
    #
    # The bottle comes along so they can be named: a shot has exactly one line
    # against it, and its ingredient is the only thing there is to call it.
    #
    # Two switches, and either being off is off. `wall_shows_names` is the
    # bar's answer for the room; `hide_on_wall` is one person's about
    # themselves. Both blank the name and the face together, in the query
    # rather than on the way out, so there is one place they can be got wrong. The pour
    # still appears -- the room can see the machine working, which is what the
    # board is for -- it just belongs to "somebody", which is how the screen
    # already words a drink nobody swiped for. Only this board: the reports
    # behind a staff login are the machine's record of its own night and say
    # who poured what.
    feed = _rows("""
        SELECT p.drink_name AS drink,
               CASE WHEN :named AND NOT u.hide_on_wall
                    THEN COALESCE(u.name, '') ELSE '' END AS who,
               CASE WHEN :named AND NOT u.hide_on_wall
                    THEN COALESCE(u.photo, '') ELSE '' END AS photo,
               p.time AS at,
               (SELECT i.name
                  FROM pour_ingredient pi
                  JOIN ingredient i ON i.id = pi.ingredient_id
                 WHERE pi.pour_id = p.id
              ORDER BY pi.ml DESC, pi.id
                 LIMIT 1) AS bottle,
               (SELECT COUNT(*) FROM pour_ingredient pi2
                 WHERE pi2.pour_id = p.id) AS lines
          FROM pour p
          LEFT JOIN "user" u ON u.id = p.user_id
         WHERE p.time >= :begin AND p.time <= :end
      ORDER BY p.time DESC, p.id DESC
         LIMIT :limit
    """, begin=begin, end=end, limit=FEED_LENGTH,
                 named=bool(app.options.wall_shows_names))

    bucket, span, series = _series(begin, end)

    return PublicDashboard(
        begin=begin,
        end=end,
        poured=Tally(count=int(totals.n), volume_ml=int(totals.ml)),
        drinks=Tally(count=int(totals.drinks), volume_ml=int(totals.drink_ml)),
        shots=Tally(count=int(totals.n) - int(totals.drinks),
                    volume_ml=int(totals.ml) - int(totals.drink_ml)),
        people=int(totals.people),
        top_drinks=[TrendingDrink(drink_id=r.id, name=r.name, count=r.n)
                    for r in top],
        recent=[RecentPour(name=r.who or '', photo=r.photo or '',
                           drink=_what_it_was(r), at=int(r.at))
                for r in feed],
        series=series,
        bucket=bucket,
        bucket_span=span,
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
