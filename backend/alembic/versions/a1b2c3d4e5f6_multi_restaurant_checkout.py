"""multi_restaurant_checkout

Revision ID: a1b2c3d4e5f6
Revises: 9660475562a0
Create Date: 2026-12-23 18:05:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, None] = "9660475562a0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add restaurant_id to cart_items (nullable -> backfill from dishes -> NOT NULL)
    op.add_column("cart_items", sa.Column("restaurant_id", sa.String(length=16), nullable=True))
    op.execute(
        "UPDATE cart_items ci SET restaurant_id = d.restaurant_id "
        "FROM dishes d WHERE ci.dish_id = d.id AND ci.restaurant_id IS NULL"
    )
    op.alter_column("cart_items", "restaurant_id", existing_type=sa.String(length=16), nullable=False)
    op.create_foreign_key(
        "cart_items_restaurant_id_fkey",
        "cart_items",
        "restaurants",
        ["restaurant_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(op.f("ix_cart_items_restaurant_id"), "cart_items", ["restaurant_id"], unique=False)

    # 2. Extend order_confirmations for multi-restaurant & group checkouts
    op.alter_column("order_confirmations", "restaurant_id", existing_type=sa.String(length=16), nullable=True)
    op.add_column(
        "order_confirmations",
        sa.Column("restaurants_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("order_confirmations", sa.Column("checkout_id", sa.String(length=32), nullable=True))
    op.add_column("order_confirmations", sa.Column("group_id", sa.String(length=36), nullable=True))
    op.create_index(op.f("ix_order_confirmations_group_id"), "order_confirmations", ["group_id"], unique=False)

    # 3. Create parent checkouts table (single-use UNIQUE on confirmation_id)
    op.create_table(
        "checkouts",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("address_id", sa.String(length=36), nullable=False),
        sa.Column("confirmation_id", sa.String(length=64), nullable=False),
        sa.Column("group_id", sa.String(length=36), nullable=True),
        sa.Column("subtotal", sa.Integer(), nullable=False),
        sa.Column("delivery_fee", sa.Integer(), nullable=False),
        sa.Column("tax", sa.Integer(), nullable=False),
        sa.Column("total_amount", sa.Integer(), nullable=False),
        sa.Column("restaurant_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="PLACED"),
        sa.Column("delivery_address_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("high_value_confirmed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("restaurant_count >= 1", name="ck_checkouts_restaurant_count"),
        sa.CheckConstraint(
            "status IN ('PLACED', 'IN_PROGRESS', 'DELIVERED', 'PARTIAL_CANCELLED', 'ALL_CANCELLED')",
            name="ck_checkouts_status",
        ),
        sa.ForeignKeyConstraint(["address_id"], ["addresses.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["confirmation_id"], ["order_confirmations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("confirmation_id", name="uq_checkouts_confirmation_id"),
    )
    op.create_index(op.f("ix_checkouts_created_at"), "checkouts", ["created_at"], unique=False)
    op.create_index(op.f("ix_checkouts_group_id"), "checkouts", ["group_id"], unique=False)
    op.create_index(op.f("ix_checkouts_status"), "checkouts", ["status"], unique=False)
    op.create_index(op.f("ix_checkouts_user_id"), "checkouts", ["user_id"], unique=False)

    # 4. Link orders to parent checkout & allow 1 order per (confirmation_id, restaurant_id)
    op.add_column("orders", sa.Column("checkout_id", sa.String(length=32), nullable=True))
    op.create_foreign_key(
        "orders_checkout_id_fkey",
        "orders",
        "checkouts",
        ["checkout_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_orders_checkout_id"), "orders", ["checkout_id"], unique=False)
    op.drop_constraint("orders_confirmation_id_key", "orders", type_="unique")
    op.create_unique_constraint(
        "uq_orders_confirmation_restaurant",
        "orders",
        ["confirmation_id", "restaurant_id"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_orders_confirmation_restaurant", "orders", type_="unique")
    op.create_unique_constraint("orders_confirmation_id_key", "orders", ["confirmation_id"])
    op.drop_index(op.f("ix_orders_checkout_id"), table_name="orders")
    op.drop_constraint("orders_checkout_id_fkey", "orders", type_="foreignkey")
    op.drop_column("orders", "checkout_id")

    op.drop_index(op.f("ix_checkouts_user_id"), table_name="checkouts")
    op.drop_index(op.f("ix_checkouts_status"), table_name="checkouts")
    op.drop_index(op.f("ix_checkouts_group_id"), table_name="checkouts")
    op.drop_index(op.f("ix_checkouts_created_at"), table_name="checkouts")
    op.drop_table("checkouts")

    op.drop_index(op.f("ix_order_confirmations_group_id"), table_name="order_confirmations")
    op.drop_column("order_confirmations", "group_id")
    op.drop_column("order_confirmations", "checkout_id")
    op.drop_column("order_confirmations", "restaurants_snapshot")
    op.alter_column("order_confirmations", "restaurant_id", existing_type=sa.String(length=16), nullable=False)

    op.drop_index(op.f("ix_cart_items_restaurant_id"), table_name="cart_items")
    op.drop_constraint("cart_items_restaurant_id_fkey", "cart_items", type_="foreignkey")
    op.drop_column("cart_items", "restaurant_id")
