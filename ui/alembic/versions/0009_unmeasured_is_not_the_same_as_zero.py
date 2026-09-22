"""unmeasured is not the same as zero

`capacity_ml` was `NOT NULL DEFAULT 0` and `0` meant "nobody has measured
this". That reads fine until two places disagree about whether a `0` in a
request body is somebody saying *no size* or somebody saying *nothing at all*
-- which they did: `ws_vessel_create` treated it as "didn't say" and fell
through to the shape, while `ws_vessel_save` honoured it as a deliberate
clear. Same value, two meanings, in two halves of one endpoint pair.

`NULL` says it once. A vessel with `NULL` capacity is one nobody has measured,
which on a pump behaves as **unlimited**: nothing counts down, and it never
reads empty because of the vessel. (A liquid level sensor can still call it
empty -- `counting()` returns `None` whenever the sensors are on, so a sweep
wins by construction. Unlimited is not the same as unknowable.)

Three columns, all the same change:

    vessel.capacity_ml       NOT NULL DEFAULT 0  ->  NULL
    vessel_type.capacity_ml  NOT NULL DEFAULT 0  ->  NULL
    refill.capacity_ml       NOT NULL DEFAULT 0  ->  NULL

and every existing `0` becomes `NULL`, because every existing `0` *was* an
unmeasured one -- there has never been a way to record a vessel that genuinely
holds nothing, and a vessel that did would be no use on a pump.

`refill.capacity_ml` matters more than it looks. It is a snapshot of how big
the vessel was at the moment it was filled, kept beside the volume because
"filled to 3 of its 4 litres" is a different fact from "filled 3 litres". Left
`NOT NULL`, a fill of an unmeasured vessel would record `0` there and the two
would be permanently indistinguishable in the history.

No behaviour change is intended and none should be visible. Every read in the
Python was already written `or 0` or guarded by `<= 0` -- there is no
arithmetic anywhere that `None` reaches -- so this migration is about what the
column can *say*, and the code that starts saying it comes with it.

**Batch mode, and `vessel` is the one to watch.** `type_id` deliberately
carries no foreign key (see `0001`), so the rebuild must not acquire one, and
`copy_from` is written out by hand for all three rather than reflected.

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def _meta(*targets):
    """Stubs for the tables a definition points at; see `0008`."""
    meta = sa.MetaData()
    for name in targets:
        sa.Table(name, meta, sa.Column("id", sa.Integer(), primary_key=True))
    return meta


def _vessel(nullable):
    """`vessel`, with `capacity_ml` either way round.

    `type_id` has no `ForeignKey` on purpose. The column arrived in a batch
    rebuild that reflection could not carry one through, so a fresh database
    and a migrated one both have it bare -- and adding one here would put them
    on different schemas.
    """
    return sa.Table(
        "vessel", _meta("user", "ingredient"),
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("label", sa.UnicodeText(), nullable=False, server_default=""),
        sa.Column("capacity_ml", sa.Integer(), nullable=nullable,
                  server_default=None if nullable else "0"),
        sa.Column("created_at", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user.id")),
        sa.Column("claimed_at", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("type_id", sa.Integer()),
        sa.Column("service", sa.UnicodeText(), nullable=False, server_default="in"),
        sa.Column("ingredient_id", sa.Integer(), sa.ForeignKey("ingredient.id")),
        sa.Column("remaining_ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("filled_ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("cost", sa.Float(), nullable=False, server_default="0"),
        sa.Column("low_ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("out_ml", sa.Float(), nullable=False, server_default="0"),
    )


def _vessel_type(nullable):
    return sa.Table(
        "vessel_type", sa.MetaData(),
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.UnicodeText(), nullable=False),
        sa.Column("capacity_ml", sa.Integer(), nullable=nullable,
                  server_default=None if nullable else "0"),
        sa.Column("low_ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("out_ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("name", name="vessel_type_name_undx"),
    )


def _refill(nullable):
    return sa.Table(
        "refill", _meta("vessel", "dispenser", "ingredient", "user"),
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("vessel_id", sa.Integer(), sa.ForeignKey("vessel.id")),
        sa.Column("dispenser_id", sa.Integer(), sa.ForeignKey("dispenser.id")),
        sa.Column("ingredient_id", sa.Integer(), sa.ForeignKey("ingredient.id")),
        sa.Column("volume_ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("capacity_ml", sa.Float(), nullable=nullable,
                  server_default=None if nullable else "0"),
        sa.Column("cost", sa.Float(), nullable=False, server_default="0"),
        sa.Column("at", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("by_user_id", sa.Integer(), sa.ForeignKey("user.id")),
    )


#: The three, and the indexes over each that a rebuild would otherwise drop.
_TABLES = (("vessel", _vessel), ("vessel_type", _vessel_type),
           ("refill", _refill))


def upgrade():
    # Over the column being rebuilt, so it goes first and comes back after.
    op.drop_index("ix_refill_vessel", table_name="refill")

    for name, table in _TABLES:
        with op.batch_alter_table(name, copy_from=table(False)) as batch:
            batch.alter_column("capacity_ml", nullable=True,
                               server_default=None,
                               existing_type=table(False).c.capacity_ml.type)
        # After the column can hold one. Every 0 in these tables is a vessel
        # nobody measured -- there has never been a way to record one that
        # genuinely holds nothing, and such a thing would be no use on a pump.
        op.execute("UPDATE %s SET capacity_ml = NULL WHERE capacity_ml = 0" % name)

    op.create_index("ix_refill_vessel", "refill", ["vessel_id", "at"])


def downgrade():
    """Back to 0, which loses the distinction this migration exists for.

    Nothing else can be done: the column has to hold something, and 0 is what
    the old code reads as unmeasured. A machine rolled back reads its NULLs as
    zeros and behaves exactly as it did before, which is the point.
    """
    op.drop_index("ix_refill_vessel", table_name="refill")

    for name, table in _TABLES:
        op.execute("UPDATE %s SET capacity_ml = 0 WHERE capacity_ml IS NULL" % name)
        with op.batch_alter_table(name, copy_from=table(True)) as batch:
            batch.alter_column("capacity_ml", nullable=False,
                               server_default="0",
                               existing_type=table(True).c.capacity_ml.type)

    op.create_index("ix_refill_vessel", "refill", ["vessel_id", "at"])
