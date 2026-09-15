"""the admin becomes a row, with a hashed password

The credentials were two rows in the options table, in plain text, compared
with ==. Being options meant /ws/options returned them: the admin password was
in the API contract and the settings page loaded it into an input, so it was
sent to the browser in the clear on every visit -- usually over the machine's
own open access point.

This makes the existing credentials the first admin in the user table, with the
password hashed. The option rows are deliberately left alone: the settings page
still reads them, and taking them away is a change to the frontend rather than
to the schema. Nothing reads them for authentication any more.

Revision ID: 0009
Revises: 0008
"""

import time

import sqlalchemy as sa
from alembic import op
from werkzeug.security import generate_password_hash

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

# What options.py has always defaulted to, repeated rather than imported: a
# migration describes the database at one moment, and must keep working after
# the application's defaults move on.
DEFAULT_NAME = "bartendro"
DEFAULT_PASSWORD = "ingredientmeup"


def upgrade():
    conn = op.get_bind()

    if conn.execute(sa.text("SELECT COUNT(*) FROM user")).scalar():
        return

    stored = dict(conn.execute(sa.text(
        "SELECT key, value FROM option WHERE key IN ('login_name','login_passwd')"
    )).fetchall())

    name = (stored.get("login_name") or DEFAULT_NAME).strip() or DEFAULT_NAME
    password = stored.get("login_passwd") or DEFAULT_PASSWORD

    now = int(time.time())
    conn.execute(
        sa.text("INSERT INTO user (name, role, password_hash, photo,"
                "                  created_at, last_seen) "
                "VALUES (:name, 'admin', :hash, '', :now, 0)"),
        {"name": name, "hash": generate_password_hash(password), "now": now},
    )


def downgrade():
    # Only the seeded admin goes; anyone added since is a real account and
    # deleting it would be a surprise, not a rollback.
    op.get_bind().execute(sa.text(
        "DELETE FROM user WHERE role = 'admin' AND id = ("
        "  SELECT MIN(id) FROM user WHERE role = 'admin')"))
