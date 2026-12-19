"""add upload_id to purchase_orders

Revision ID: be4e27aaed8e
Revises: b0e1901905ed
Create Date: 2026-10-12 00:23:37.066139

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'be4e27aaed8e'
down_revision: Union[str, Sequence[str], None] = 'b0e1901905ed'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('purchase_orders', sa.Column('upload_id', sa.Uuid(), nullable=True))
    op.create_unique_constraint('uq_purchase_order_upload_id', 'purchase_orders', ['upload_id'])
    op.create_foreign_key('fk_purchase_orders_upload_id_document_uploads', 'purchase_orders', 'document_uploads', ['upload_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('fk_purchase_orders_upload_id_document_uploads', 'purchase_orders', type_='foreignkey')
    op.drop_constraint('uq_purchase_order_upload_id', 'purchase_orders', type_='unique')
    op.drop_column('purchase_orders', 'upload_id')
