"""an address to reach somebody at

Optional, and deliberately carrying no weight. Nothing logs in with it, nothing
is sent to it, and two people may share one -- a household, a work address, a
guest who mistypes. Making it unique would mean a claim at the welcome screen
can fail for a reason nobody standing at a drinks machine can act on, which is
a poor trade for a field nothing reads yet.

Text rather than null for absent, matching `photo` on the same table: every
screen that shows it wants a string, and "" is the only value that means "not
given" without every caller testing for None first.

Revision ID: 0012
Revises: 0011
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("user") as batch:
        batch.add_column(sa.Column("email", sa.UnicodeText(),
                                   nullable=False, server_default=""))


def downgrade():
    with op.batch_alter_table("user") as batch:
        batch.drop_column("email")
