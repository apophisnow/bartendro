"""the shipped admin password stops being a password

0009 seeds the first admin from a constant when there is no user table to read
credentials out of, which is every fresh install: `bartendro` /
`ingredientmeup`. That is a password published in this repository, and nothing
has ever made anybody change it -- provision.sh printed the account name at the
end and stopped there.

(`ingredientmeup` is itself a slip. Commit 10fc5bb renamed booze to ingredient
throughout and caught the string literal along with the identifiers; the value
before that, `boozemeup`, is the one old Bartendro installs carry in
`option.login_passwd`. Both are equally public, so both are cleared here.)

Where an admin is still on one of them, the hash goes. A null hash is not an
empty password -- `User.check_password` refuses outright rather than comparing
-- so that account stops being reachable by anybody, including whoever knew the
published one. What it becomes instead is the machine's "setup pending" state:
no admin has a password, so the next browser to arrive is asked to set one.

An admin who chose their own password is not touched, because the hash does not
match. An admin who deliberately chose the published password is locked out and
recovers through setup, which is the intended outcome rather than a casualty of
it.

Revision ID: 0019
Revises: 0018
"""

import sqlalchemy as sa
from alembic import op
from werkzeug.security import check_password_hash

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

#: Every password this project has ever shipped as a default.
PUBLISHED = ("ingredientmeup", "boozemeup")


def upgrade():
    conn = op.get_bind()

    rows = conn.execute(sa.text(
        "SELECT id, password_hash FROM user "
        "WHERE role = 'admin' AND password_hash IS NOT NULL"
    )).fetchall()

    for user_id, password_hash in rows:
        # check_password_hash rather than comparing hashes: scrypt salts each
        # one, so the same password hashes differently on every machine and
        # there is no literal to match against.
        if any(check_password_hash(password_hash, known) for known in PUBLISHED):
            conn.execute(
                sa.text("UPDATE user SET password_hash = NULL WHERE id = :id"),
                {"id": user_id},
            )


def downgrade():
    """Deliberately does nothing.

    The only way back is to put a known password on an administrator, which is
    the thing this migration exists to stop. A machine stepped back to 0018
    with setup still pending is a machine waiting to be set up, which it can
    still do.
    """
