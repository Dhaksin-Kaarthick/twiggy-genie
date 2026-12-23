from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_eval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())

    profile: Mapped[Optional["UserProfile"]] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    addresses: Mapped[List["Address"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    cart: Mapped[Optional["Cart"]] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    checkouts: Mapped[List["Checkout"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    orders: Mapped[List["Order"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    confirmations: Mapped[List["OrderConfirmation"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    conversations: Mapped[List["Conversation"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class UserProfile(Base):
    __tablename__ = "user_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    diet: Mapped[str] = mapped_column(String(20), nullable=False, default="nonveg")
    allergens: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    default_budget: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    max_spice_level: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    preferred_city: Mapped[str] = mapped_column(String(64), nullable=False, default="Bengaluru")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="profile")

    __table_args__ = (
        CheckConstraint("diet IN ('veg', 'egg', 'nonveg', 'jain')", name="ck_user_profiles_diet"),
        CheckConstraint("max_spice_level IS NULL OR (max_spice_level >= 0 AND max_spice_level <= 5)", name="ck_user_profiles_spice"),
    )


class Address(Base):
    __tablename__ = "addresses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(60), nullable=False, default="Home")
    line1: Mapped[str] = mapped_column(String(255), nullable=False)
    city: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="addresses")


class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)  # R001..R120
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    city: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    cuisine: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    rating: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    open_hours: Mapped[str] = mapped_column(String(32), nullable=False)
    is_open: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    price_band: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())

    dishes: Mapped[List["Dish"]] = relationship(back_populates="restaurant", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("rating >= 0 AND rating <= 5", name="ck_restaurants_rating"),
        CheckConstraint("price_band >= 1 AND price_band <= 4", name="ck_restaurants_price_band"),
        Index("ix_restaurants_city_cuisine_open", "city", "cuisine", "is_open"),
    )


class Dish(Base):
    __tablename__ = "dishes"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)  # D0001..D3000
    restaurant_id: Mapped[str] = mapped_column(String(16), ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    veg_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    jain_friendly: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    spice_level: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    allergens: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    price: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    prep_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    rating: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())

    restaurant: Mapped["Restaurant"] = relationship(back_populates="dishes")

    __table_args__ = (
        CheckConstraint("veg_type IN ('veg', 'egg', 'nonveg')", name="ck_dishes_veg_type"),
        CheckConstraint("spice_level >= 0 AND spice_level <= 5", name="ck_dishes_spice_level"),
        CheckConstraint("price > 0", name="ck_dishes_price_positive"),
        CheckConstraint("prep_minutes > 0", name="ck_dishes_prep_positive"),
        CheckConstraint("rating >= 0 AND rating <= 5", name="ck_dishes_rating"),
        Index("ix_dishes_rest_diet_jain", "restaurant_id", "veg_type", "jain_friendly"),
        Index("ix_dishes_allergens_gin", "allergens", postgresql_using="gin"),
    )


class Cart(Base):
    __tablename__ = "carts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    restaurant_id: Mapped[Optional[str]] = mapped_column(String(16), ForeignKey("restaurants.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="cart")
    restaurant: Mapped[Optional["Restaurant"]] = relationship()
    items: Mapped[List["CartItem"]] = relationship(back_populates="cart", cascade="all, delete-orphan", order_by="CartItem.created_at")


class CartItem(Base):
    __tablename__ = "cart_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    cart_id: Mapped[str] = mapped_column(String(36), ForeignKey("carts.id", ondelete="CASCADE"), nullable=False, index=True)
    restaurant_id: Mapped[str] = mapped_column(String(16), ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False, index=True)
    dish_id: Mapped[str] = mapped_column(String(16), ForeignKey("dishes.id", ondelete="CASCADE"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())

    cart: Mapped["Cart"] = relationship(back_populates="items")
    restaurant: Mapped["Restaurant"] = relationship()
    dish: Mapped["Dish"] = relationship()

    __table_args__ = (
        UniqueConstraint("cart_id", "dish_id", name="uq_cart_items_cart_dish"),
        CheckConstraint("quantity > 0 AND quantity <= 50", name="ck_cart_items_quantity"),
        CheckConstraint("unit_price > 0", name="ck_cart_items_unit_price"),
    )


class Checkout(Base):
    __tablename__ = "checkouts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)  # CHK-XXXXXXXX
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    address_id: Mapped[str] = mapped_column(String(36), ForeignKey("addresses.id", ondelete="RESTRICT"), nullable=False)
    confirmation_id: Mapped[str] = mapped_column(String(64), ForeignKey("order_confirmations.id", ondelete="RESTRICT"), unique=True, nullable=False)
    group_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    subtotal: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_fee: Mapped[int] = mapped_column(Integer, nullable=False)
    tax: Mapped[int] = mapped_column(Integer, nullable=False)
    total_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    restaurant_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="PLACED", index=True)
    delivery_address_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    high_value_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="checkouts")
    orders: Mapped[List["Order"]] = relationship(back_populates="checkout")

    __table_args__ = (
        CheckConstraint("restaurant_count >= 1", name="ck_checkouts_restaurant_count"),
        CheckConstraint(
            "status IN ('PLACED', 'IN_PROGRESS', 'DELIVERED', 'PARTIAL_CANCELLED', 'ALL_CANCELLED')",
            name="ck_checkouts_status",
        ),
    )


class OrderConfirmation(Base):
    __tablename__ = "order_confirmations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # conf_<urlsafe_token>
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    restaurant_id: Mapped[Optional[str]] = mapped_column(String(16), ForeignKey("restaurants.id", ondelete="RESTRICT"), nullable=True)
    address_id: Mapped[str] = mapped_column(String(36), ForeignKey("addresses.id", ondelete="RESTRICT"), nullable=False)
    cart_snapshot: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    restaurants_snapshot: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSONB, nullable=True)
    cart_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    subtotal: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_fee: Mapped[int] = mapped_column(Integer, nullable=False)
    tax: Mapped[int] = mapped_column(Integer, nullable=False)
    total_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    eta_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    requires_high_value_confirm: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    order_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    checkout_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    group_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="confirmations")
    restaurant: Mapped[Optional["Restaurant"]] = relationship()
    address: Mapped["Address"] = relationship()


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)  # ORD-XXXXXXXX
    checkout_id: Mapped[Optional[str]] = mapped_column(String(32), ForeignKey("checkouts.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    restaurant_id: Mapped[str] = mapped_column(String(16), ForeignKey("restaurants.id", ondelete="RESTRICT"), nullable=False)
    address_id: Mapped[str] = mapped_column(String(36), ForeignKey("addresses.id", ondelete="RESTRICT"), nullable=False)
    confirmation_id: Mapped[str] = mapped_column(String(64), ForeignKey("order_confirmations.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="PLACED", index=True)
    subtotal: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_fee: Mapped[int] = mapped_column(Integer, nullable=False)
    tax: Mapped[int] = mapped_column(Integer, nullable=False)
    total_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    eta_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_address_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    high_value_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now())
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    checkout: Mapped[Optional["Checkout"]] = relationship(back_populates="orders")
    user: Mapped["User"] = relationship(back_populates="orders")
    restaurant: Mapped["Restaurant"] = relationship()
    items: Mapped[List["OrderItem"]] = relationship(back_populates="order", cascade="all, delete-orphan")
    status_history: Mapped[List["OrderStatusHistory"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="OrderStatusHistory.created_at",
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')",
            name="ck_orders_status",
        ),
        UniqueConstraint("confirmation_id", "restaurant_id", name="uq_orders_confirmation_restaurant"),
        Index("ix_orders_user_status", "user_id", "status"),
    )


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    order_id: Mapped[str] = mapped_column(String(32), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    dish_id: Mapped[str] = mapped_column(String(16), ForeignKey("dishes.id", ondelete="RESTRICT"), nullable=False)
    dish_name_snapshot: Mapped[str] = mapped_column(String(160), nullable=False)
    veg_type_snapshot: Mapped[str] = mapped_column(String(16), nullable=False)
    jain_friendly_snapshot: Mapped[bool] = mapped_column(Boolean, nullable=False)
    allergens_snapshot: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total: Mapped[int] = mapped_column(Integer, nullable=False)

    order: Mapped["Order"] = relationship(back_populates="items")
    dish: Mapped["Dish"] = relationship()


class OrderStatusHistory(Base):
    __tablename__ = "order_status_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    order_id: Mapped[str] = mapped_column(String(32), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    from_status: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    to_status: Mapped[str] = mapped_column(String(24), nullable=False)
    note: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    actor: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())

    order: Mapped["Order"] = relationship(back_populates="status_history")


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False, default="New Order Chat")
    pending_confirmation_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    awaiting_high_value_confirm: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="conversations")
    messages: Mapped[List["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.created_at",
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    conversation_id: Mapped[str] = mapped_column(String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    tool_trace: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")

    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant', 'system')", name="ck_messages_role"),
    )


class GroupOrder(Base):
    __tablename__ = "group_orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    invite_token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    owner_user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    address_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("addresses.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False, default="Group Feast")
    city: Mapped[str] = mapped_column(String(64), nullable=False, default="Bengaluru")
    budget_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="OPEN", index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    checkout_id: Mapped[Optional[str]] = mapped_column(String(32), ForeignKey("checkouts.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now())

    owner: Mapped["User"] = relationship()
    address: Mapped[Optional["Address"]] = relationship()
    participants: Mapped[List["GroupParticipant"]] = relationship(
        back_populates="group",
        cascade="all, delete-orphan",
        order_by="GroupParticipant.joined_at",
    )
    items: Mapped[List["GroupCartItem"]] = relationship(
        back_populates="group",
        cascade="all, delete-orphan",
        order_by="GroupCartItem.created_at",
    )

    __table_args__ = (
        CheckConstraint("status IN ('OPEN', 'LOCKED', 'CHECKED_OUT', 'EXPIRED', 'CANCELLED')", name="ck_group_orders_status"),
    )


class GroupParticipant(Base):
    __tablename__ = "group_participants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    group_id: Mapped[str] = mapped_column(String(36), ForeignKey("group_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    guest_session_token_hash: Mapped[Optional[str]] = mapped_column(String(64), unique=True, nullable=True)
    display_name: Mapped[str] = mapped_column(String(60), nullable=False)
    diet: Mapped[str] = mapped_column(String(20), nullable=False, default="nonveg")
    allergens: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    is_owner: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())

    group: Mapped["GroupOrder"] = relationship(back_populates="participants")
    items: Mapped[List["GroupCartItem"]] = relationship(back_populates="participant", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("diet IN ('veg', 'egg', 'nonveg', 'jain')", name="ck_group_participants_diet"),
        UniqueConstraint("group_id", "user_id", name="uq_group_participants_group_user"),
    )


class GroupCartItem(Base):
    __tablename__ = "group_cart_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    group_id: Mapped[str] = mapped_column(String(36), ForeignKey("group_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    participant_id: Mapped[str] = mapped_column(String(36), ForeignKey("group_participants.id", ondelete="CASCADE"), nullable=False, index=True)
    restaurant_id: Mapped[str] = mapped_column(String(16), ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False, index=True)
    dish_id: Mapped[str] = mapped_column(String(16), ForeignKey("dishes.id", ondelete="CASCADE"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, server_default=func.now())

    group: Mapped["GroupOrder"] = relationship(back_populates="items")
    participant: Mapped["GroupParticipant"] = relationship(back_populates="items")
    restaurant: Mapped["Restaurant"] = relationship()
    dish: Mapped["Dish"] = relationship()

    __table_args__ = (
        UniqueConstraint("group_id", "participant_id", "dish_id", name="uq_group_cart_items_grp_part_dish"),
        CheckConstraint("quantity > 0 AND quantity <= 50", name="ck_group_cart_items_quantity"),
        CheckConstraint("unit_price > 0", name="ck_group_cart_items_unit_price"),
    )
