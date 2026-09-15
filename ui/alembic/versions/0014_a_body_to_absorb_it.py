"""a body to absorb it

Everything the blood-alcohol estimate needs the machine to write down, which
it previously could not.

`user.weight_lb` and `user.sex` are the two facts about a person that the
arithmetic turns on, and both are optional -- somebody who declines is
estimated against a default build rather than refused an answer, which is
bartendro/bac.py's business and is reported alongside the figure. Weight is
stored as entered, in pounds, rather than converted on the way in: a number
somebody typed should read back as the number they typed, and the one place
that wants kilograms converts once, where the arithmetic is.

`pour_ingredient.abv` is the third. The catalogue describes the bottle on the
machine now, and "how strong were Saturday's drinks" is not a question about
now -- so the strength is copied onto the line as it pours, the same way the
drink's name already is. Without it, re-pointing a pump at something weaker
would retroactively sober everybody up. Nullable and with no server_default,
because a row written before this genuinely does not know: unknown and
alcohol-free are different answers, and the reader falls back to the
catalogue as it stands and marks the figure as a guess.

`user.phone` rides along because it is the third field a bar might want on
the same welcome form. Like the address beside it, it is stored and read by
nobody: nothing is sent to it and nobody logs in with it.

Text and 0 rather than null for the user columns, matching `email` and
`photo` on that table: every screen that shows one wants a value, and "" and
0 are the only ones that mean "not given" without each caller testing None.

Revision ID: 0014
Revises: 0013
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("user") as batch:
        batch.add_column(sa.Column("phone", sa.UnicodeText(),
                                   nullable=False, server_default=""))
        batch.add_column(sa.Column("weight_lb", sa.Float(),
                                   nullable=False, server_default="0"))
        batch.add_column(sa.Column("sex", sa.UnicodeText(),
                                   nullable=False, server_default=""))

    with op.batch_alter_table("pour_ingredient") as batch:
        batch.add_column(sa.Column("abv", sa.Float(), nullable=True))


def downgrade():
    with op.batch_alter_table("pour_ingredient") as batch:
        batch.drop_column("abv")

    with op.batch_alter_table("user") as batch:
        batch.drop_column("sex")
        batch.drop_column("weight_lb")
        batch.drop_column("phone")
