
"""add vendor customer and order line models

Revision ID: cd4a1a601472
Revises: 9f7af7769a7f
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "cd4a1a601472"
down_revision: Union[str, Sequence[str], None] = "9f7af7769a7f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "customers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("address", sa.String(500), nullable=True),
        sa.Column("city", sa.String(100), nullable=True),
        sa.Column("state", sa.String(100), nullable=True),
        sa.Column("country", sa.String(100), nullable=True),
        sa.Column("postal_code", sa.String(20), nullable=True),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("phone", sa.String(50), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_customers_name", "customers", ["name"])

    op.create_table(
        "vendors",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("address", sa.String(500), nullable=True),
        sa.Column("city", sa.String(100), nullable=True),
        sa.Column("state", sa.String(100), nullable=True),
        sa.Column("country", sa.String(100), nullable=True),
        sa.Column("postal_code", sa.String(20), nullable=True),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("phone", sa.String(50), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_vendors_name", "vendors", ["name"])

    op.add_column(
        "purchase_orders",
        sa.Column("vendor_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "purchase_orders",
        sa.Column("customer_id", sa.Uuid(), nullable=True),
    )
    op.add_column("purchase_orders", sa.Column("po_date", sa.Date(), nullable=True))
    op.add_column(
        "purchase_orders",
        sa.Column("requested_delivery_date", sa.Date(), nullable=True),
    )
    op.add_column(
        "purchase_orders",
        sa.Column("expected_delivery_date", sa.Date(), nullable=True),
    )
    op.add_column(
        "purchase_orders",
        sa.Column(
            "currency",
            sa.String(3),
            nullable=False,
            server_default="USD",
        ),
    )
    op.add_column(
        "purchase_orders",
        sa.Column("payment_terms", sa.String(100), nullable=True),
    )
    op.add_column(
        "purchase_orders",
        sa.Column("shipping_terms", sa.String(100), nullable=True),
    )

    for column_name in (
        "subtotal",
        "tax_amount",
        "shipping_amount",
        "discount_amount",
        "grand_total",
    ):
        op.add_column(
            "purchase_orders",
            sa.Column(
                column_name,
                sa.Numeric(19, 4),
                nullable=False,
                server_default="0",
            ),
        )

    op.add_column(
        "purchase_orders",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )

    op.create_index(
        "ix_purchase_orders_po_number",
        "purchase_orders",
        ["po_number"],
    )
    op.create_unique_constraint(
        "uq_purchase_order_customer_number",
        "purchase_orders",
        ["customer_id", "po_number"],
    )
    op.create_foreign_key(
        "fk_purchase_orders_customer_id_customers",
        "purchase_orders",
        "customers",
        ["customer_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_purchase_orders_vendor_id_vendors",
        "purchase_orders",
        "vendors",
        ["vendor_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.create_table(
        "order_lines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(), nullable=False),
        sa.Column("line_number", sa.Integer(), nullable=False),
        sa.Column("sku", sa.String(100), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "quantity",
            sa.Numeric(19, 4),
            nullable=False,
            server_default="1",
        ),
        sa.Column("unit", sa.String(30), nullable=True),
        sa.Column(
            "unit_price",
            sa.Numeric(19, 4),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "discount_amount",
            sa.Numeric(19, 4),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "tax_amount",
            sa.Numeric(19, 4),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "line_total",
            sa.Numeric(19, 4),
            nullable=False,
            server_default="0",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "purchase_order_id",
            "line_number",
            name="uq_order_line_number",
        ),
        sa.ForeignKeyConstraint(
            ["purchase_order_id"],
            ["purchase_orders.id"],
            name="fk_order_lines_purchase_order_id_purchase_orders",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_order_lines_purchase_order_id",
        "order_lines",
        ["purchase_order_id"],
    )

    # No legacy orders exist, so we can safely make the new references required.
    op.alter_column(
        "purchase_orders",
        "vendor_id",
        existing_type=sa.Uuid(),
        nullable=False,
    )
    op.alter_column(
        "purchase_orders",
        "customer_id",
        existing_type=sa.Uuid(),
        nullable=False,
    )

    # Defaults are needed only during the schema transition, not for future inserts.
    for column_name in (
        "currency",
        "subtotal",
        "tax_amount",
        "shipping_amount",
        "discount_amount",
        "grand_total",
    ):
        op.alter_column(
            "purchase_orders",
            column_name,
            server_default=None,
            existing_type=(
                sa.String(3)
                if column_name == "currency"
                else sa.Numeric(19, 4)
            ),
            existing_nullable=False,
        )

    for column_name, column_type in (
        ("quantity", sa.Numeric(19, 4)),
        ("unit_price", sa.Numeric(19, 4)),
        ("discount_amount", sa.Numeric(19, 4)),
        ("tax_amount", sa.Numeric(19, 4)),
        ("line_total", sa.Numeric(19, 4)),
    ):
        op.alter_column(
            "order_lines",
            column_name,
            server_default=None,
            existing_type=column_type,
            existing_nullable=False,
        )

    op.drop_column("purchase_orders", "customer_name")


def downgrade() -> None:
    # This downgrade restores the old schema, but cannot restore customer_name
    # values that were removed during upgrade.
    op.add_column(
        "purchase_orders",
        sa.Column("customer_name", sa.String(255), nullable=True),
    )
    op.execute(
        "UPDATE purchase_orders SET customer_name = 'Unknown customer' "
        "WHERE customer_name IS NULL"
    )
    op.alter_column(
        "purchase_orders",
        "customer_name",
        existing_type=sa.String(255),
        nullable=False,
    )

    op.drop_index(
        "ix_order_lines_purchase_order_id",
        table_name="order_lines",
    )
    op.drop_table("order_lines")

    op.drop_constraint(
        "fk_purchase_orders_vendor_id_vendors",
        "purchase_orders",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_purchase_orders_customer_id_customers",
        "purchase_orders",
        type_="foreignkey",
    )
    op.drop_constraint(
        "uq_purchase_order_customer_number",
        "purchase_orders",
        type_="unique",
    )
    op.drop_index(
        "ix_purchase_orders_po_number",
        table_name="purchase_orders",
    )

    for column_name in (
        "created_at",
        "grand_total",
        "discount_amount",
        "shipping_amount",
        "tax_amount",
        "subtotal",
        "shipping_terms",
        "payment_terms",
        "currency",
        "expected_delivery_date",
        "requested_delivery_date",
        "po_date",
        "customer_id",
        "vendor_id",
    ):
        op.drop_column("purchase_orders", column_name)

    op.drop_index("ix_vendors_name", table_name="vendors")
    op.drop_table("vendors")
    op.drop_index("ix_customers_name", table_name="customers")
    op.drop_table("customers")