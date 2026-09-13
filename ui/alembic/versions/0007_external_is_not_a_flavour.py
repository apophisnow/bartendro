"""whether a person pours it is not what an ingredient tastes like

`type` was doing two unrelated jobs. Four of its values say what something
contributes to a drink -- alcohol, tart, sweet, or unknown -- and drive the
strength and balance arithmetic. The fifth, external, says nobody pumps it.

Being one value of one column made them mutually exclusive, so a bottle
standing on the bar rather than plumbed in could be marked as hand-poured or
as alcohol but never both. Every recipe containing one then reported the wrong
strength and the wrong amounts, because as far as the arithmetic was concerned
there was no spirit in the glass.

So delivery moves to its own column, and what is left is renamed to say what
it is: an ingredient's character. Existing external ingredients keep their
meaning and lose a classification nobody ever recorded for them -- unknown is
the truth here, not a guess at one.

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

INGREDIENT_TYPE_UNKNOWN = 0
LEGACY_TYPE_EXTERNAL = 4


def upgrade():
    with op.batch_alter_table("ingredient") as batch:
        batch.add_column(sa.Column("external", sa.Boolean(), server_default="0"))

    op.execute(
        "UPDATE ingredient SET external = 1, type = %d WHERE type = %d"
        % (INGREDIENT_TYPE_UNKNOWN, LEGACY_TYPE_EXTERNAL)
    )

    # Renamed after the backfill, so the statement above reads the way the old
    # column did.
    with op.batch_alter_table("ingredient") as batch:
        batch.alter_column("type", new_column_name="character",
                           existing_type=sa.Integer())


def downgrade():
    with op.batch_alter_table("ingredient") as batch:
        batch.alter_column("character", new_column_name="type",
                           existing_type=sa.Integer())

    # Character is lost on the way back for anything hand-poured: the old
    # column cannot hold both, which is the whole reason for the split.
    op.execute(
        "UPDATE ingredient SET type = %d WHERE external = 1" % LEGACY_TYPE_EXTERNAL
    )

    with op.batch_alter_table("ingredient") as batch:
        batch.drop_column("external")
