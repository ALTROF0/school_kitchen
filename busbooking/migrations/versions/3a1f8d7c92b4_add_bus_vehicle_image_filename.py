"""Add an optional uploaded vehicle image to buses.

Revision ID: 3a1f8d7c92b4
Revises: d8c751b347f0
Create Date: 2026-11-30 14:02:00
"""
from alembic import op
import sqlalchemy as sa


revision = "3a1f8d7c92b4"
down_revision = "d8c751b347f0"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("buses", schema=None) as batch_op:
        batch_op.add_column(sa.Column("vehicle_image_filename", sa.String(length=100), nullable=True))


def downgrade():
    with op.batch_alter_table("buses", schema=None) as batch_op:
        batch_op.drop_column("vehicle_image_filename")
