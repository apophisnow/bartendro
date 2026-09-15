"""a bottle to pay for it

Enough to price a drink, and no more than that.

`ingredient.bottle_ml` and `ingredient.bottle_cost` describe the bottle
standing on the machine right now. Dividing one by the other gives a price per
millilitre, and `bottle_priced_at` says when somebody last said so. There is
no stock level and no purchase ledger: the question being answered is what a
party cost, not what is in the store room.

`pour_ingredient.cost` is what makes that survive the next bottle, and it is
the twin of the `abv` column added beside it one revision ago. Every pour
writes down what it cost at the moment it happened, so buying the same gin
cheaper in a month changes what future drinks are charged and leaves last
month recorded at what it actually cost. Without it, "what did Saturday cost"
would be answered by joining to today's prices -- the same mistake the pour
log was built to stop the reports making about recipes.

Nullable, and deliberately without a server_default: the default *is* null,
and filling every historical row with a confident zero would say a drink was
free rather than that nobody wrote its price down. The readers fall back to
the bottle's current price and say that the figure is a guess.

Revision ID: 0015
Revises: 0014
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("ingredient") as batch:
        batch.add_column(sa.Column("bottle_ml", sa.Float(),
                                   nullable=False, server_default="0"))
        batch.add_column(sa.Column("bottle_cost", sa.Float(),
                                   nullable=False, server_default="0"))
        batch.add_column(sa.Column("bottle_priced_at", sa.Integer(),
                                   nullable=False, server_default="0"))

    with op.batch_alter_table("pour_ingredient") as batch:
        batch.add_column(sa.Column("cost", sa.Float(), nullable=True))


def downgrade():
    with op.batch_alter_table("pour_ingredient") as batch:
        batch.drop_column("cost")

    with op.batch_alter_table("ingredient") as batch:
        batch.drop_column("bottle_priced_at")
        batch.drop_column("bottle_cost")
        batch.drop_column("bottle_ml")
