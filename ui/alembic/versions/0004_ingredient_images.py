"""pictures for ingredients, in both themes

Drinks have carried image_light and image_dark since 0001. Ingredients had no
picture at all, so a dispenser list or an ingredient picker had nothing to show
but a name.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("ingredient") as batch:
        batch.add_column(sa.Column("image_light", sa.UnicodeText(), server_default=""))
        batch.add_column(sa.Column("image_dark", sa.UnicodeText(), server_default=""))


def downgrade():
    with op.batch_alter_table("ingredient") as batch:
        batch.drop_column("image_dark")
        batch.drop_column("image_light")
