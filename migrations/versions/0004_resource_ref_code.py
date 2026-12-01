"""Lưu mã hiển thị (mã đơn EV0001) cạnh Ref để tool đơn hàng nhận mã thay UUID.

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE agent.resource_ref ADD COLUMN code VARCHAR(32)")
    op.execute(
        "CREATE INDEX ix_resource_ref_code ON agent.resource_ref (conversation_id, resource_type, code) "
        "WHERE code IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX agent.ix_resource_ref_code")
    op.execute("ALTER TABLE agent.resource_ref DROP COLUMN code")
