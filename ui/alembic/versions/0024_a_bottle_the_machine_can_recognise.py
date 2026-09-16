"""a bottle the machine can recognise

A refill is invisible to this machine. `level_state` is the only notion it has
of whether there is liquid in a bottle, it is written by a sensor sweep and by
nothing else, and `use_liquid_level_sensors` is off by default -- so on a stock
machine nothing ever tells it a bottle came back, and nothing ever tells it one
is running down.

A container closes both halves of that. It is the vessel rather than what is in
it: a tag on a jug, a spirit bottle, the carton somebody decanted the juice
into. Staff hold it against the reader and the machine knows what is on the
pump and that it is full. Every pour after that is liquid leaving a vessel
whose size is known, which is what makes low and out computable with no sensor
at all -- the configuration almost every machine is actually in.

This migration is the identity half: the vessel, the refill, and the two places
a vessel is pointed at from. Nothing counts anything down yet.

`tag` gains a third target, which is what that table is for. Its own docstring
argued for centralising uids so that a number means one thing, and the check
constraint that enforced it compared exactly two columns with `!=`. Three of
them do not fit in an inequality, so it becomes a sum: exactly one non-null.

Nothing changes behaviour by existing. `nfc_containers` is off until somebody
turns it on, and a pump with no container on it pours exactly as it did.

Revision ID: 0024
Revises: 0023
"""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


#: One of the two ends this migration moves `tag` between, handed to batch mode
#: rather than reflected.
#:
#: SQLite cannot alter a constraint, so changing one means copying the table --
#: and a copy built from reflection is built from what SQLAlchemy can see.
#: CHECK constraints are not among that, so the copy would silently come out
#: without the rule this migration is here to widen, and the partial unique
#: index from 0021 is the kind of thing worth naming rather than trusting. Both
#: ends are spelled out, so each copy is made from a description of the table
#: rather than from a guess at it.
def _tag(check, container=False):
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
        sa.Column("retired", sa.Boolean(), nullable=False,
                  server_default="0"),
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


#: Exactly one non-null, before and after. An inequality only ever compared
#: two, so the third target makes it a sum.
TWO_THINGS = "(glass_id IS NULL) != (user_id IS NULL)"
THREE_THINGS = ("(glass_id IS NOT NULL) + (user_id IS NOT NULL)"
                " + (container_id IS NOT NULL) = 1")


def upgrade():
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
        sa.Column("cost", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("retired", sa.Boolean(), nullable=False, server_default="0"),
    )

    op.create_table(
        "refill",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("container_id", sa.Integer(), sa.ForeignKey("container.id"),
                  nullable=False),
        sa.Column("dispenser_id", sa.Integer(), sa.ForeignKey("dispenser.id"),
                  nullable=True),
        # Snapshots, following PourIngredient: what was true at the time, so a
        # bottle re-priced in March does not rewrite what February cost.
        sa.Column("ingredient_id", sa.Integer(),
                  sa.ForeignKey("ingredient.id"), nullable=True),
        sa.Column("capacity_ml", sa.Float(), nullable=False,
                  server_default="0"),
        sa.Column("cost", sa.Float(), nullable=False, server_default="0"),
        sa.Column("at", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("by_user_id", sa.Integer(), sa.ForeignKey("user.id"),
                  nullable=True),
    )
    # Every screen that shows a vessel asks the same question of this table:
    # when was this one last filled.
    op.create_index("ix_refill_container", "refill", ["container_id", "at"])

    with op.batch_alter_table("tag", copy_from=_tag(TWO_THINGS)) as batch:
        batch.add_column(sa.Column("container_id", sa.Integer(),
                                   nullable=True))
        batch.create_foreign_key("tag_container_fk", "container",
                                 ["container_id"], ["id"])
        batch.create_unique_constraint("tag_container_undx", ["container_id"])
        batch.drop_constraint("tag_is_one_thing", type_="check")
        batch.create_check_constraint("tag_is_one_thing", THREE_THINGS)

    with op.batch_alter_table("dispenser") as batch:
        batch.add_column(sa.Column("container_id", sa.Integer(),
                                   nullable=True))
        # Named, like the one above and for the same reason: batch mode copies
        # a table by rebuilding it from its constraints, and an anonymous one
        # -- which is what `sa.ForeignKey` on a column makes -- has nothing to
        # copy it by.
        batch.create_foreign_key("dispenser_container_fk", "container",
                                 ["container_id"], ["id"])

    # A unique index rather than a constraint, because nothing else here needs
    # the table copied a second time. In SQLite the two are the same thing, and
    # NULL repeats freely under both -- which is what leaves every pump with
    # no bottle on it unconstrained.
    op.create_index("dispenser_container_undx", "dispenser", ["container_id"],
                    unique=True)

    op.execute(
        "INSERT INTO option (key, value) "
        "SELECT 'nfc_containers', '0' "
        "WHERE NOT EXISTS (SELECT 1 FROM option "
        "                  WHERE key = 'nfc_containers')"
    )


def downgrade():
    """Back to two kinds of tag, and no vessels.

    The container tags go rather than being retired. A retired row would still
    fail the narrower constraint being put back -- it points at neither a glass
    nor a person whatever its `retired` says -- so there is nothing to keep.
    """
    op.execute("DELETE FROM option WHERE key = 'nfc_containers'")

    op.execute("DELETE FROM tag WHERE container_id IS NOT NULL")

    op.drop_index("dispenser_container_undx", table_name="dispenser")
    with op.batch_alter_table("dispenser") as batch:
        batch.drop_column("container_id")

    with op.batch_alter_table(
            "tag", copy_from=_tag(THREE_THINGS, container=True)) as batch:
        batch.drop_constraint("tag_is_one_thing", type_="check")
        batch.drop_column("container_id")
        batch.create_check_constraint("tag_is_one_thing", TWO_THINGS)

    op.drop_table("refill")
    op.drop_table("container")
