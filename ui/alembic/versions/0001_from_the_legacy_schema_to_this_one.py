"""from the legacy schema to this one

Twenty-nine migrations collapsed into the one step they add up to. They
described the road from the database this project shipped in 2013 to the one it
runs on now, and every install was walking the whole of it: a fresh machine
copied `bartendro.db.default`, which sits at the old schema, and then replayed
twenty-seven changes to arrive at today's.

The road is of no use once nobody is standing on it. What is left is the
destination, plus the one thing the chain was actually for -- carrying a real
machine's data across.

So this is not the usual collapse-into-an-initial-schema. It has two jobs, and
which one it does depends on what it finds:

  a legacy database   the shipped seed, or a machine that has been pouring
                      drinks since before any of this. Its tables are altered
                      and its rows are brought over: history out of drink_log
                      and shot_log, styles out of the free-text column, the
                      admin out of the options table.
  nothing at all      a database with no tables in it gets today's schema
                      written straight out, with no intermediate states to
                      pass through.

What the old chain left behind goes with it: `drink_log` and `shot_log`, the
plain-text `login_passwd` row, the duplicate option rows that a unique index
could not have been added over, and two tables from the original project that
no model has declared and no code has mentioned in years.

It has been folded into twice. The second time took nine migrations written
on top of it before anything was released -- nobody's database ever stood at
any of them except the one machine that was at the last, and env.py knows
that stamp means this one. What each of them did is now simply how things
are here:

    0002  a deleted vessel lets go of its pours (ON DELETE SET NULL)
    0003  user.hide_on_wall
    0004  Other was never a section; Popular is renamed rather than doubled
    0005  drink.steps_before_pour
    0006  Alcohol and Garnish were never flavours
    0007  every loaded pump has a vessel on it
    0008  glass -> vessel, everywhere, with its constraints and indexes
    0009  an unmeasured capacity is NULL rather than 0
    0010  drink_style.shown

Verified the way every change to this file has to be: run against a copy of
the 2013 seed and compared, table by table and row by row, with what the old
chain made of the same copy -- and against an empty database, with what the
old chain wrote out. The tests build their schema from the models and never
run a migration, so a green suite says nothing about this file.

A note on why the data half is written out longhand rather than trusted to the
models. A migration describes the database at one moment; the models describe
it today. They are the same thing this morning and will not be forever, and a
migration that imports them silently changes meaning the next time somebody
edits a model. Every constant here is repeated on purpose.

Revision ID: 0001
Revises:
"""

import re
import time

import sqlalchemy as sa
from alembic import op
from werkzeug.security import generate_password_hash

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


# What options.py defaulted to when there was no user table to read credentials
# out of, and what this repository therefore published to everyone who ever
# cloned it. A machine still carrying one of these is a machine with no
# password, not a machine with that password -- see `_seed_the_first_admin`.
DEFAULT_NAME = "bartendro"
PUBLISHED_PASSWORDS = ("boozemeup")


def upgrade():
    conn = op.get_bind()
    legacy = sa.inspect(conn).has_table("drink")

    if legacy:
        _tables_that_are_new()
        _alter_what_was_already_here()
        _carry_the_data_over(conn)
        op.drop_table("drink_log")
        op.drop_table("shot_log")
        _drop_what_nothing_reads(conn)
    else:
        _tables_that_were_always_here()
        _tables_that_are_new()


def downgrade():
    """Deliberately does nothing.

    There is nowhere to go. Downgrading meant stepping back through a chain,
    and stepping back off the end of this one lands on a schema from 2013 with
    a decade of tables missing -- it would not be a rollback, it would be
    throwing the machine's history away and calling it one.

    Keep a copy of the file before upgrading. That is the only honest undo for
    a migration that consumes what it reads.
    """


# --- the schema ------------------------------------------------------------

def _dispenser(name):
    """`dispenser` as it ends up, under whatever name it is being built as.

    One description for both paths, so a machine that came up from 2013 and a
    fresh one cannot end up with two spellings of the table. `ingredient_id`
    stays NOT NULL with 0 for "nothing loaded" -- which is also why PRAGMA
    foreign_keys is never turned on: there is no ingredient 0 to point at.

    Stub tables for the two it points at, because a foreign key has to resolve
    against something before the table can be created; only this one is.
    """
    meta = sa.MetaData()
    for target in ("vessel", "ingredient"):
        sa.Table(target, meta, sa.Column("id", sa.Integer(), primary_key=True))
    return sa.Table(
        name, meta,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ingredient_id", sa.Integer(),
                  sa.ForeignKey("ingredient.id"), nullable=False),
        sa.Column("level_reading", sa.Integer(), server_default="0"),
        sa.Column("level_state", sa.Integer(), server_default="0"),
        sa.Column("vessel_id", sa.Integer()),
        sa.ForeignKeyConstraint(["vessel_id"], ["vessel.id"], name="dispenser_vessel_fk"),
    )


def _one_vessel_per_pump():
    """A unique index rather than a unique constraint: one pump carries at
    most one vessel, but any number of pumps carry none."""
    op.create_index("dispenser_vessel_undx", "dispenser", ["vessel_id"], unique=True)


def _dispenser_is_rebuilt():
    """The 2013 `dispenser`, rebuilt as `_dispenser` describes it.

    Built under a temporary name and renamed into place, rather than the old
    table being moved aside first. SQLite rewrites foreign keys on a rename,
    so moving `dispenser` aside would point `refill` and `pour_ingredient` --
    already created, and naming it -- at a table about to be dropped. Nothing
    has ever referenced `_new_dispenser`, so renaming it rewrites nothing.

    Dropping a table others still reference is fine only because this
    database never sets PRAGMA foreign_keys; see `_dispenser`.
    """
    _dispenser("_new_dispenser").create(op.get_bind())
    op.execute("INSERT INTO _new_dispenser (id, ingredient_id, level_reading, level_state)"
               " SELECT id, ingredient_id, level_reading, level_state FROM dispenser")
    op.drop_table("dispenser")
    op.rename_table("_new_dispenser", "dispenser")
    _one_vessel_per_pump()


def _tables_that_were_always_here():
    """The 2013 tables, in the shape they have arrived at.

    Only for a database with nothing in it. A legacy one already has these and
    gets `_alter_what_was_already_here` instead -- the difference between the
    two functions is the decade of edits this migration replaces.
    """
    op.create_table(
        "drink_name",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.UnicodeText(), nullable=False),
        sa.Column("sortname", sa.UnicodeText(), nullable=False),
        sa.Column("is_common", sa.Integer()),
    )
    op.create_table(
        "ingredient",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.UnicodeText(), nullable=False),
        sa.Column("brand", sa.UnicodeText()),
        sa.Column("desc", sa.UnicodeText(), nullable=False),
        sa.Column("abv", sa.Integer()),
        sa.Column("character", sa.Integer(), server_default="0"),
        sa.Column("type", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("image_light", sa.UnicodeText(), server_default=""),
        sa.Column("image_dark", sa.UnicodeText(), server_default=""),
        sa.Column("external", sa.Boolean(), server_default="0"),
        sa.Column("parent_id", sa.Integer()),
        sa.Column("substitute_rank", sa.Integer(), server_default="0"),
        sa.Column("can_substitute", sa.Boolean(), server_default="1"),
        sa.Column("exclude_from_shots", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("bottle_ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("bottle_cost", sa.Float(), nullable=False, server_default="0"),
        sa.Column("bottle_priced_at", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ingredient_name_ndx", "ingredient", ["name"])

    op.create_table(
        "option",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("key", sa.UnicodeText(), nullable=False),
        sa.Column("value", sa.UnicodeText()),
    )
    # No primary key and nullable, which is how the 2013 table was written and
    # how it still is: nothing has ever needed to change it, and making it
    # tidier here would put a fresh install out of step with every machine that
    # came up the long way.
    op.create_table(
        "version",
        sa.Column("schema", sa.Integer()),
    )
    _dispenser("dispenser").create(op.get_bind())
    _one_vessel_per_pump()
    op.create_table(
        "drink",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("desc", sa.UnicodeText(), nullable=False),
        sa.Column("name_id", sa.Integer(), sa.ForeignKey("drink_name.id"), nullable=False),
        sa.Column("sugg_size", sa.Integer(), nullable=False, server_default="118"),
        sa.Column("popular", sa.Integer(), server_default="0"),
        sa.Column("available", sa.Integer()),
        sa.Column("image_light", sa.UnicodeText(), server_default=""),
        sa.Column("image_dark", sa.UnicodeText(), server_default=""),
        sa.Column("style_id", sa.Integer()),
        sa.Column("sort_order", sa.Integer(), server_default="0"),
        # Where in the method the machine takes its turn: steps above it are
        # preparation, steps below are finishing. 0 is "pour first".
        sa.Column("steps_before_pour", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_table(
        "drink_step",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("drink_id", sa.Integer(), sa.ForeignKey("drink.id"), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("text", sa.UnicodeText(), nullable=False),
    )
    op.create_index("drink_step_drink_ndx", "drink_step", ["drink_id", "seq"])
    op.create_table(
        "drink_ingredient",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("drink_id", sa.Integer(), sa.ForeignKey("drink.id"), nullable=False),
        sa.Column("ingredient_id", sa.Integer(), sa.ForeignKey("ingredient.id"), nullable=False),
        sa.Column("value", sa.Float()),
        sa.Column("unit", sa.Integer()),
        sa.Column("step_id", sa.Integer(), sa.ForeignKey("drink_step.id")),
        sa.Column("manual", sa.Integer(), server_default="0"),
    )
    op.create_index("drink_ingredient_drink_ndx", "drink_ingredient", ["drink_id"])
    op.create_table(
        "custom_drink",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("drink_id", sa.Integer(), sa.ForeignKey("drink.id"), nullable=False),
        sa.Column("name", sa.UnicodeText(), nullable=False),
    )
    op.create_index("options_key_undx", "option", ["key"], unique=True)


def _tables_that_are_new():
    """Everything the 2013 schema had no idea about.

    Written in their finished shape rather than built up and altered, which is
    the whole saving here: `vessel` alone was created as `glass`, given an
    owner, a type, a service and a volume, had its tag taken off it into a
    table of its own, was renamed, and learned that an unmeasured size is not
    a size of nothing -- across eight migrations that no database will ever
    see separately again.
    """
    op.create_table(
        "drink_style",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.UnicodeText(), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0"),
        # Taken off the menu without being deleted, which would unfile every
        # drink under it. Its drinks come off with it.
        sa.Column("shown", sa.Boolean(), nullable=False, server_default="1"),
    )
    op.create_table(
        "user",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.UnicodeText(), nullable=False, unique=True),
        sa.Column("role", sa.UnicodeText(), nullable=False, server_default="guest"),
        # Null means there is no password, not that it is blank. Only a guest
        # is normally in that state -- they are known by their glass instead --
        # but an admin lands there too, once, on a machine whose password was
        # the one this repository published. See `_seed_the_first_admin`.
        sa.Column("password_hash", sa.UnicodeText(), nullable=True),
        sa.Column("pin_hash", sa.UnicodeText(), nullable=True),
        sa.Column("email", sa.UnicodeText(), nullable=False, server_default=""),
        sa.Column("phone", sa.UnicodeText(), nullable=False, server_default=""),
        sa.Column("photo", sa.UnicodeText(), nullable=False, server_default=""),
        sa.Column("weight_lb", sa.Float(), nullable=False, server_default="0"),
        sa.Column("sex", sa.UnicodeText(), nullable=False, server_default=""),
        sa.Column("created_at", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_seen", sa.Integer(), nullable=False, server_default="0"),
        # Kept off the board in the room. Only the public one: the reports
        # behind a staff login still say who poured what.
        sa.Column("hide_on_wall", sa.Boolean(), nullable=False, server_default="0"),
    )
    # One word for the thing that holds liquid, whether it is a glass in
    # somebody's hand or a jug on a pump. On screen it is still "glass" and
    # "bottle"; in the schema it is vessel, and every constraint and index is
    # named after that rather than after whatever it was first called.
    #
    # NULL capacity is a vessel nobody has measured, which on a pump means
    # nothing counts down. 0 would be a vessel that holds nothing -- no use on
    # a pump, and with no fill it reads as empty, which takes every drink using
    # it off the menu.
    op.create_table(
        "vessel_type",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.UnicodeText(), nullable=False),
        sa.Column("capacity_ml", sa.Integer()),
        sa.Column("low_ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("out_ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("name", name="vessel_type_name_undx"),
    )
    op.create_table(
        "vessel",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("label", sa.UnicodeText(), nullable=False, server_default=""),
        sa.Column("capacity_ml", sa.Integer()),
        sa.Column("created_at", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user.id")),
        sa.Column("claimed_at", sa.Integer(), nullable=False, server_default="0"),
        # No foreign key, which is what the chain leaves behind: the column
        # arrived in a batch rebuild that reflection could not carry one
        # through. Adding one here would put a migrated machine and a fresh
        # one on different schemas.
        sa.Column("type_id", sa.Integer()),
        sa.Column("service", sa.UnicodeText(), nullable=False, server_default="in"),
        sa.Column("ingredient_id", sa.Integer(), sa.ForeignKey("ingredient.id")),
        sa.Column("remaining_ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("filled_ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("cost", sa.Float(), nullable=False, server_default="0"),
        sa.Column("low_ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("out_ml", sa.Float(), nullable=False, server_default="0"),
    )
    # One row per tagged thing, and exactly one thing per row. The check is
    # what makes that true rather than merely intended, and reflection cannot
    # see a CHECK constraint -- so any batch rebuild of this table has to
    # describe it by hand or quietly drop it.
    op.create_table(
        "tag",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("uid", sa.UnicodeText(), nullable=False),
        sa.Column("vessel_id", sa.Integer(), sa.ForeignKey("vessel.id")),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user.id")),
        sa.Column("retired", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("vessel_id", name="tag_vessel_undx"),
        sa.CheckConstraint("(vessel_id IS NOT NULL) + (user_id IS NOT NULL) = 1",
                           name="tag_is_one_thing"),
    )
    # Partial: a retired tag lets go of its number so the same card can be
    # handed out again, and only the live rows have to stay unique.
    op.create_index("tag_uid_live_undx", "tag", ["uid"], unique=True,
                    sqlite_where=sa.text("retired = 0"))

    op.create_table(
        "device",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.UnicodeText(), nullable=False, server_default=""),
        sa.Column("role", sa.UnicodeText(), nullable=False, server_default="control"),
        sa.Column("token_hash", sa.UnicodeText(), nullable=False),
        sa.Column("paired_by", sa.Integer(), sa.ForeignKey("user.id")),
        sa.Column("created_at", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_seen", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_device_token_hash", "device", ["token_hash"])

    op.create_table(
        "pairing_code",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code_hash", sa.UnicodeText(), nullable=False),
        sa.Column("name", sa.UnicodeText(), nullable=False, server_default=""),
        sa.Column("role", sa.UnicodeText(), nullable=False, server_default="control"),
        sa.Column("made_by", sa.Integer(), sa.ForeignKey("user.id")),
        sa.Column("created_at", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("expires_at", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("used_at", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("used", sa.Boolean(), nullable=False, server_default="0"),
    )

    op.create_table(
        "pour",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("time", sa.Integer(), nullable=False, server_default="0"),
        # SET NULL rather than a dangling id: deleting a recipe used to leave
        # log rows pointing at nothing, which dropped them from the breakdown
        # while they still counted in the total.
        sa.Column("drink_id", sa.Integer(),
                  sa.ForeignKey("drink.id", ondelete="SET NULL")),
        # What it was called at the time, so a rename or a delete does not take
        # the history with it.
        sa.Column("drink_name", sa.UnicodeText(), nullable=False, server_default=""),
        sa.Column("size_ml", sa.Integer(), nullable=False, server_default="0"),
        # SET NULL for the same reason as drink_id: a vessel entered by mistake
        # and deleted takes nothing out of the history but its own name.
        # SQLite only honours it under PRAGMA foreign_keys, which this database
        # does not set, so the endpoint does it by hand and this says so.
        sa.Column("vessel_id", sa.Integer(),
                  sa.ForeignKey("vessel.id", ondelete="SET NULL")),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user.id")),
    )
    op.create_index("ix_pour_time", "pour", ["time"])
    op.create_index("ix_pour_user", "pour", ["user_id"])

    op.create_table(
        "pour_ingredient",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("pour_id", sa.Integer(), sa.ForeignKey("pour.id"), nullable=False),
        sa.Column("ingredient_id", sa.Integer(),
                  sa.ForeignKey("ingredient.id"), nullable=False),
        sa.Column("ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("abv", sa.Float()),
        sa.Column("cost", sa.Float()),
        # Which pump actually served it. Two bottles of the same gin are two
        # bottles bought separately, and the price came off one of them.
        sa.Column("dispenser_id", sa.Integer(), sa.ForeignKey("dispenser.id")),
    )
    op.create_index("ix_pour_ingredient_pour", "pour_ingredient", ["pour_id"])

    op.create_table(
        "refill",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("vessel_id", sa.Integer(), sa.ForeignKey("vessel.id")),
        sa.Column("dispenser_id", sa.Integer(), sa.ForeignKey("dispenser.id")),
        sa.Column("ingredient_id", sa.Integer(), sa.ForeignKey("ingredient.id")),
        sa.Column("volume_ml", sa.Float(), nullable=False, server_default="0"),
        # How big the vessel was when it was filled, NULL if nobody knew: "3
        # of its 4 litres" and "3 litres" are different facts.
        sa.Column("capacity_ml", sa.Float()),
        sa.Column("cost", sa.Float(), nullable=False, server_default="0"),
        sa.Column("at", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("by_user_id", sa.Integer(), sa.ForeignKey("user.id")),
    )
    op.create_index("ix_refill_vessel", "refill", ["vessel_id", "at"])

    op.create_table(
        "ingredient_component",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ingredient_id", sa.Integer(),
                  sa.ForeignKey("ingredient.id"), nullable=False),
        sa.Column("component_id", sa.Integer(),
                  sa.ForeignKey("ingredient.id"), nullable=False),
        sa.Column("parts", sa.Float(), server_default="1"),
        sa.Column("share_group", sa.Integer(), server_default="0"),
        sa.Column("share_mode", sa.String(length=8), server_default="and"),
        sa.Column("sequence", sa.Integer(), server_default="0"),
    )
    op.create_index("ingredient_component_ndx", "ingredient_component", ["ingredient_id"])


def _alter_what_was_already_here():
    """The columns a decade added to the tables that were always there.

    Every constraint is named. Batch mode rebuilds a table from the
    constraints reflection can see, and refuses any without a name -- with a
    traceback that points at the `with` line and tells you neither the table
    nor the constraint. `sa.ForeignKey("vessel.id")` inside an `add_column` is
    the obvious spelling and is exactly the one that fails.
    """
    _dispenser_is_rebuilt()

    with op.batch_alter_table("drink") as batch:
        batch.add_column(sa.Column("style_id", sa.Integer()))
        batch.add_column(sa.Column("sort_order", sa.Integer(), server_default="0"))
        batch.add_column(sa.Column("steps_before_pour", sa.Integer(),
                                   nullable=False, server_default="0"))

    with op.batch_alter_table("ingredient") as batch:
        batch.add_column(sa.Column("bottle_ml", sa.Float(),
                                   nullable=False, server_default="0"))
        batch.add_column(sa.Column("bottle_cost", sa.Float(),
                                   nullable=False, server_default="0"))
        batch.add_column(sa.Column("bottle_priced_at", sa.Integer(),
                                   nullable=False, server_default="0"))
        batch.add_column(sa.Column("exclude_from_shots", sa.Boolean(),
                                   nullable=False, server_default="0"))
        batch.add_column(sa.Column("type", sa.Integer(),
                                   nullable=False, server_default="0"))


# --- the data --------------------------------------------------------------

def _carry_the_data_over(conn):
    """What the chain was really for. Order matters; each step reads the last.

    `drink.style` is dropped at the end rather than in
    `_alter_what_was_already_here`, because the styles are built out of it.
    """
    _styles_become_rows()
    _bottles_get_a_kind(conn)
    _flavours_that_were_not_flavours()
    _every_loaded_pump_gets_a_vessel(conn)
    _carry_the_history_over(conn)
    _seed_the_first_admin(conn)
    _settings_that_did_not_exist_yet()
    _one_row_per_setting()

    with op.batch_alter_table("drink") as batch:
        batch.drop_column("style")


def _styles_become_rows():
    """Style was free text typed into every recipe.

    So "Classic" and "classic" were two sections, renaming one meant editing
    every recipe carrying it, and the menu could only sort them alphabetically
    -- which put Other in the middle and Tiki before Whiskey Drinks for no
    reason anybody chose.
    """
    # One row per spelling actually in use, case-insensitively. The spelling
    # kept is whichever a drink was given first; it is one edit to change now
    # that it is one row.
    op.execute("""
        INSERT INTO drink_style (name, sort_order)
        SELECT TRIM(MIN(style)), 0 FROM drink
         WHERE style IS NOT NULL AND TRIM(style) != ''
      GROUP BY LOWER(TRIM(style))
      ORDER BY LOWER(TRIM(style))
    """)
    op.execute("""
        UPDATE drink SET style_id = (
            SELECT s.id FROM drink_style s
             WHERE LOWER(TRIM(s.name)) = LOWER(TRIM(drink.style))
        )
        WHERE style IS NOT NULL AND TRIM(style) != ''
    """)
    # Alphabetical to begin with, which is where the menu already had them.
    op.execute("""
        UPDATE drink_style SET sort_order = (
            SELECT COUNT(*) FROM drink_style earlier
             WHERE LOWER(earlier.name) < LOWER(drink_style.name)
        )
    """)

    # Other is not a section. It is the menu's heading for the drinks filed
    # under none, worked out like Popular -- so a bar that typed that word got
    # two headings for one idea, and the arranger refuses to save a menu with
    # two headings of one name. Unfiled first, then the row: the other order
    # leaves drinks holding an id that resolves to nothing, and style_id has no
    # foreign key to say so. The gap left in sort_order is harmless.
    op.execute("""
        UPDATE drink SET style_id = NULL
         WHERE style_id IN (SELECT id FROM drink_style
                             WHERE LOWER(TRIM(name)) = 'other')
    """)
    op.execute("DELETE FROM drink_style WHERE LOWER(TRIM(name)) = 'other'")

    # A section somebody actually called Popular is a grouping they chose, so
    # it is renamed rather than emptied -- one Popular heading, not two the
    # menu cannot save.
    op.execute("""
        UPDATE drink_style SET name = 'Popular drinks'
         WHERE LOWER(TRIM(name)) = 'popular'
    """)


def _carry_the_history_over(conn):
    """drink_log and shot_log become pour, as faithfully as each allows.

    Two tables for one event; shot_log's own docstring said it should have been
    in drink_log and that a schema change had been avoided.

    A drink pour keeps its recipe, name and size but gets no ingredient lines:
    that detail was never recorded, and inventing it from today's recipe is the
    guesswork this exists to stop. So historical drinks contribute nothing to
    ingredient volumes, which is the truth about what was kept.

    A shot carries over whole -- ingredient and millilitres both -- because
    shot_log happened to record exactly the two things a pour line needs.
    """
    conn.execute(sa.text("""
        INSERT INTO pour (time, drink_id, drink_name, size_ml)
        SELECT l.time,
               CASE WHEN d.id IS NULL THEN NULL ELSE l.drink_id END,
               -- A name, even a placeholder, for a row whose recipe was
               -- already gone. An empty name means "no recipe", which is how a
               -- shot is written -- so leaving it blank would quietly turn
               -- every drink of a deleted recipe into a shot.
               COALESCE(n.name, '(deleted recipe)'),
               l.size
          FROM drink_log l
          LEFT JOIN drink d ON d.id = l.drink_id
          LEFT JOIN drink_name n ON n.id = d.name_id
    """))

    for shot in conn.execute(sa.text(
            "SELECT ingredient_id, time, size FROM shot_log")).fetchall():
        # lastrowid rather than inserted_primary_key: the latter is only
        # populated for an insert() construct, and raises on a textual one.
        pour_id = conn.execute(
            sa.text("INSERT INTO pour (time, drink_id, drink_name, size_ml) "
                    "VALUES (:time, NULL, '', :size)"),
            {"time": shot.time, "size": shot.size},
        ).lastrowid
        conn.execute(
            sa.text("INSERT INTO pour_ingredient (pour_id, ingredient_id, ml) "
                    "VALUES (:pour, :ingredient, :ml)"),
            {"pour": pour_id, "ingredient": shot.ingredient_id, "ml": shot.size},
        )


def _seed_the_first_admin(conn):
    """The credentials stop being two rows of plain text in the options table.

    Being options meant `/ws/options` returned them: the admin password was in
    the API contract and the settings page loaded it into an input, so it went
    to the browser in the clear on every visit -- usually over the machine's own
    open access point.

    A machine carrying one of the passwords this repository published gets no
    password at all rather than that one, which is what puts it into setup on
    first boot.
    """
    if conn.execute(sa.text("SELECT COUNT(*) FROM user")).scalar():
        return

    stored = dict(conn.execute(sa.text(
        "SELECT key, value FROM option WHERE key IN ('login_name','login_passwd')"
    )).fetchall())
    name = (stored.get("login_name") or DEFAULT_NAME).strip() or DEFAULT_NAME
    password = stored.get("login_passwd")

    # Compared as plain text, because that is what it is: the whole reason
    # these rows are being taken away. (The chain reached the same answer the
    # long way round, hashing it in one migration and recognising the hash in
    # another, because by then the plain text was already gone.)
    published = password is None or password in PUBLISHED_PASSWORDS
    conn.execute(
        sa.text("INSERT INTO user (name, role, password_hash, photo,"
                "                  created_at, last_seen) "
                "VALUES (:name, 'admin', :hash, '', :now, 0)"),
        {"name": name,
         "hash": None if published else generate_password_hash(password),
         "now": int(time.time())},
    )

    # What is left behind is the password in plain text, readable by anything
    # that can open the database. Nothing authenticates against it any more.
    conn.execute(sa.text(
        "DELETE FROM option WHERE key IN ('login_name', 'login_passwd')"))


def _one_row_per_setting():
    """A setting was a row, and nothing said it could only be one row.

    The copy `load_options` would have picked, for every key that has more than
    one. Everything else goes -- each was a copy already being shadowed by a
    later one, so nothing the machine was reading is lost, and the unique index
    could not go on until they had.
    """
    op.execute("""
        DELETE FROM option
         WHERE id NOT IN (SELECT MAX(id) FROM option GROUP BY key)
    """)
    op.drop_index("options_key_ndx", table_name="option")
    op.create_index("options_key_undx", "option", ["key"], unique=True)


#: What `character` meant for a garnish, and the four kinds a bottle can be.
#: Numbers rather than names, because these are values in a column.
TYPE_UNKNOWN, TYPE_ALCOHOL, TYPE_MIXER, TYPE_BITTERS, TYPE_GARNISH = 0, 1, 2, 3, 4
CHARACTER_GARNISH = 6

#: The rule this replaces, kept here to run once against the data it was
#: deciding for. A bottle is bitters because of what kind of thing it is, not
#: because of what it tastes of -- Campari tastes bitter and is a perfectly
#: good shot; two dashes of Angostura is a seasoning.
SEASONING = re.compile(r"\bbitters\b", re.IGNORECASE)


def _bottles_get_a_kind(conn):
    """`type` is filled in rather than left at zero.

    The column has a default, so every bottle would otherwise come across as
    TYPE_UNKNOWN and the shots list -- which shows spirits and hides seasonings
    -- would have nothing to go on. Decided once here, from the name matching
    the old code did on every request.
    """
    rows = conn.execute(sa.text(
        "SELECT id, name, parent_id, abv, character FROM ingredient"
    )).fetchall()
    names = {row[0]: row[1] for row in rows}
    parents = {row[0]: row[2] for row in rows}

    def seasoning(node_id):
        """Whether this bottle, or anything it is filed under, reads as bitters."""
        seen = set()
        while node_id and node_id not in seen:
            seen.add(node_id)
            if SEASONING.search(names.get(node_id) or ""):
                return True
            node_id = parents.get(node_id)
        return False

    for ingredient_id, _name, _parent, abv, character in rows:
        if character == CHARACTER_GARNISH:
            kind = TYPE_GARNISH
        elif seasoning(ingredient_id):
            kind = TYPE_BITTERS
        elif (abv or 0) > 0:
            kind = TYPE_ALCOHOL
        else:
            kind = TYPE_MIXER
        conn.execute(sa.text("UPDATE ingredient SET type = :kind WHERE id = :id"),
                     {"kind": kind, "id": ingredient_id})


#: Values of `character` that were never flavours. See below.
CHARACTER_ALCOHOL = 1


def _flavours_that_were_not_flavours():
    """`character` says what a bottle tastes of, and two of its values did not.

    Alcohol made every bottle with some in it choose between two true
    statements: marked Alcohol, a sweet liqueur was out of the sweetness
    control's reach; marked Sweet, the strength control did not think it had
    any alcohol at all. `abv` answers that question with a number and cannot be
    in two minds, so the strength is read off the strength and the flavour
    axis keeps flavours.

    Garnish went when a garnish became a kind of bottle -- which
    `_bottles_get_a_kind` has just read it as, so there is nothing left in it.

    After the kinds, which is the whole of why this is safe: every bottle has
    one by now, so the claim "this has alcohol in it" has already landed where
    it belongs, in `abv` and `type`.
    """
    op.execute("UPDATE ingredient SET character = 0 WHERE character IN (%d, %d)"
               % (CHARACTER_ALCOHOL, CHARACTER_GARNISH))


#: `vessel.service`. See model/vessel.py.
IN_SERVICE = "in"


def _every_loaded_pump_gets_a_vessel(conn):
    """A pump holds a vessel, and the vessel holds the ingredient.

    Which is the fix for a jug of vodka relabelled water from the dispensers
    page that went on charging vodka prices. `dispenser.ingredient_id` survives
    as a copy of what is standing on the pump, written in one place only.

    Every 2013 machine has an ingredient on the dispenser row and no vessel
    anywhere, so each loaded pump is given one carrying what it was loaded
    with -- and deliberately nothing else:

      No size. A vessel with a capacity and no fill reads as empty, and giving
      these the catalogue bottle's size would take every drink off the menu,
      every pump at once, the moment the machine came up. Unmeasured, nothing
      counts down and every pump pours exactly as it did.

      No tag. A tag is how a bottle is found again by tapping it; these have
      no sticker on them.

    A pump at a time rather than one INSERT..SELECT matched up afterwards: two
    pumps of the same gin are an ordinary thing to have, and matching on the
    ingredient could not tell their two new vessels apart. `ingredient_id != 0`
    is the loaded test -- 0 is the column's sentinel for nothing.
    """
    now = int(time.time())
    loaded = conn.execute(sa.text(
        "SELECT id, ingredient_id FROM dispenser"
        " WHERE ingredient_id IS NOT NULL AND ingredient_id != 0"
        " ORDER BY id")).fetchall()
    for dispenser_id, ingredient_id in loaded:
        vessel_id = conn.execute(
            sa.text("INSERT INTO vessel (label, capacity_ml, type_id, service,"
                    "                    created_at, user_id, claimed_at,"
                    "                    ingredient_id, remaining_ml, filled_ml,"
                    "                    cost, low_ml, out_ml)"
                    " VALUES ('', NULL, NULL, :service, :now, NULL, 0,"
                    "         :ingredient, 0, 0, 0, 0, 0)"),
            {"service": IN_SERVICE, "now": now, "ingredient": ingredient_id},
        ).lastrowid
        conn.execute(sa.text("UPDATE dispenser SET vessel_id = :vessel WHERE id = :pump"),
                     {"vessel": vessel_id, "pump": dispenser_id})


def _settings_that_did_not_exist_yet():
    """Two switches, both off.

    Neither changes behaviour by existing, which is why they can be written in
    here: a machine that comes across into pairing-required or container-tags
    turned on would be a machine that stopped working on upgrade.

    Guarded, because a legacy database that has been round this loop before --
    or that somebody set by hand -- must keep the answer it already gave.
    """
    for key in ("devices_must_be_paired", "nfc_containers"):
        op.execute(
            "INSERT INTO option (key, value) "
            "SELECT '%s', '0' "
            "WHERE NOT EXISTS (SELECT 1 FROM option WHERE key = '%s')" % (key, key)
        )


def _drop_what_nothing_reads(conn):
    """Two tables from the original project that nothing has opened in years.

    `wanted_drink_list` is a bare column of drink ids -- a wishlist feature that
    went before the fork. `custom_drink_ingredient` held the lines of a custom
    drink; `custom_drink` itself survives in the schema, and these do not.

    Guarded on presence rather than dropped outright, because which of them a
    database has depends on how old it is: a machine that came up the long way
    still carries both, one that started from a later seed carries neither, and
    a migration that assumed either would fail on half the machines it is for.
    """
    inspector = sa.inspect(conn)
    for table in ("wanted_drink_list", "custom_drink_ingredient"):
        if inspector.has_table(table):
            op.drop_table(table)
