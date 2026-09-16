"""one tag, one thing

A tag in the base of a glass and a tag in a wristband are the same object to
the reader: a number it read off a chip. What differs is only what the bar has
decided the number means.

So the number moves into a table of its own and points at either a glass or a
person. Two tables each keeping their own uids would each be unique on their
own and neither would stop one tag being a glass and a wristband at once --
and which a scan found would then depend on the order the code happened to
look in. Uniqueness has to live in one place to mean anything, and a check
constraint says a tag is exactly one thing rather than both or neither.

`glass.nfc_uid` goes, backfilled into `tag` first. Glass keeps a `nfc_uid`
that reads the same as it always did, so nothing above the model has to know
where the number is kept.

`user.pin_hash` arrives in the same revision because it is the other half of
the same feature. A band is a username, not a password -- a tag's number is
readable by any phone that gets near it -- so staff tapping one still have to
prove it is them. Null everywhere: a staff member without a PIN logs in the
way they always did, and nobody becomes reachable by a tap and a guess.

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "tag",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("uid", sa.UnicodeText(), nullable=False),
        sa.Column("glass_id", sa.Integer(), sa.ForeignKey("glass.id"),
                  nullable=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user.id"),
                  nullable=True),
        sa.Column("retired", sa.Boolean(), nullable=False,
                  server_default="0"),
        sa.Column("created_at", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("uid", name="tag_uid_undx"),
        # One tag per glass: a glass with two is two glasses. Bands are
        # deliberately not unique per person -- they are lost and replaced.
        sa.UniqueConstraint("glass_id", name="tag_glass_undx"),
        sa.CheckConstraint("(glass_id IS NULL) != (user_id IS NULL)",
                           name="tag_is_one_thing"),
    )

    op.execute(
        "INSERT INTO tag (uid, glass_id, retired, created_at) "
        "SELECT nfc_uid, id, 0, created_at FROM glass"
    )

    with op.batch_alter_table("glass") as batch:
        batch.drop_column("nfc_uid")

    with op.batch_alter_table("user") as batch:
        batch.add_column(sa.Column("pin_hash", sa.UnicodeText(),
                                   nullable=True))


def downgrade():
    with op.batch_alter_table("user") as batch:
        batch.drop_column("pin_hash")

    with op.batch_alter_table("glass") as batch:
        batch.add_column(sa.Column("nfc_uid", sa.UnicodeText(), nullable=True))

    op.execute(
        "UPDATE glass SET nfc_uid = "
        "(SELECT uid FROM tag WHERE tag.glass_id = glass.id)"
    )
    # Wristbands have nowhere to go back to; they are dropped with the table.
    op.drop_table("tag")
