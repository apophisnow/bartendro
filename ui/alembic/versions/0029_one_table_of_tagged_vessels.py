"""one table of tagged vessels

A glass and a jug on a pump were two tables. They had the same shape and
largely the same columns: a tag, a label, a capacity, a state, a creation time.
`container` was about to grow a shapes table of its own -- a copy of
`glass_type`, so a bar could say "4 L Cambro, 4000 ml" once and tap six tags --
and a copy of the crate-tapping flow that goes with it.

Two copies of that is one too many, and the reason is not just tidiness: a
mason jar is a glass when somebody drinks out of it and a reservoir when it is
standing on pump 5. With two tables, moving one from the pump to the shelf
means retiring a row, entering another, and re-pointing the tag -- the machine
telling a lie about a thing that never left the building.

So one table, on the argument `User` already makes for holding three roles:
the difference is what the vessel is doing, not what it is.

**And what it is doing is derived.** A dispenser pointing at it means it is on
a pump; `user_id` means somebody is holding it; neither means it is on the
shelf. There is no flag, so there is nothing to forget to clear -- and no way
for a shape being edited later to silently reclassify forty jars, which is what
a stored one would have risked.

`tag` goes back to two targets, undoing that half of 0024. `refill` and
`dispenser` point at a vessel. `container` is gone.

**What `filled_ml` is for.** `container.cost` was divided by the vessel's
capacity, and every fill set `remaining_ml = capacity_ml` -- so a fill was
assumed to reach the neck. True of a bottle of gin and false of three litres of
juice decanted into a four-litre jug, which would have priced a quarter cheap.
The volume that actually went in is its own number now, on the vessel and on
each refill row.

Capacities are rounded to whole millilitres on the way across, because `glass`
has always held an integer and no bottle is sold in fractions of one.

Revision ID: 0029
Revises: 0028
"""

import sqlalchemy as sa
from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


#: `tag` as it stands at each end, handed to batch mode rather than reflected.
#:
#: The same reasoning 0024 wrote down: SQLite cannot alter a constraint, so
#: changing one copies the table -- and a copy built from reflection is built
#: from what SQLAlchemy can see. CHECK constraints are not among that, so the
#: copy would come out without the rule this migration is here to narrow, and
#: the partial unique index from 0021 is worth naming rather than trusting.
def _tag(check, container=True):
    columns = [
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("uid", sa.UnicodeText(), nullable=False),
        sa.Column("glass_id", sa.Integer(), sa.ForeignKey("glass.id"),
                  nullable=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user.id"),
                  nullable=True),
    ]
    if container:
        columns.append(sa.Column("container_id", sa.Integer(), nullable=True))
    columns += [
        sa.Column("retired", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.Integer(), nullable=False,
                  server_default="0"),
        # Named, because batch mode copies constraints by name and refuses to
        # carry one that has none. `unique=True` on a column makes an anonymous
        # one, which is why neither of these is written that way.
        sa.UniqueConstraint("glass_id", name="tag_glass_undx"),
        sa.CheckConstraint(check, name="tag_is_one_thing"),
        sa.Index("tag_uid_live_undx", "uid", unique=True,
                 sqlite_where=sa.text("retired = 0")),
    ]
    if container:
        columns += [
            sa.ForeignKeyConstraint(["container_id"], ["container.id"],
                                    name="tag_container_fk"),
            sa.UniqueConstraint("container_id", name="tag_container_undx"),
        ]
    return sa.Table("tag", sa.MetaData(), *columns)


TWO_THINGS = "(glass_id IS NOT NULL) + (user_id IS NOT NULL) = 1"
THREE_THINGS = ("(glass_id IS NOT NULL) + (user_id IS NOT NULL)"
                " + (container_id IS NOT NULL) = 1")

#: What a container becomes. `service` rather than `retired`, because a vessel
#: has three states and a bottle had two -- a jug in the sink was not something
#: the old table could say.
_CARRY = """
    INSERT INTO glass (label, capacity_ml, type_id, service, created_at,
                       user_id, claimed_at, ingredient_id, remaining_ml,
                       filled_ml, cost, low_ml, out_ml)
    SELECT c.label,
           CAST(ROUND(COALESCE(c.capacity_ml, 0)) AS INTEGER),
           NULL,
           CASE WHEN c.retired = 1 THEN 'gone' ELSE 'in' END,
           COALESCE(c.created_at, 0),
           NULL, 0,
           c.ingredient_id,
           COALESCE(c.remaining_ml, 0),
           -- Every fill up to now reached the neck, which is what the old
           -- arithmetic assumed. Saying so explicitly keeps the price per
           -- millilitre of an existing bottle exactly what it was.
           COALESCE(c.capacity_ml, 0),
           COALESCE(c.cost, 0),
           COALESCE(c.low_ml, 0),
           COALESCE(c.out_ml, 0)
      FROM container c
"""


def upgrade():
    with op.batch_alter_table("glass") as batch:
        batch.add_column(sa.Column("ingredient_id", sa.Integer(),
                                   nullable=True))
        # Named for the same reason `tag`'s are: an anonymous one has nothing
        # for the next table copy to carry it by.
        batch.create_foreign_key("glass_ingredient_fk", "ingredient",
                                 ["ingredient_id"], ["id"])
        for column in ("remaining_ml", "filled_ml", "cost", "low_ml",
                       "out_ml"):
            batch.add_column(sa.Column(column, sa.Float(), nullable=False,
                                       server_default="0"))

    with op.batch_alter_table("glass_type") as batch:
        # A shape's thresholds, defaulted onto a vessel the way its capacity
        # already is. Where a tube leaves dregs is a fact about the shape of
        # the bottom, so saying it once per shape beats saying it per jar.
        for column in ("low_ml", "out_ml"):
            batch.add_column(sa.Column(column, sa.Float(), nullable=False,
                                       server_default="0"))

    # The containers become vessels, and everything pointing at one is moved
    # to point at the vessel it became. Matched on the id offset: rows are
    # inserted in container-id order into an empty tail of `glass`, so the new
    # id is the old one plus however many glasses were already there.
    offset = op.get_bind().execute(
        sa.text("SELECT COALESCE(MAX(id), 0) FROM glass")).scalar() or 0
    op.execute(_CARRY.strip())
    shift = {"shift": offset}

    with op.batch_alter_table("refill") as batch:
        batch.add_column(sa.Column("glass_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("volume_ml", sa.Float(), nullable=False,
                                   server_default="0"))
    op.execute(sa.text(
        "UPDATE refill SET glass_id = container_id + :shift, "
        # Every fill recorded so far filled the vessel, so what went in was
        # what it holds. The column exists because that stops being true.
        "volume_ml = COALESCE(capacity_ml, 0)").bindparams(**shift))

    with op.batch_alter_table("dispenser") as batch:
        batch.add_column(sa.Column("glass_id", sa.Integer(), nullable=True))
    op.execute(sa.text(
        "UPDATE dispenser SET glass_id = container_id + :shift "
        "WHERE container_id IS NOT NULL").bindparams(**shift))

    op.execute(sa.text(
        "UPDATE tag SET glass_id = container_id + :shift, container_id = NULL "
        "WHERE container_id IS NOT NULL").bindparams(**shift))

    # Now the old columns and the table they point at.
    op.drop_index("dispenser_container_undx", table_name="dispenser")
    with op.batch_alter_table("dispenser") as batch:
        batch.drop_column("container_id")
        batch.create_foreign_key("dispenser_glass_fk", "glass",
                                 ["glass_id"], ["id"])
    op.create_index("dispenser_glass_undx", "dispenser", ["glass_id"],
                    unique=True)

    # 0024's index goes before the column it is on, or the table copy tries to
    # rebuild it against a column that is no longer there. Every screen showing
    # a vessel asks the same question of this table -- when was this one last
    # filled -- so it comes straight back on the new column.
    op.drop_index("ix_refill_container", table_name="refill")
    with op.batch_alter_table("refill") as batch:
        batch.drop_column("container_id")
        batch.create_foreign_key("refill_glass_fk", "glass",
                                 ["glass_id"], ["id"])
    op.create_index("ix_refill_glass", "refill", ["glass_id", "at"])

    with op.batch_alter_table("tag", copy_from=_tag(THREE_THINGS)) as batch:
        batch.drop_constraint("tag_container_undx", type_="unique")
        batch.drop_column("container_id")
        batch.drop_constraint("tag_is_one_thing", type_="check")
        batch.create_check_constraint("tag_is_one_thing", TWO_THINGS)

    op.drop_table("container")


def downgrade():
    """Split the vessels on pumps back out into containers.

    Which ones those are is a question this direction has to ask and the other
    one did not: a vessel is a pump vessel because a dispenser or a refill
    points at it, and that is the whole of the evidence. A jar tapped in and
    never put on a pump reads as a glass on the shelf, which is where it goes.
    That is the honest answer rather than a guess, and it is the cost of having
    stopped storing the distinction.
    """
    op.create_table(
        "container",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("label", sa.UnicodeText(), nullable=False,
                  server_default=""),
        sa.Column("ingredient_id", sa.Integer(),
                  sa.ForeignKey("ingredient.id"), nullable=True),
        sa.Column("capacity_ml", sa.Float(), nullable=False,
                  server_default="0"),
        sa.Column("remaining_ml", sa.Float(), nullable=False,
                  server_default="0"),
        sa.Column("low_ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("out_ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("cost", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("retired", sa.Boolean(), nullable=False, server_default="0"),
        # Only for the walk back: which vessel each of these came from, so the
        # pointers below can be remapped without guessing.
        sa.Column("from_glass_id", sa.Integer(), nullable=True),
    )
    op.execute("""
        INSERT INTO container (label, ingredient_id, capacity_ml,
                               remaining_ml, low_ml, out_ml, cost, created_at,
                               retired, from_glass_id)
        SELECT g.label, g.ingredient_id, g.capacity_ml, g.remaining_ml,
               g.low_ml, g.out_ml, g.cost, g.created_at,
               CASE WHEN g.service = 'gone' THEN 1 ELSE 0 END,
               g.id
          FROM glass g
         WHERE g.id IN (SELECT glass_id FROM dispenser
                         WHERE glass_id IS NOT NULL
                        UNION
                        SELECT glass_id FROM refill WHERE glass_id IS NOT NULL)
    """)

    two_ended = _tag(TWO_THINGS, container=False)
    with op.batch_alter_table("tag", copy_from=two_ended) as batch:
        batch.add_column(sa.Column("container_id", sa.Integer(),
                                   nullable=True))
        batch.create_foreign_key("tag_container_fk", "container",
                                 ["container_id"], ["id"])
        batch.create_unique_constraint("tag_container_undx", ["container_id"])
        batch.drop_constraint("tag_is_one_thing", type_="check")
        batch.create_check_constraint("tag_is_one_thing", THREE_THINGS)
    op.execute("""
        UPDATE tag SET container_id = (SELECT c.id FROM container c
                                        WHERE c.from_glass_id = tag.glass_id),
                       glass_id = NULL
         WHERE glass_id IN (SELECT from_glass_id FROM container)
    """)

    with op.batch_alter_table("dispenser") as batch:
        batch.add_column(sa.Column("container_id", sa.Integer(),
                                   nullable=True))
    op.execute("""
        UPDATE dispenser
           SET container_id = (SELECT c.id FROM container c
                                WHERE c.from_glass_id = dispenser.glass_id)
         WHERE glass_id IS NOT NULL
    """)
    op.drop_index("dispenser_glass_undx", table_name="dispenser")
    with op.batch_alter_table("dispenser") as batch:
        batch.drop_column("glass_id")
        batch.create_foreign_key("dispenser_container_fk", "container",
                                 ["container_id"], ["id"])
    op.create_index("dispenser_container_undx", "dispenser", ["container_id"],
                    unique=True)

    with op.batch_alter_table("refill") as batch:
        batch.add_column(sa.Column("container_id", sa.Integer(),
                                   nullable=True))
    op.execute("""
        UPDATE refill
           SET container_id = (SELECT c.id FROM container c
                                WHERE c.from_glass_id = refill.glass_id)
    """)
    op.drop_index("ix_refill_glass", table_name="refill")
    with op.batch_alter_table("refill") as batch:
        batch.drop_column("glass_id")
        batch.drop_column("volume_ml")
        batch.create_foreign_key("refill_container_fk", "container",
                                 ["container_id"], ["id"])
    op.create_index("ix_refill_container", "refill", ["container_id", "at"])

    op.execute("DELETE FROM glass WHERE id IN (SELECT from_glass_id "
               "FROM container)")
    with op.batch_alter_table("container") as batch:
        batch.drop_column("from_glass_id")

    with op.batch_alter_table("glass_type") as batch:
        batch.drop_column("out_ml")
        batch.drop_column("low_ml")

    with op.batch_alter_table("glass") as batch:
        for column in ("out_ml", "low_ml", "cost", "filled_ml",
                       "remaining_ml", "ingredient_id"):
            batch.drop_column(column)
