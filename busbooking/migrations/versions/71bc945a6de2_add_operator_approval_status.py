"""Add operator application approval status.

Revision ID: 71bc945a6de2
Revises: 3a1f8d7c92b4
Create Date: 2026-11-30 15:20:00
"""
from alembic import op
import sqlalchemy as sa


revision = "71bc945a6de2"
down_revision = "3a1f8d7c92b4"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("operators", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "approval_status",
                sa.String(length=20),
                nullable=False,
                server_default="approved",
            )
        )


def downgrade():
    with op.batch_alter_table("operators", schema=None) as batch_op:
        batch_op.drop_column("approval_status")
