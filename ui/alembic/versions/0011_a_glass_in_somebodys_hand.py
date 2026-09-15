"""whose glass this is, for as long as they are holding it

A glass is durable inventory: it goes through the dishwasher and comes back to
the next party. A guest is a person. The binding between them is temporary, and
these two columns are it.

Kept on the glass rather than in a table of claims because the durable record
already exists -- every pour carries both the glass and the person -- so a
claims table would only add "held a glass and poured nothing", which nobody
will ask about.

`claimed_at` is what stops glass 7 still belonging to last week's Karl: a claim
nobody released goes stale on its own, so the worst a forgotten one costs is
somebody re-entering their name.

Revision ID: 0011
Revises: 0010
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade():
    # Named, because batch mode rebuilds the table to add a column and SQLite
    # cannot copy a constraint it has no name for.
    with op.batch_alter_table("glass") as batch:
        # Null means nobody is holding it.
        batch.add_column(sa.Column(
            "user_id", sa.Integer(),
            sa.ForeignKey("user.id", name="fk_glass_user"), nullable=True))
        batch.add_column(sa.Column("claimed_at", sa.Integer(),
                                   nullable=False, server_default="0"))


def downgrade():
    with op.batch_alter_table("glass") as batch:
        batch.drop_column("claimed_at")
        batch.drop_column("user_id")
