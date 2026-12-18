"""Store monthly segment rates, immutable calculations and published estimates."""

import sqlalchemy as sa
from alembic import op

from kazikmi.db.index_schema_v1 import index_tables

revision = "90b517b1f5da"
down_revision = "c6f2a9418d30"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in index_tables(sa.MetaData()):
        table.create(op.get_bind(), checkfirst=False)


def downgrade() -> None:
    for table in reversed(index_tables(sa.MetaData())):
        op.drop_table(table.name)
