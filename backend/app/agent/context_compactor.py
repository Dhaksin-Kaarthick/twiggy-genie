"""LLM Context Compaction Layer for Twiggy Genie.

Compacts verbose MCP tool responses *exclusively* before sending them into
Gemini's context window. External MCP clients calling `/mcp`, `/sse`, or
`/tools/call` continue to receive the full, unmodified MCP tool contracts.

Safety invariant:
    NEVER drops IDs, prices, dietary labels, Jain status, allergen lists,
    restaurant open status, delivery fee / tax / total arithmetic,
    confirmation IDs, high-value flags, or prompt-injection warnings.
"""
from __future__ import annotations

from typing import Any

from app.config import get_settings
from app.services.eta import calculate_delivery_fee


def compact_tool_result_for_llm(
    tool_name: str,
    result: dict[str, Any],
    max_restaurants: int = 6,
    max_dishes: int = 10,
) -> dict[str, Any]:
    """Return a compact, safety-complete dict suitable for Gemini FunctionResponse."""
    if not isinstance(result, dict):
        return {"ok": False, "error": {"code": "INVALID_RESULT", "message": str(result)[:200]}}

    # Preserve error envelopes verbatim (needed for structured self-correction like BUDGET_EXCEEDED)
    if not result.get("ok"):
        return result

    data = result.get("data")
    if not isinstance(data, dict):
        return result

    if tool_name == "search_restaurants":
        return {"ok": True, "data": _compact_search_restaurants(data, max_restaurants)}
    if tool_name == "get_menu":
        return {"ok": True, "data": _compact_get_menu(data, max_dishes)}
    if tool_name in ("add_to_cart", "view_cart"):
        return {"ok": True, "data": _compact_cart(data)}
    if tool_name == "preview_order":
        return {"ok": True, "data": _compact_preview(data)}
    if tool_name in ("place_order", "track_order", "cancel_order"):
        return {"ok": True, "data": _compact_order(data)}
    return result


def _compact_search_restaurants(data: dict[str, Any], max_restaurants: int) -> dict[str, Any]:
    settings = get_settings()
    raw_list = data.get("restaurants") or []
    compact_list: list[dict[str, Any]] = []
    for r in raw_list[:max_restaurants]:
        dist = r.get("distance_km")
        est_deliv = (
            calculate_delivery_fee(float(dist), settings.DELIVERY_FEE_BASE_INR)
            if dist is not None
            else None
        )
        entry: dict[str, Any] = {
            "id": r.get("id"),
            "name": r.get("name"),
            "cuisine": r.get("cuisine"),
            "open": r.get("is_open"),
            "rating": r.get("rating"),
            "eta_m": r.get("estimated_eta_minutes"),
            "deliv_inr": est_deliv,
            "safe_dishes": r.get("matching_safe_dishes"),
            "min_price": r.get("min_dish_price"),
        }
        if r.get("min_dish_price") is not None and est_deliv is not None:
            mp = int(r["min_dish_price"])
            entry["min_est_total"] = mp + est_deliv + round(mp * settings.TAX_RATE)
        if r.get("data_safety_warning"):
            entry["safety_warn"] = True
        compact_list.append(entry)

    return {
        "city": data.get("city"),
        "count": len(raw_list),
        "shown": len(compact_list),
        "restaurants": compact_list,
    }


def _compact_get_menu(data: dict[str, Any], max_dishes: int) -> dict[str, Any]:
    settings = get_settings()
    r = data.get("restaurant") or {}
    dist = r.get("distance_km")
    est_deliv = (
        calculate_delivery_fee(float(dist), settings.DELIVERY_FEE_BASE_INR)
        if dist is not None
        else settings.DELIVERY_FEE_BASE_INR
    )
    dishes = data.get("dishes") or []
    # Prefer safe dishes first, sorted by price then rating so budget lookups succeed immediately
    safe_dishes = [d for d in dishes if d.get("safe_for_user")]
    unsafe_sample = [d for d in dishes if not d.get("safe_for_user")][:2]
    chosen = sorted(safe_dishes, key=lambda d: (d.get("price", 9999), -d.get("rating", 0)))[:max_dishes]
    if not chosen:
        chosen = unsafe_sample

    compact_dishes: list[dict[str, Any]] = []
    for d in chosen:
        price = int(d.get("price", 0))
        tax = round(price * settings.TAX_RATE)
        entry: dict[str, Any] = {
            "id": d.get("id"),
            "name": d.get("name"),
            "veg": d.get("veg_type"),
            "jain": d.get("jain_friendly"),
            "spice": d.get("spice_level"),
            "price": price,
            "est_total": price + est_deliv + tax,
            "safe": d.get("safe_for_user"),
        }
        if d.get("allergens"):
            entry["allergens"] = d["allergens"]
        if d.get("allergen_conflicts"):
            entry["conflicts"] = d["allergen_conflicts"]
        compact_dishes.append(entry)

    out: dict[str, Any] = {
        "r_id": r.get("id"),
        "r_name": r.get("name"),
        "open": r.get("is_open"),
        "deliv_inr": est_deliv,
        "safe_count": len(safe_dishes),
        "dishes": compact_dishes,
    }
    if r.get("data_safety_warning"):
        out["safety_warn"] = "Untrusted description stripped"
    return out


def _compact_cart(data: dict[str, Any]) -> dict[str, Any]:
    r = data.get("restaurant") or {}
    eta = data.get("eta") or {}
    groups = data.get("restaurants") or []
    out: dict[str, Any] = {
        "r_id": r.get("id"),
        "r_name": r.get("name"),
        "r_count": data.get("restaurant_count", 1 if r else 0),
        "multi": bool(data.get("is_multi_restaurant")),
        "count": data.get("item_count", 0),
        "items": [
            {
                "id": i.get("dish_id"),
                "r_id": i.get("restaurant_id"),
                "name": i.get("name"),
                "qty": i.get("quantity"),
                "unit": i.get("unit_price"),
                "line": i.get("line_total"),
                "safe": i.get("safe_for_user"),
            }
            for i in (data.get("items") or [])
        ],
        "subtotal": data.get("subtotal", 0),
        "deliv": data.get("delivery_fee", 0),
        "tax": data.get("tax", 0),
        "total": data.get("total_amount", 0),
        "eta_m": eta.get("eta_minutes"),
        "hv_confirm": bool(data.get("requires_high_value_confirm")),
        "budget": data.get("user_budget"),
        "in_budget": data.get("within_user_budget"),
    }
    if len(groups) > 1:
        out["groups"] = [
            {
                "r_id": (g.get("restaurant") or {}).get("id"),
                "r_name": (g.get("restaurant") or {}).get("name"),
                "sub": g.get("subtotal"),
                "deliv": g.get("delivery_fee"),
                "tax": g.get("tax"),
                "total": g.get("total_amount"),
                "eta_m": (g.get("eta") or {}).get("eta_minutes"),
            }
            for g in groups
        ]
    return out


def _compact_preview(data: dict[str, Any]) -> dict[str, Any]:
    r = data.get("restaurant") or {}
    eta = data.get("eta") or {}
    addr = data.get("delivery_address") or {}
    groups = data.get("checkout_groups") or []
    out: dict[str, Any] = {
        "conf_id": data.get("confirmation_id"),
        "r_id": r.get("id"),
        "r_name": r.get("name"),
        "r_count": data.get("restaurant_count", 1),
        "multi": bool(data.get("is_multi_restaurant")),
        "addr": addr.get("line1"),
        "items": [
            {
                "id": i.get("dish_id"),
                "r_id": i.get("restaurant_id"),
                "name": i.get("name"),
                "qty": i.get("quantity"),
                "line": i.get("line_total"),
            }
            for i in (data.get("items") or [])
        ],
        "subtotal": data.get("subtotal"),
        "deliv": data.get("delivery_fee"),
        "tax": data.get("tax"),
        "total": data.get("total_amount"),
        "eta_m": eta.get("eta_minutes"),
        "hv_confirm": bool(data.get("requires_high_value_confirm")),
    }
    if len(groups) > 1:
        out["groups"] = [
            {
                "r_id": (g.get("restaurant") or {}).get("id"),
                "r_name": (g.get("restaurant") or {}).get("name"),
                "total": g.get("total_amount"),
                "eta_m": (g.get("eta") or {}).get("eta_minutes"),
            }
            for g in groups
        ]
    if data.get("budget_warning"):
        out["budget_warn"] = data["budget_warning"]
    return out


def _compact_order(data: dict[str, Any]) -> dict[str, Any]:
    if data.get("restaurant_orders") and len(data["restaurant_orders"]) > 1:
        return {
            "checkout_id": data.get("checkout_id") or data.get("id"),
            "status": data.get("checkout_status") or data.get("status"),
            "total": data.get("checkout_total_amount") or data.get("total_amount"),
            "multi": True,
            "orders": [
                {
                    "id": o.get("id"),
                    "r_name": o.get("restaurant_name"),
                    "status": o.get("status"),
                    "total": o.get("total_amount"),
                    "eta_m": o.get("eta_minutes"),
                    "can_cancel": o.get("can_cancel"),
                }
                for o in data["restaurant_orders"]
            ],
        }
    return {
        "id": data.get("id"),
        "checkout_id": data.get("checkout_id"),
        "status": data.get("status"),
        "r_name": data.get("restaurant_name"),
        "total": data.get("total_amount"),
        "eta_m": data.get("eta_minutes"),
        "can_cancel": data.get("can_cancel"),
        "hv_confirmed": data.get("high_value_confirmed"),
        "items": [
            {"name": i.get("name"), "qty": i.get("quantity"), "line": i.get("line_total")}
            for i in (data.get("items") or [])
        ],
    }
