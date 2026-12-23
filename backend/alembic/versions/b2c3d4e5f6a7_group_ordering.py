"""group_ordering

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-23 18:06:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "group_orders",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("invite_token", sa.String(length=64), nullable=False),
        sa.Column("owner_user_id", sa.String(length=36), nullable=False),
        sa.Column("address_id", sa.String(length=36), nullable=True),
        sa.Column("title", sa.String(length=120), nullable=False, server_default="Group Feast"),
        sa.Column("city", sa.String(length=64), nullable=False, server_default="Bengaluru"),
        sa.Column("budget_limit", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="OPEN"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("checkout_id", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('OPEN', 'LOCKED', 'CHECKED_OUT', 'EXPIRED', 'CANCELLED')", name="ck_group_orders_status"),
        sa.ForeignKeyConstraint(["address_id"], ["addresses.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["checkout_id"], ["checkouts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("invite_token", name="uq_group_orders_invite_token"),
    )
    op.create_index(op.f("ix_group_orders_expires_at"), "group_orders", ["expires_at"], unique=False)
    op.create_index(op.f("ix_group_orders_invite_token"), "group_orders", ["invite_token"], unique=True)
    op.create_index(op.f("ix_group_orders_owner_user_id"), "group_orders", ["owner_user_id"], unique=False)
    op.create_index(op.f("ix_group_orders_status"), "group_orders", ["status"], unique=False)

    op.create_table(
        "group_participants",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("group_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("guest_session_token_hash", sa.String(length=64), nullable=True),
        sa.Column("display_name", sa.String(length=60), nullable=False),
        sa.Column("diet", sa.String(length=20), nullable=False, server_default="nonveg"),
        sa.Column("allergens", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("is_owner", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("joined_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("diet IN ('veg', 'egg', 'nonveg', 'jain')", name="ck_group_participants_diet"),
        sa.ForeignKeyConstraint(["group_id"], ["group_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("guest_session_token_hash", name="uq_group_participants_guest_hash"),
        sa.UniqueConstraint("group_id", "user_id", name="uq_group_participants_group_user"),
    )
    op.create_index(op.f("ix_group_participants_group_id"), "group_participants", ["group_id"], unique=False)
    op.create_index(op.f("ix_group_participants_user_id"), "group_participants", ["user_id"], unique=False)

    op.create_table(
        "group_cart_items",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("group_id", sa.String(length=36), nullable=False),
        sa.Column("participant_id", sa.String(length=36), nullable=False),
        sa.Column("restaurant_id", sa.String(length=16), nullable=False),
        sa.Column("dish_id", sa.String(length=16), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("quantity > 0 AND quantity <= 50", name="ck_group_cart_items_quantity"),
        sa.CheckConstraint("unit_price > 0", name="ck_group_cart_items_unit_price"),
        sa.ForeignKeyConstraint(["dish_id"], ["dishes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["group_id"], ["group_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["participant_id"], ["group_participants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "participant_id", "dish_id", name="uq_group_cart_items_grp_part_dish"),
    )
    op.create_index(op.f("ix_group_cart_items_group_id"), "group_cart_items", ["group_id"], unique=False)
    op.create_index(op.f("ix_group_cart_items_participant_id"), "group_cart_items", ["participant_id"], unique=False)
    op.create_index(op.f("ix_group_cart_items_restaurant_id"), "group_cart_items", ["restaurant_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_group_cart_items_restaurant_id"), table_name="group_cart_items")
    op.drop_index(op.f("ix_group_cart_items_participant_id"), table_name="group_cart_items")
    op.drop_index(op.f("ix_group_cart_items_group_id"), table_name="group_cart_items")
    op.drop_table("group_cart_items")

    op.drop_index(op.f("ix_group_participants_user_id"), table_name="group_participants")
    op.drop_index(op.f("ix_group_participants_group_id"), table_name="group_participants")
    op.drop_table("group_participants")

    op.drop_index(op.f("ix_group_orders_status"), table_name="group_orders")
    op.drop_index(op.f("ix_group_orders_owner_user_id"), table_name="group_orders")
    op.drop_index(op.f("ix_group_orders_invite_token"), table_name="group_orders")
    op.drop_index(op.f("ix_group_orders_expires_at"), table_name="group_orders")
    op.drop_table("group_orders")
