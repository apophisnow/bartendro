"""entered is not seen

`last_seen` was set to the creation time by the model's constructor, so an
account an administrator entered for somebody who had not turned up yet read
as "seen today" -- which is the one question that column exists to answer.

Only staff and admins are corrected here, and that is not timidity. A guest row
is created by claiming a glass, which stamps `last_seen` in the same second as
`created_at`: for them the two being equal is the truth, and "clearing" it
would mark everybody who tapped a glass tonight as having never been here. A
staff or admin account is only ever entered on the people page, and logging in
stamps a later second, so the two being equal means nobody has ever used it.

No downgrade worth the name. The old value is not recoverable -- putting
`created_at` back would re-assert the very thing this corrects -- so stepping
back leaves these rows saying "never", which is at least true.

Revision ID: 0013
Revises: 0012
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(sa.text(
        "UPDATE user SET last_seen = 0 "
        " WHERE role != 'guest' AND last_seen = created_at AND created_at != 0"
    ))


def downgrade():
    pass
