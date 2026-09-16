"""screens the bar has been introduced to

Every browser that can reach the machine has looked alike to it: the tablet on
the counter, a television showing the dashboard, and a phone in the car park
all arrive as the same anonymous request over the same wifi.

That was survivable while anonymous meant "may read the menu". It stopped being
survivable once it also meant "may pour" and "may hold the stream of every tag
the reader sees" -- the tablet runs logged out all night, so being logged out is
not a thing the machine has ever been able to refuse.

Two tables. `device` is a screen the bar has paired, named by a token in a
cookie; deleting the row is how one is revoked, which is the whole reason the
row exists rather than a signed cookie on its own. `pairing_code` is the short
code an admin reads out to a screen, hashed, single-use and short-lived.

Nothing changes behaviour by existing. The `devices_must_be_paired` option is
off until somebody turns it on, so a machine that upgrades into this goes on
working exactly as it did.

Revision ID: 0020
Revises: 0019
"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "device",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.UnicodeText(), nullable=False, server_default=""),
        sa.Column("role", sa.UnicodeText(), nullable=False,
                  server_default="control"),
        # Unique so that two devices cannot answer to one token, which would
        # make revoking one of them do nothing.
        sa.Column("token_hash", sa.UnicodeText(), nullable=False, unique=True),
        sa.Column("paired_by", sa.Integer(), sa.ForeignKey("user.id"),
                  nullable=True),
        sa.Column("created_at", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("last_seen", sa.Integer(), nullable=False,
                  server_default="0"),
    )
    # Every request carries the cookie, so this lookup is the one that has to
    # be cheap.
    op.create_index("ix_device_token_hash", "device", ["token_hash"])

    op.create_table(
        "pairing_code",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code_hash", sa.UnicodeText(), nullable=False),
        sa.Column("name", sa.UnicodeText(), nullable=False, server_default=""),
        sa.Column("role", sa.UnicodeText(), nullable=False,
                  server_default="control"),
        sa.Column("made_by", sa.Integer(), sa.ForeignKey("user.id"),
                  nullable=True),
        sa.Column("created_at", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("expires_at", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("used_at", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("used", sa.Boolean(), nullable=False, server_default="0"),
    )

    op.execute(
        "INSERT INTO option (key, value) "
        "SELECT 'devices_must_be_paired', '0' "
        "WHERE NOT EXISTS (SELECT 1 FROM option "
        "                  WHERE key = 'devices_must_be_paired')"
    )


def downgrade():
    op.execute("DELETE FROM option WHERE key = 'devices_must_be_paired'")
    op.drop_table("pairing_code")
    op.drop_index("ix_device_token_hash", table_name="device")
    op.drop_table("device")
