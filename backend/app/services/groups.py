"""Secure group-ordering service layer.

Supports shareable opaque invite links, authenticated and scoped guest
participants, participant-level dietary/allergen enforcement, owner-only
multi-restaurant atomic checkout, and real-time SSE updates.
"""
from __future__ import annotations

from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import time
from typing import Any, Optional

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.config import get_settings
from app.guardrails import (
    GuardrailViolation,
    find_allergen_conflicts,
    is_diet_compatible,
    normalize_allergens,
    validate_budget,
    validate_dish_for_profile,
    validate_restaurant_open,
)
from app.models import (
    Address,
    Checkout,
    Dish,
    GroupCartItem,
    GroupOrder,
    GroupParticipant,
    Order,
    OrderConfirmation,
    OrderItem,
    OrderStatusHistory,
    Restaurant,
    User,
    UserProfile,
    new_uuid,
)
from app.security import (
    compute_cart_fingerprint,
    generate_checkout_id,
    generate_confirmation_id,
    generate_group_invite_token,
    generate_guest_token,
    generate_order_id,
    hash_token,
)
from app.services.commerce import (
    CommerceError,
    _compute_bill,
    _resolve_virtual_address,
    _serialize_restaurant,
)
from app.services.eta import CITY_CENTERS, MAX_DELIVERY_DISTANCE_KM, is_delivery_area_supported
from app.services.events import order_event_hub


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def group_event_channel(group_id: str) -> str:
    return f"group:{group_id}"


_DIET_STRICTNESS: dict[str, int] = {
    "nonveg": 0,
    "egg": 1,
    "veg": 2,
    "jain": 3,
}


def _strictest_diet(base_diet: str, requested_diet: Optional[str]) -> str:
    """Never allow an authenticated participant to weaken their profile diet."""
    base = (base_diet or "nonveg").strip().lower()
    if not requested_diet:
        return base
    req = requested_diet.strip().lower()
    if _DIET_STRICTNESS.get(req, 0) >= _DIET_STRICTNESS.get(base, 0):
        return req
    return base


class _SlidingWindowRateLimiter:
    """Lightweight single-instance sliding-window limiter with bounded memory."""

    def __init__(self, max_requests: int = 40, window_seconds: int = 60, max_keys: int = 5000) -> None:
        self._max = max_requests
        self._window = window_seconds
        self._max_keys = max_keys
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._ops = 0

    def _prune(self, now: float) -> None:
        cutoff = now - self._window
        stale_keys = [k for k, dq in self._hits.items() if not dq or dq[-1] < cutoff]
        for k in stale_keys:
            self._hits.pop(k, None)
        # Hard cap safeguard against IP-spray memory exhaustion
        if len(self._hits) > self._max_keys:
            overflow = len(self._hits) - self._max_keys
            for k in list(self._hits.keys())[:overflow]:
                self._hits.pop(k, None)

    def check(self, key: str) -> None:
        now = time.monotonic()
        self._ops += 1
        if self._ops % 100 == 0 or len(self._hits) > self._max_keys:
            self._prune(now)
        dq = self._hits[key]
        cutoff = now - self._window
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= self._max:
            raise CommerceError(
                "RATE_LIMITED",
                "Too many group ordering requests. Please wait a moment and try again.",
                429,
            )
        dq.append(now)


group_rate_limiter = _SlidingWindowRateLimiter(max_requests=45, window_seconds=60)


def _pseudo_profile(diet: str, allergens: list[str], budget: Optional[int], city: str) -> UserProfile:
    return UserProfile(
        user_id="group-participant",
        diet=diet,
        allergens=list(allergens or []),
        default_budget=budget,
        preferred_city=city,
    )


async def _load_group_by_token(
    db: AsyncSession,
    invite_token: str,
    lock: bool = False,
) -> GroupOrder:
    if lock:
        await db.execute(select(GroupOrder.id).where(GroupOrder.invite_token == invite_token).with_for_update())
    res = await db.execute(
        select(GroupOrder)
        .options(
            joinedload(GroupOrder.address),
            selectinload(GroupOrder.participants),
            selectinload(GroupOrder.items).joinedload(GroupCartItem.dish).joinedload(Dish.restaurant),
            selectinload(GroupOrder.items).joinedload(GroupCartItem.participant),
        )
        .where(GroupOrder.invite_token == invite_token)
        .execution_options(populate_existing=True)
    )
    group = res.unique().scalar_one_or_none()
    if group is None:
        raise CommerceError("GROUP_NOT_FOUND", "Group order link is invalid or does not exist.", 404)
    if group.status == "OPEN" and group.expires_at <= _utcnow():
        group.status = "EXPIRED"
        group.updated_at = _utcnow()
        await db.commit()
    return group


def _ensure_group_open(group: GroupOrder) -> None:
    if group.status == "EXPIRED" or group.expires_at <= _utcnow():
        raise CommerceError("GROUP_EXPIRED", "This group order link has expired.", 410)
    if group.status == "CHECKED_OUT":
        raise CommerceError("GROUP_ALREADY_CHECKED_OUT", "This group order has already been placed.", 409)
    if group.status == "CANCELLED":
        raise CommerceError("GROUP_CANCELLED", "This group order was cancelled by the owner.", 409)
    if group.status != "OPEN":
        raise CommerceError("GROUP_NOT_OPEN", f"Group order is currently {group.status}.", 409)


def _resolve_participant(
    group: GroupOrder,
    auth_user: Optional[User],
    guest_token: Optional[str],
) -> Optional[GroupParticipant]:
    if auth_user is not None:
        found = next((p for p in group.participants if p.user_id == auth_user.id), None)
        if found is not None:
            return found
    if guest_token:
        h = hash_token(guest_token.strip())
        found = next((p for p in group.participants if p.guest_session_token_hash == h), None)
        if found is not None:
            return found
    return None


def _compute_group_summary(
    group: GroupOrder,
    viewer_participant: Optional[GroupParticipant],
    include_private_address: bool = False,
) -> dict[str, Any]:
    settings = get_settings()
    # Resolve reference address for delivery/ETA (NEVER leak owner's line1 to guests!)
    addr = group.address
    if addr is None:
        lat, lng = CITY_CENTERS.get(group.city, (12.9716, 77.5946))
        addr = Address(
            id="virtual",
            user_id="group",
            label="City Center",
            line1=group.city,
            city=group.city,
            lat=lat,
            lng=lng,
            is_default=True,
        )

    by_rest: dict[str, tuple[Restaurant, list[dict[str, Any]]]] = {}
    is_member = viewer_participant is not None
    contrib_map: dict[str, dict[str, Any]] = {
        p.id: {
            "participant_id": p.id,
            "display_name": p.display_name,
            "diet": p.diet if is_member else None,
            "allergens": list(p.allergens or []) if is_member else [],
            "is_owner": p.is_owner,
            "is_guest": p.user_id is None,
            "item_count": 0,
            "subtotal": 0,
            "estimated_total_share": 0,
            "items": [],
        }
        for p in group.participants
    }

    safety_issues: list[dict[str, Any]] = []
    flat_items: list[dict[str, Any]] = []

    for ci in group.items:
        p = ci.participant
        d = ci.dish
        r = ci.dish.restaurant
        diet_ok = is_diet_compatible(d, p.diet)
        conflicts = find_allergen_conflicts(d, p.allergens or [])
        safe_for_participant = bool(diet_ok and not conflicts)
        if not safe_for_participant and is_member:
            reason = (
                f"Violates {p.display_name}'s {p.diet} diet"
                if not diet_ok
                else f"Contains {', '.join(conflicts)} (avoided by {p.display_name})"
            )
            safety_issues.append({
                "participant_id": p.id,
                "participant_name": p.display_name,
                "dish_id": d.id,
                "dish_name": d.name,
                "reason": reason,
            })

        line_total = d.price * ci.quantity
        item_out = {
            "id": ci.id,
            "dish_id": d.id,
            "restaurant_id": r.id,
            "restaurant_name": r.name,
            "participant_id": p.id,
            "participant_name": p.display_name,
            "participant_diet": p.diet if is_member else None,
            "name": d.name,
            "veg_type": d.veg_type,
            "jain_friendly": d.jain_friendly,
            "spice_level": d.spice_level,
            "allergens": list(d.allergens or []),
            "prep_minutes": d.prep_minutes,
            "quantity": ci.quantity,
            "unit_price": d.price,
            "line_total": line_total,
            "safe_for_participant": safe_for_participant,
            "can_edit": bool(
                viewer_participant is not None
                and (viewer_participant.id == p.id or viewer_participant.is_owner)
            ),
        }
        flat_items.append(item_out)
        if r.id not in by_rest:
            by_rest[r.id] = (r, [])
        by_rest[r.id][1].append(item_out)
        if p.id in contrib_map:
            contrib_map[p.id]["item_count"] += ci.quantity
            contrib_map[p.id]["subtotal"] += line_total
            contrib_map[p.id]["items"].append(item_out)

    groups_out: list[dict[str, Any]] = []
    agg_sub = 0
    agg_deliv = 0
    agg_tax = 0
    agg_total = 0
    max_eta: Optional[dict[str, Any]] = None

    for rid in sorted(by_rest.keys()):
        r_obj, r_items = by_rest[rid]
        bill = _compute_bill(r_items, r_obj, addr)
        groups_out.append({
            "restaurant": _serialize_restaurant(r_obj, addr),
            "items": r_items,
            "item_count": sum(i["quantity"] for i in r_items),
            "subtotal": int(bill["subtotal"]),
            "delivery_fee": int(bill["delivery_fee"]),
            "tax": int(bill["tax"]),
            "total_amount": int(bill["total_amount"]),
            "eta": bill["eta"],
        })
        agg_sub += int(bill["subtotal"])
        agg_deliv += int(bill["delivery_fee"])
        agg_tax += int(bill["tax"])
        agg_total += int(bill["total_amount"])
        if max_eta is None or int(bill["eta"]["eta_minutes"]) >= int(max_eta["eta_minutes"]):
            max_eta = bill["eta"]

    # Fair proportional share of delivery + tax across contributing participants
    extra_fees = agg_deliv + agg_tax
    active_parts = [c for c in contrib_map.values() if c["subtotal"] > 0]
    if agg_sub > 0 and active_parts:
        distributed = 0
        for idx, c in enumerate(active_parts):
            if idx == len(active_parts) - 1:
                share = extra_fees - distributed
            else:
                share = round(extra_fees * (c["subtotal"] / agg_sub))
                distributed += share
            c["estimated_total_share"] = c["subtotal"] + share

    out: dict[str, Any] = {
        "group_id": group.id,
        "invite_token": group.invite_token,
        "title": group.title,
        "city": group.city,
        "status": group.status,
        "budget_limit": group.budget_limit,
        "expires_at": group.expires_at.isoformat(),
        "checkout_id": group.checkout_id,
        "participant_count": len(group.participants),
        "participants": list(contrib_map.values()),
        "restaurants": groups_out,
        "restaurant_count": len(groups_out),
        "items": flat_items,
        "item_count": sum(i["quantity"] for i in flat_items),
        "subtotal": agg_sub,
        "delivery_fee": agg_deliv,
        "tax": agg_tax,
        "total_amount": agg_total,
        "eta": max_eta,
        "requires_high_value_confirm": agg_total > settings.HIGH_VALUE_THRESHOLD_INR,
        "high_value_threshold": settings.HIGH_VALUE_THRESHOLD_INR,
        "safety_issues": safety_issues,
        "within_group_budget": True if not group.budget_limit else agg_total <= group.budget_limit,
        "viewer": (
            {
                "participant_id": viewer_participant.id,
                "display_name": viewer_participant.display_name,
                "diet": viewer_participant.diet,
                "allergens": list(viewer_participant.allergens or []),
                "is_owner": viewer_participant.is_owner,
                "is_guest": viewer_participant.user_id is None,
            }
            if viewer_participant is not None
            else None
        ),
    }
    if include_private_address and group.address is not None:
        out["delivery_address"] = {
            "id": group.address.id,
            "label": group.address.label,
            "line1": group.address.line1,
            "city": group.address.city,
        }
    return out


async def _publish_group_update(db: AsyncSession, invite_token: str, event_type: str = "group_updated") -> dict[str, Any]:
    refreshed = await _load_group_by_token(db, invite_token)
    payload = _compute_group_summary(refreshed, viewer_participant=None, include_private_address=False)
    await order_event_hub.publish(
        group_event_channel(refreshed.id),
        {"type": event_type, "group": payload},
    )
    return payload


# =========================================================================
# Group CRUD & Membership
# =========================================================================
async def create_group(
    db: AsyncSession,
    owner: User,
    title: str = "Group Feast",
    city: Optional[str] = None,
    budget_limit: Optional[int] = None,
    expires_in_minutes: int = 120,
    address_id: Optional[str] = None,
) -> dict[str, Any]:
    profile = owner.profile
    effective_city = (city or (profile.preferred_city if profile else "") or "Bengaluru").strip()
    if effective_city not in CITY_CENTERS:
        raise CommerceError("INVALID_CITY", f"Unsupported city '{effective_city}'.", 400)

    # Only attach an owner address matching the group's city (never fall back to a wrong city).
    addrs = list(owner.addresses or [])
    addr: Optional[Address] = None
    if address_id:
        addr = next((a for a in addrs if a.id == address_id), None)
        if addr is None:
            raise CommerceError("ADDRESS_NOT_FOUND", "Selected address does not belong to you.", 404)
        if addr.city.strip().lower() != effective_city.lower():
            raise CommerceError(
                "OUT_OF_DELIVERY_AREA",
                f"Selected address city '{addr.city}' does not match group city '{effective_city}'.",
                400,
            )
    else:
        addr = next((a for a in addrs if a.is_default and a.city.lower() == effective_city.lower()), None)
        if addr is None:
            addr = next((a for a in addrs if a.city.lower() == effective_city.lower()), None)

    ttl = max(15, min(int(expires_in_minutes), 720))
    now = _utcnow()
    group = GroupOrder(
        id=new_uuid(),
        invite_token=generate_group_invite_token(),
        owner_user_id=owner.id,
        address_id=addr.id if addr else None,
        title=title.strip()[:120] or "Group Feast",
        city=effective_city,
        budget_limit=budget_limit if (budget_limit and budget_limit > 0) else None,
        status="OPEN",
        expires_at=now + timedelta(minutes=ttl),
        created_at=now,
        updated_at=now,
    )
    owner_part = GroupParticipant(
        id=new_uuid(),
        group_id=group.id,
        user_id=owner.id,
        display_name=(owner.full_name or "Host").strip()[:60],
        diet=profile.diet if profile else "nonveg",
        allergens=sorted(normalize_allergens(profile.allergens if profile else [])),
        is_owner=True,
        joined_at=now,
    )
    db.add(group)
    await db.flush()
    db.add(owner_part)
    await db.commit()

    loaded = await _load_group_by_token(db, group.invite_token)
    viewer = _resolve_participant(loaded, owner, None)
    return _compute_group_summary(loaded, viewer, include_private_address=True)


async def list_user_groups(db: AsyncSession, user: User) -> list[dict[str, Any]]:
    p_res = await db.execute(select(GroupParticipant.group_id).where(GroupParticipant.user_id == user.id))
    gids = [row[0] for row in p_res.all()]
    if not gids:
        return []
    res = await db.execute(
        select(GroupOrder)
        .options(selectinload(GroupOrder.participants), selectinload(GroupOrder.items))
        .where(GroupOrder.id.in_(gids))
        .order_by(GroupOrder.created_at.desc())
        .limit(20)
    )
    out = []
    now = _utcnow()
    for g in res.scalars().all():
        status = "EXPIRED" if (g.status == "OPEN" and g.expires_at <= now) else g.status
        out.append({
            "group_id": g.id,
            "invite_token": g.invite_token,
            "title": g.title,
            "city": g.city,
            "status": status,
            "is_owner": g.owner_user_id == user.id,
            "participant_count": len(g.participants),
            "item_count": sum(i.quantity for i in g.items),
            "expires_at": g.expires_at.isoformat(),
            "checkout_id": g.checkout_id,
        })
    return out


async def get_group(
    db: AsyncSession,
    invite_token: str,
    auth_user: Optional[User] = None,
    guest_token: Optional[str] = None,
) -> dict[str, Any]:
    group = await _load_group_by_token(db, invite_token)
    viewer = _resolve_participant(group, auth_user, guest_token)
    is_owner = bool(auth_user and group.owner_user_id == auth_user.id)
    return _compute_group_summary(group, viewer, include_private_address=is_owner)


async def join_group(
    db: AsyncSession,
    invite_token: str,
    display_name: str,
    diet: Optional[str] = None,
    allergens: Optional[list[str]] = None,
    auth_user: Optional[User] = None,
    guest_token: Optional[str] = None,
) -> dict[str, Any]:
    group = await _load_group_by_token(db, invite_token, lock=True)
    _ensure_group_open(group)

    existing = _resolve_participant(group, auth_user, guest_token)
    if existing is not None:
        if auth_user is not None and auth_user.profile is not None:
            # Authenticated users may ONLY tighten (never weaken) their saved profile restrictions.
            existing.diet = _strictest_diet(auth_user.profile.diet, diet or existing.diet)
            existing.allergens = sorted(
                normalize_allergens(auth_user.profile.allergens)
                | normalize_allergens(existing.allergens)
                | normalize_allergens(allergens)
            )
        else:
            if diet:
                existing.diet = diet
            if allergens is not None:
                existing.allergens = sorted(normalize_allergens(allergens))
        if display_name.strip():
            existing.display_name = display_name.strip()[:60]
        await db.commit()
        loaded = await _load_group_by_token(db, invite_token)
        viewer = _resolve_participant(loaded, auth_user, guest_token)
        await _publish_group_update(db, invite_token)
        return {"guest_token": None, "group": _compute_group_summary(loaded, viewer, include_private_address=bool(auth_user and loaded.owner_user_id == auth_user.id))}

    clean_name = display_name.strip()[:60]
    if not clean_name:
        raise CommerceError("INVALID_NAME", "Please provide a display name to join this group.", 400)

    new_guest_tok: Optional[str] = None
    tok_hash: Optional[str] = None
    if auth_user is not None:
        profile = auth_user.profile
        eff_diet = _strictest_diet(profile.diet if profile else "nonveg", diet)
        eff_allergens = sorted(normalize_allergens(profile.allergens if profile else []) | normalize_allergens(allergens))
        user_id_val: Optional[str] = auth_user.id
    else:
        eff_diet = diet or "veg"
        eff_allergens = sorted(normalize_allergens(allergens))
        user_id_val = None
        new_guest_tok = generate_guest_token()
        tok_hash = hash_token(new_guest_tok)

    part = GroupParticipant(
        id=new_uuid(),
        group_id=group.id,
        user_id=user_id_val,
        guest_session_token_hash=tok_hash,
        display_name=clean_name,
        diet=eff_diet,
        allergens=eff_allergens,
        is_owner=False,
    )
    db.add(part)
    await db.commit()

    await _publish_group_update(db, invite_token)
    loaded = await _load_group_by_token(db, invite_token)
    viewer = _resolve_participant(loaded, auth_user, new_guest_tok or guest_token)
    return {
        "guest_token": new_guest_tok,
        "group": _compute_group_summary(loaded, viewer, include_private_address=False),
    }


async def leave_group(
    db: AsyncSession,
    invite_token: str,
    auth_user: Optional[User] = None,
    guest_token: Optional[str] = None,
) -> dict[str, Any]:
    group = await _load_group_by_token(db, invite_token, lock=True)
    _ensure_group_open(group)
    viewer = _resolve_participant(group, auth_user, guest_token)
    if viewer is None:
        raise CommerceError("GROUP_MEMBERSHIP_REQUIRED", "You are not a participant in this group.", 403)
    if viewer.is_owner:
        raise CommerceError("OWNER_CANNOT_LEAVE", "The group owner cannot leave; cancel the group instead.", 400)
    await db.delete(viewer)
    await db.commit()
    return await _publish_group_update(db, invite_token)


# =========================================================================
# Shared Group Basket Mutations (Participant-Level Safety & Ownership)
# =========================================================================
async def add_or_update_group_item(
    db: AsyncSession,
    invite_token: str,
    dish_id: str,
    quantity: int = 1,
    operation: str = "add",
    auth_user: Optional[User] = None,
    guest_token: Optional[str] = None,
    item_id: Optional[str] = None,
) -> dict[str, Any]:
    op = (operation or "add").strip().lower()
    if op not in ("add", "set", "remove"):
        raise CommerceError("INVALID_OPERATION", "Use 'add', 'set', or 'remove'.", 400)

    group = await _load_group_by_token(db, invite_token, lock=True)
    _ensure_group_open(group)
    viewer = _resolve_participant(group, auth_user, guest_token)
    if viewer is None:
        raise CommerceError("GROUP_MEMBERSHIP_REQUIRED", "Join the group before editing the shared basket.", 403)

    dish_id_norm = dish_id.strip().upper() if dish_id else ""

    # Removal / set 0 — enforce item ownership (participant owns item OR owner resolves conflict)
    if op == "remove" or (op == "set" and quantity == 0):
        target: Optional[GroupCartItem] = None
        if item_id:
            target = next((i for i in group.items if i.id == item_id), None)
        else:
            target = next((i for i in group.items if i.participant_id == viewer.id and i.dish_id == dish_id_norm), None)
        if target is None:
            raise CommerceError("CART_ITEM_NOT_FOUND", "Item not found in this group basket.", 404)
        if target.participant_id != viewer.id and not viewer.is_owner:
            raise CommerceError("ITEM_NOT_OWNED", "You can only remove your own items from the group basket.", 403)
        await db.delete(target)
        group.updated_at = _utcnow()
        await db.commit()
        await _publish_group_update(db, invite_token)
        loaded = await _load_group_by_token(db, invite_token)
        return _compute_group_summary(loaded, _resolve_participant(loaded, auth_user, guest_token), include_private_address=viewer.is_owner)

    if quantity < 1 or quantity > 50:
        raise CommerceError("INVALID_QUANTITY", "Quantity must be between 1 and 50.", 400)

    d_res = await db.execute(select(Dish).options(joinedload(Dish.restaurant)).where(Dish.id == dish_id_norm))
    dish = d_res.unique().scalar_one_or_none()
    if dish is None:
        raise CommerceError("DISH_NOT_FOUND", f"Dish '{dish_id_norm}' does not exist.", 404)
    restaurant = dish.restaurant

    # Validate city match, open status, AND THIS PARTICIPANT'S own diet/allergens
    if restaurant.city.strip().lower() != group.city.strip().lower():
        raise CommerceError(
            "OUT_OF_DELIVERY_AREA",
            f"{restaurant.name} is in {restaurant.city}, outside this group's city ({group.city}).",
            400,
        )
    p_profile = _pseudo_profile(viewer.diet, viewer.allergens, group.budget_limit, group.city)
    try:
        validate_restaurant_open(restaurant)
        validate_dish_for_profile(dish, p_profile)
    except GuardrailViolation as gv:
        raise CommerceError(
            gv.code,
            f"[{viewer.display_name}] {gv.message}",
            400,
            details={"participant_name": viewer.display_name, **gv.details},
        )

    existing = next((i for i in group.items if i.participant_id == viewer.id and i.dish_id == dish.id), None)
    desired_qty = int(quantity) if op == "set" else ((existing.quantity + int(quantity)) if existing else int(quantity))
    if desired_qty > 50:
        raise CommerceError("INVALID_QUANTITY", "Quantity per dish per participant cannot exceed 50.", 400)

    stmt = pg_insert(GroupCartItem).values(
        id=new_uuid(),
        group_id=group.id,
        participant_id=viewer.id,
        restaurant_id=restaurant.id,
        dish_id=dish.id,
        quantity=desired_qty,
        unit_price=dish.price,
    ).on_conflict_do_update(
        constraint="uq_group_cart_items_grp_part_dish",
        set_={"quantity": desired_qty, "unit_price": dish.price, "updated_at": _utcnow()},
    )
    await db.execute(stmt)
    group.updated_at = _utcnow()
    await db.commit()

    await _publish_group_update(db, invite_token)
    loaded = await _load_group_by_token(db, invite_token)
    return _compute_group_summary(loaded, _resolve_participant(loaded, auth_user, guest_token), include_private_address=viewer.is_owner)


# =========================================================================
# Owner-Only Consolidated Multi-Restaurant Group Checkout
# =========================================================================
async def preview_group_checkout(
    db: AsyncSession,
    invite_token: str,
    owner: User,
    address_id: Optional[str] = None,
    allow_over_budget: bool = False,
) -> dict[str, Any]:
    settings = get_settings()
    group = await _load_group_by_token(db, invite_token, lock=True)
    _ensure_group_open(group)
    if group.owner_user_id != owner.id:
        raise CommerceError("OWNER_REQUIRED", "Only the group owner can preview and place the group checkout.", 403)
    if not group.items:
        raise CommerceError("EMPTY_CART", "Group basket is empty. Add items before previewing checkout.", 400)

    # Resolve owner's delivery address
    addrs = list(owner.addresses or [])
    addr: Optional[Address] = None
    if address_id:
        addr = next((a for a in addrs if a.id == address_id), None)
    elif group.address_id:
        addr = next((a for a in addrs if a.id == group.address_id), None)
    if addr is None:
        addr = next((a for a in addrs if a.is_default and a.city.lower() == group.city.lower()), None) or (addrs[0] if addrs else None)
    if addr is None:
        raise CommerceError("ADDRESS_REQUIRED", "Group owner must have a saved delivery address before checkout.", 400)

    group.address_id = addr.id

    # Revalidate EVERY item against ITS OWNING participant's diet/allergens + restaurant status
    by_rest: dict[str, tuple[Restaurant, list[dict[str, Any]]]] = {}
    flat_snap: list[dict[str, Any]] = []
    for ci in group.items:
        p = ci.participant
        d = ci.dish
        r = ci.dish.restaurant
        p_profile = _pseudo_profile(p.diet, p.allergens, group.budget_limit, group.city)
        try:
            validate_restaurant_open(r)
            validate_dish_for_profile(d, p_profile)
        except GuardrailViolation as gv:
            raise CommerceError(
                gv.code,
                f"Blocked for participant '{p.display_name}' ({d.name}): {gv.message}",
                400,
                details={"participant_id": p.id, "participant_name": p.display_name, "dish_id": d.id, **gv.details},
            )
        entry = {
            "dish_id": d.id,
            "restaurant_id": r.id,
            "restaurant_name": r.name,
            "participant_id": p.id,
            "participant_name": p.display_name,
            "name": d.name,
            "veg_type": d.veg_type,
            "jain_friendly": d.jain_friendly,
            "allergens": list(d.allergens or []),
            "prep_minutes": d.prep_minutes,
            "quantity": ci.quantity,
            "unit_price": d.price,
            "line_total": d.price * ci.quantity,
        }
        flat_snap.append(entry)
        if r.id not in by_rest:
            by_rest[r.id] = (r, [])
        by_rest[r.id][1].append(entry)

    checkout_groups: list[dict[str, Any]] = []
    agg_sub = agg_deliv = agg_tax = agg_total = 0
    max_eta: Optional[dict[str, Any]] = None
    for rid in sorted(by_rest.keys()):
        r_obj, r_items = by_rest[rid]
        bill = _compute_bill(r_items, r_obj, addr)
        area_ok, area_reason = is_delivery_area_supported(r_obj.city, addr.city, float(bill["eta"]["distance_km"]))
        if not area_ok:
            raise CommerceError("OUT_OF_DELIVERY_AREA", area_reason or "Outside delivery area.", 400)
        checkout_groups.append({
            "restaurant": _serialize_restaurant(r_obj, addr),
            "items": r_items,
            "subtotal": int(bill["subtotal"]),
            "delivery_fee": int(bill["delivery_fee"]),
            "tax": int(bill["tax"]),
            "total_amount": int(bill["total_amount"]),
            "eta": bill["eta"],
        })
        agg_sub += int(bill["subtotal"])
        agg_deliv += int(bill["delivery_fee"])
        agg_tax += int(bill["tax"])
        agg_total += int(bill["total_amount"])
        if max_eta is None or int(bill["eta"]["eta_minutes"]) >= int(max_eta["eta_minutes"]):
            max_eta = bill["eta"]

    assert max_eta is not None
    effective_limit = group.budget_limit
    if effective_limit and agg_total > effective_limit and not allow_over_budget:
        try:
            validate_budget(
                total_amount=agg_total,
                profile=None,
                explicit_max_budget=effective_limit,
                subtotal=agg_sub,
                delivery_fee=agg_deliv,
                tax=agg_tax,
                tax_rate=settings.TAX_RATE,
            )
        except GuardrailViolation as gv:
            raise CommerceError(gv.code, gv.message, 400, details=gv.details)

    requires_hv = agg_total > settings.HIGH_VALUE_THRESHOLD_INR
    conf_id = generate_confirmation_id()
    expires_at = _utcnow() + timedelta(seconds=settings.CONFIRMATION_TTL_SECONDS)
    single_rest_id = checkout_groups[0]["restaurant"]["id"] if len(checkout_groups) == 1 else None
    fp = compute_cart_fingerprint(single_rest_id, flat_snap, addr.id, group_id=group.id)

    conf = OrderConfirmation(
        id=conf_id,
        user_id=owner.id,
        restaurant_id=single_rest_id,
        address_id=addr.id,
        cart_snapshot=flat_snap,
        restaurants_snapshot=checkout_groups,
        cart_fingerprint=fp,
        subtotal=agg_sub,
        delivery_fee=agg_deliv,
        tax=agg_tax,
        total_amount=agg_total,
        eta_minutes=int(max_eta["eta_minutes"]),
        requires_high_value_confirm=requires_hv,
        expires_at=expires_at,
        group_id=group.id,
    )
    db.add(conf)
    await db.commit()

    return {
        "confirmation_id": conf_id,
        "group_id": group.id,
        "expires_at": expires_at.isoformat(),
        "ttl_seconds": settings.CONFIRMATION_TTL_SECONDS,
        "restaurant": checkout_groups[0]["restaurant"],
        "checkout_groups": checkout_groups,
        "restaurant_count": len(checkout_groups),
        "is_multi_restaurant": len(checkout_groups) > 1,
        "delivery_address": {
            "id": addr.id,
            "label": addr.label,
            "line1": addr.line1,
            "city": addr.city,
            "lat": addr.lat,
            "lng": addr.lng,
        },
        "items": flat_snap,
        "subtotal": agg_sub,
        "delivery_fee": agg_deliv,
        "tax": agg_tax,
        "total_amount": agg_total,
        "eta": max_eta,
        "requires_high_value_confirm": requires_hv,
        "high_value_threshold": settings.HIGH_VALUE_THRESHOLD_INR,
        "budget_warning": (
            f"Group total ₹{agg_total} exceeds group budget ₹{effective_limit}."
            if (effective_limit and agg_total > effective_limit)
            else None
        ),
        "confirmation_required": True,
    }


async def place_group_checkout(
    db: AsyncSession,
    invite_token: str,
    owner: User,
    confirmation_id: str,
    high_value_confirmed: bool = False,
) -> dict[str, Any]:
    if not confirmation_id or not confirmation_id.startswith("conf_"):
        raise CommerceError("CONFIRMATION_REQUIRED", "Valid confirmation_id required before placing group order.", 400)
    settings = get_settings()
    group = await _load_group_by_token(db, invite_token, lock=True)
    _ensure_group_open(group)
    if group.owner_user_id != owner.id:
        raise CommerceError("OWNER_REQUIRED", "Only the group owner can place the group order.", 403)

    c_res = await db.execute(select(OrderConfirmation).where(OrderConfirmation.id == confirmation_id.strip()).with_for_update())
    conf = c_res.scalar_one_or_none()
    if conf is None:
        raise CommerceError("CONFIRMATION_NOT_FOUND", "Invalid or unknown confirmation_id.", 404)
    if conf.user_id != owner.id or conf.group_id != group.id:
        raise CommerceError("CONFIRMATION_FORBIDDEN", "This confirmation_id does not belong to this group checkout.", 403)
    if conf.consumed_at is not None:
        raise CommerceError("CONFIRMATION_ALREADY_USED", f"Confirmation already consumed (checkout {conf.checkout_id}).", 409)
    now = _utcnow()
    if conf.expires_at <= now:
        raise CommerceError("CONFIRMATION_EXPIRED", "Confirmation expired. Please generate a new group preview.", 410)
    if conf.requires_high_value_confirm and not high_value_confirmed:
        raise CommerceError(
            "HIGH_VALUE_CONFIRMATION_REQUIRED",
            f"Group order total ₹{conf.total_amount} exceeds ₹{settings.HIGH_VALUE_THRESHOLD_INR}. Explicit double confirmation is required.",
            400,
        )

    if not group.items:
        raise CommerceError("EMPTY_CART", "Group basket is empty.", 400)

    # Revalidate fingerprint + EVERY participant's item safety BEFORE creating ANY order row
    current_items = [
        {"restaurant_id": ci.dish.restaurant_id, "dish_id": ci.dish.id, "quantity": ci.quantity, "unit_price": ci.dish.price}
        for ci in group.items
    ]
    current_rids = {i["restaurant_id"] for i in current_items}
    single_rid = next(iter(current_rids)) if len(current_rids) == 1 else None
    cur_fp = compute_cart_fingerprint(single_rid, current_items, conf.address_id, group_id=group.id)
    if cur_fp != conf.cart_fingerprint:
        raise CommerceError("CART_MODIFIED", "Group basket changed after preview. Please preview again.", 409)

    addr = next((a for a in (owner.addresses or []) if a.id == conf.address_id), None)
    if addr is None:
        raise CommerceError("ADDRESS_NOT_FOUND", "Delivery address no longer exists.", 400)

    by_rest: dict[str, tuple[Restaurant, list[dict[str, Any]]]] = {}
    for ci in group.items:
        p, d, r = ci.participant, ci.dish, ci.dish.restaurant
        p_profile = _pseudo_profile(p.diet, p.allergens, group.budget_limit, group.city)
        try:
            validate_restaurant_open(r)
            validate_dish_for_profile(d, p_profile)
        except GuardrailViolation as gv:
            raise CommerceError(gv.code, f"Blocked for participant '{p.display_name}': {gv.message}", 400)
        if r.id not in by_rest:
            by_rest[r.id] = (r, [])
        by_rest[r.id][1].append({
            "dish_id": d.id,
            "name": d.name,
            "veg_type": d.veg_type,
            "jain_friendly": d.jain_friendly,
            "allergens": list(d.allergens or []),
            "prep_minutes": d.prep_minutes,
            "quantity": ci.quantity,
            "unit_price": d.price,
            "line_total": d.price * ci.quantity,
        })

    # Also revalidate delivery-area eligibility per restaurant BEFORE creating any row!
    for rid in sorted(by_rest.keys()):
        r, r_items = by_rest[rid]
        chk_bill = _compute_bill(r_items, r, addr)
        area_ok, area_reason = is_delivery_area_supported(r.city, addr.city, float(chk_bill["eta"]["distance_km"]))
        if not area_ok:
            raise CommerceError("OUT_OF_DELIVERY_AREA", area_reason or "Address outside delivery area.", 400)

    # Aggregate identical dishes per restaurant for clean order items
    checkout_id = generate_checkout_id()
    addr_snap = {"id": addr.id, "label": addr.label, "line1": addr.line1, "city": addr.city, "lat": addr.lat, "lng": addr.lng}
    hv_flag = bool(high_value_confirmed and conf.requires_high_value_confirm)

    checkout = Checkout(
        id=checkout_id,
        user_id=owner.id,
        address_id=addr.id,
        confirmation_id=conf.id,
        group_id=group.id,
        subtotal=conf.subtotal,
        delivery_fee=conf.delivery_fee,
        tax=conf.tax,
        total_amount=conf.total_amount,
        restaurant_count=len(by_rest),
        status="PLACED",
        delivery_address_snapshot=addr_snap,
        high_value_confirmed=hv_flag,
        created_at=now,
        updated_at=now,
    )
    db.add(checkout)
    await db.flush()

    created_orders: list[dict[str, Any]] = []
    order_objs: list[Order] = []
    child_rows: list[Any] = []
    for rid in sorted(by_rest.keys()):
        r, r_items = by_rest[rid]
        bill = _compute_bill(r_items, r, addr)
        oid = generate_order_id()
        order_objs.append(
            Order(
                id=oid,
                checkout_id=checkout_id,
                user_id=owner.id,
                restaurant_id=r.id,
                address_id=addr.id,
                confirmation_id=conf.id,
                status="PLACED",
                subtotal=int(bill["subtotal"]),
                delivery_fee=int(bill["delivery_fee"]),
                tax=int(bill["tax"]),
                total_amount=int(bill["total_amount"]),
                eta_minutes=int(bill["eta"]["eta_minutes"]),
                delivery_address_snapshot=addr_snap,
                high_value_confirmed=hv_flag,
                created_at=now,
                updated_at=now,
            )
        )
        for snap in r_items:
            child_rows.append(
                OrderItem(
                    order_id=oid,
                    dish_id=snap["dish_id"],
                    dish_name_snapshot=snap["name"],
                    veg_type_snapshot=snap["veg_type"],
                    jain_friendly_snapshot=bool(snap["jain_friendly"]),
                    allergens_snapshot=list(snap.get("allergens", [])),
                    quantity=int(snap["quantity"]),
                    unit_price=int(snap["unit_price"]),
                    line_total=int(snap["line_total"]),
                )
            )
        note = f"Group order '{group.title}' placed via checkout {checkout_id}"
        child_rows.append(OrderStatusHistory(order_id=oid, from_status=None, to_status="PLACED", note=note[:240], actor="user", created_at=now))
        created_orders.append({
            "id": oid,
            "checkout_id": checkout_id,
            "restaurant_id": r.id,
            "restaurant_name": r.name,
            "restaurant_city": r.city,
            "status": "PLACED",
            "subtotal": int(bill["subtotal"]),
            "delivery_fee": int(bill["delivery_fee"]),
            "tax": int(bill["tax"]),
            "total_amount": int(bill["total_amount"]),
            "eta_minutes": int(bill["eta"]["eta_minutes"]),
            "can_cancel": True,
            "items": r_items,
            "high_value_confirmed": hv_flag,
            "delivery_address": addr_snap,
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
            "status_history": [{"from_status": None, "to_status": "PLACED", "note": note, "actor": "user", "created_at": now.isoformat()}],
        })

    db.add_all(order_objs)
    await db.flush()
    db.add_all(child_rows)

    conf.consumed_at = now
    conf.order_id = created_orders[0]["id"]
    conf.checkout_id = checkout_id
    group.status = "CHECKED_OUT"
    group.checkout_id = checkout_id
    group.updated_at = now
    await db.commit()

    for o in created_orders:
        await order_event_hub.publish(owner.id, {"type": "order_status", "order_id": o["id"], "status": "PLACED", "order": o})
    await _publish_group_update(db, invite_token, event_type="group_checked_out")

    return {
        "checkout_id": checkout_id,
        "group_id": group.id,
        "status": "PLACED",
        "total_amount": conf.total_amount,
        "restaurant_count": len(created_orders),
        "is_multi_restaurant": len(created_orders) > 1,
        "restaurant_orders": created_orders,
    }
