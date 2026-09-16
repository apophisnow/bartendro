"""where this bottle counts as empty

A vessel's level is arithmetic now, and the two thresholds that turn a number of
millilitres into low and out were house rules: a fraction of the capacity, and a
small absolute figure for the dregs a pump cannot reach.

Which is a reasonable default and a poor rule. Both are facts about a physical
object. How much a tube leaves behind depends on the shape of the bottom and
where the tube sits in it; how much warning "low" should give depends on how
fast the bar gets through the stuff and how far away the spare is. Neither is
derivable from how big the bottle is.

On a small vessel the house rule does not even leave the two room to differ. A
fifth of a 200 ml bottle is under the dregs of most of them, so it went straight
from full to empty with nothing in between -- no warning at the point a warning
is worth anything.

So both become columns, and 0 goes on meaning the house rule -- which is what
every vessel already entered is, and what a bottle tapped onto a pump stays
until somebody has an opinion.

Revision ID: 0026
Revises: 0025
"""

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("container") as batch:
        batch.add_column(sa.Column("low_ml", sa.Float(), nullable=False,
                                   server_default="0"))
        batch.add_column(sa.Column("out_ml", sa.Float(), nullable=False,
                                   server_default="0"))


def downgrade():
    """Back to the house rule for everybody.

    What a bar had said about a particular bottle is lost, which is the honest
    outcome: there is nowhere left to keep it, and the rule it falls back to is
    the one that applied before anybody could say anything.
    """
    with op.batch_alter_table("container") as batch:
        batch.drop_column("out_ml")
        batch.drop_column("low_ml")
