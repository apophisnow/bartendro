"""the admin password stops being an option

0009 made the credentials a user row with a hashed password. These two rows are
what is left behind, and they are still the password in plain text -- readable
by anything that can open the database, and, until the model dropped them,
handed to the browser by /ws/options on every settings load.

Nothing has read them for authentication since 0009, so this only removes
something that should not be kept.

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade():
    op.get_bind().execute(sa.text(
        "DELETE FROM option WHERE key IN ('login_name', 'login_passwd')"))


def downgrade():
    """Deliberately does nothing.

    Putting the rows back would mean inventing a plain-text password to put in
    them, and 0009 has already carried the real one into the user table. A
    downgrade that quietly set the login to something guessable would be worse
    than one that leaves the option absent.
    """
