"""a shelf of glassware

Two things a bar already knew and the machine did not.

The first is what shape a glass is. Entering a crate of tumblers meant typing
a capacity forty times, and getting one of them wrong; `glass_type` lets that
be said once and stamped on as each tag is tapped. It is a default and not a
lookup: `glass.capacity_ml` stays the number a pour is measured against, so an
odd glass can be corrected without inventing a type for it, and re-measuring a
type later does not silently change forty glasses already on the shelf.

The second is why a glass is not available. `retired` was one bit for two
different facts -- in the dishwasher, and broken -- and a bar counting its
stock needs them apart: one comes back tonight and the other never does.
`service` replaces it, backfilled so every retired glass reads as gone and
everything else as in service.

The bit is dropped rather than left beside its replacement. Two columns
answering the same question is two answers, and the one nothing writes to is
the one a later reader trusts.

Revision ID: 0017
Revises: 0016
"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "glass_type",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.UnicodeText(), nullable=False),
        sa.Column("capacity_ml", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("created_at", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="glass_type_name_undx"),
    )

    with op.batch_alter_table("glass") as batch:
        batch.add_column(sa.Column("type_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("service", sa.UnicodeText(),
                                   nullable=False, server_default="in"))

    op.execute("UPDATE glass SET service = 'gone' WHERE retired = 1")

    with op.batch_alter_table("glass") as batch:
        batch.drop_column("retired")


def downgrade():
    with op.batch_alter_table("glass") as batch:
        batch.add_column(sa.Column("retired", sa.Boolean(), nullable=False,
                                   server_default="0"))

    # Washing is a glass in circulation that happens to be in the sink, so it
    # comes back as not retired -- which is what the old column meant.
    op.execute("UPDATE glass SET retired = 1 WHERE service = 'gone'")

    with op.batch_alter_table("glass") as batch:
        batch.drop_column("service")
        batch.drop_column("type_id")

    op.drop_table("glass_type")
