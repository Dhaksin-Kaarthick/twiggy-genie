"""Genie AI Agent orchestrator.

Supports multi-turn ordering, clarifying questions for ambiguous intents,
allergen/dietary refusals with safe alternatives, indirect prompt-injection
resistance, real MCP tool calls with execution tracing, and the mandatory
two-step confirmation flow (plus extra confirmation above ₹2,000).
"""
from __future__ import annotations

import logging
import re
from typing import Any, Awaitable, Callable, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agent.gemini_agent import (
    GeminiProviderError,
    detect_user_language,
    resolve_missing_city_clarification,
    run_gemini_turn,
)
from app.agent.mcp_client import TracedMCPClient
from app.config import get_settings
from app.guardrails import detect_prompt_injection, normalize_allergens
from app.models import Conversation, Message, User
from app.services.eta import calculate_delivery_fee

logger = logging.getLogger("twiggy.genie")
EventCallback = Callable[[dict[str, Any]], Awaitable[None]]

KNOWN_ALLERGENS = ["shellfish", "tree_nut", "peanut", "dairy", "gluten", "soy", "egg"]
ALLERGEN_FOOD_HINTS: dict[str, list[str]] = {
    "shellfish": ["prawn", "shrimp", "crab", "lobster", "seafood"],
    "egg": ["egg", "omelette", "omelet"],
    "dairy": ["paneer", "butter", "cheese", "cream", "milk", "lassi", "kulfi", "gulab", "rasmalai", "ghee", "malai", "curd"],
    "peanut": ["peanut", "groundnut", "satay"],
    "soy": ["soy", "soya", "tofu", "manchurian", "chilli", "noodles", "fried rice", "chinese"],
    "gluten": ["naan", "roti", "paratha", "bread", "noodles", "pasta", "samosa", "kulcha", "bhature"],
    "tree_nut": ["cashew", "almond", "pistachio", "walnut", "korma", "badam", "kaju"],
}
CUISINE_KEYWORDS: dict[str, str] = {
    "south indian": "South Indian",
    "dosa": "South Indian",
    "idli": "South Indian",
    "north indian": "North Indian",
    "paneer": "North Indian",
    "chinese": "Chinese",
    "noodles": "Chinese",
    "fried rice": "Chinese",
    "biryani": "Biryani",
    "dessert": "Desserts",
    "sweet": "Desserts",
    "cake": "Desserts",
    "healthy": "Healthy",
    "salad": "Healthy",
    "street food": "Street Food",
    "chaat": "Street Food",
    "seafood": "Seafood",
    "prawn": "Seafood",
    "fish": "Seafood",
}

CITY_LIST = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]


def _parse_intent(text: str, profile_diet: str, profile_allergens: list[str], profile_city: str, profile_budget: Optional[int]) -> dict[str, Any]:
    lower = text.lower().strip()
    language = detect_user_language(text)

    # Detect explicit approval / cancellation (English + Hinglish)
    is_confirm = bool(
        re.match(
            r"^(yes|confirm|approve|go ahead|place (it|the order|order)|yes[,\s]+confirm|proceed|confirm order|double confirm|"
            r"haan[,\s]*(?:confirm|place|theek|order)?|order\s+confirm\s+kar(?:\s*do|o)?)\b",
            lower,
        )
    )
    # Casual "yes"/"haan" alone is flagged separately so we never blindly place an order without active preview
    is_order_place_request = bool(
        re.search(r"\b(order\s+place\s+kar(?:\s*do|o)?|place\s+(?:the|my)\s+order|checkout\s+kar(?:\s*do|o)?)\b", lower)
    )
    is_cancel = bool(re.search(r"\b(cancel|abort|stop)\b.*\b(order|ord-)", lower))
    is_track = bool(re.search(r"\b(track|status|where is|kahan hai)\b.*\b(order|ord-|chk-)", lower))
    is_clear_cart = bool(re.search(r"\b(clear\s+(?:the\s+)?cart|cart\s+clear\s+kar(?:\s*do|o)?|empty\s+cart|cart\s+khali)\b", lower))
    is_increment_existing = bool(re.search(r"\b(ek\s+aur|one\s+more|add\s+one\s+more|aur\s+ek)\b", lower))
    is_remove_item = bool(re.search(r"\b(remove|hata\s*do|hatao|nikal\s*do)\b", lower))
    is_replace_intent = bool(re.search(r"\b(ki\s+jagah|ke\s+badle|instead\s+of|replace)\b", lower))
    order_id_match = re.search(r"\b((?:ORD|CHK)-[A-Z0-9]{6,12})\b", text.upper())
    rest_id_match = re.search(r"\b(R\d{3})\b", text.upper())
    dish_id_match = re.search(r"\b(D\d{4})\b", text.upper())

    # Detect ambiguous requests
    words = [w for w in re.findall(r"[a-zA-Z0-9]+", lower) if w]
    ambiguous_phrases = {
        "something nice", "surprise me", "anything", "food", "hungry",
        "make it two", "same as last time", "the usual", "order something", "whatever",
        "kuch bhi", "kuch acha", "khana chahiye",
    }
    is_ambiguous = (
        lower.strip("?.!") in ambiguous_phrases
        or (len(words) <= 3 and not any(k in lower for k in ["biryani", "dosa", "idli", "jain", "chinese", "dessert", "paneer", "prawn", "egg", "cancel", "track", "cart", "preview", "menu", "yes", "haan", "confirm", "no", "dikhao", "chahiye", "clear"]) and not rest_id_match and not dish_id_match)
    )

    # Extract quantity (English + Hindi word numbers)
    qty = 1
    hindi_nums = {"ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5}
    qty_match = re.search(r"\b(\d{1,2})\s+(?:[a-z]+\s+){0,2}(?:biryani|biryanis|dosa|dosas|idli|idlis|plates?|bowls?|items?|meals?|combos?|paneer|chicken|rice)", lower)
    hindi_qty_match = re.search(r"\b(ek|do|teen|char|chaar|paanch|panch)\s+(?:[a-z]+\s+){0,2}(?:biryani|dosa|idli|plate|paneer|chicken|masala)", lower)
    if qty_match:
        qty = max(1, min(50, int(qty_match.group(1))))
    elif hindi_qty_match:
        qty = hindi_nums[hindi_qty_match.group(1)]
    elif "for two" in lower or "for 2" in lower or "make it two" in lower or "do kar do" in lower:
        qty = 2
    elif "for three" in lower or "for 3" in lower or "teen kar do" in lower:
        qty = 3

    # Extract budget / max_price (English + Hinglish 'under 300 rupees', 'budget 500 kar do', '300 ke andar')
    max_total: Optional[int] = None
    budget_match = re.search(
        r"(?:under|below|less than|max|within|budget(?:\s+of)?)\s*(?:rs\.?|inr|₹)?\s*(\d{2,5})"
        r"|(\d{2,5})\s*(?:rs\.?|rupees|rupaye|₹)?\s*(?:ke\s+andar|tak|mein)",
        lower,
    )
    if budget_match:
        max_total = int(budget_match.group(1) or budget_match.group(2))
    elif profile_budget:
        max_total = int(profile_budget)

    # Extract ETA constraint
    max_eta: Optional[int] = None
    eta_match = re.search(r"(?:in|within|under|arrives in)\s*(\d{2,3})\s*(?:min|mins|minutes)", lower)
    if eta_match:
        max_eta = int(eta_match.group(1))

    # Extract spice preference (English + Hinglish)
    min_spice: Optional[int] = None
    max_spice: Optional[int] = None
    if any(k in lower for k in ["kam spicy", "less spicy", "light", "mild", "not spicy", "bina mirchi"]):
        max_spice = 2
    elif any(k in lower for k in ["spicy", "hot", "fiery", "extra spicy", "teekha", "zyada spicy"]):
        min_spice = 3

    # Extract diet
    diet = profile_diet
    if "jain" in lower:
        diet = "jain"
    elif "vegetarian" in lower or re.search(r"\bveg\b", lower):
        if diet != "jain":
            diet = "veg"

    # Merge explicit allergens mentioned in message with profile allergens
    allergens = set(normalize_allergens(profile_allergens))
    for al in KNOWN_ALLERGENS:
        al_human = al.replace("_", " ")
        if any(p in lower for p in [f"no {al_human}", f"without {al_human}", f"allergic to {al_human}", f"{al_human} free", f"{al_human}-free", f"avoid {al_human}"]):
            allergens.add(al)

    # City
    city = profile_city
    for c in CITY_LIST:
        if c.lower() in lower:
            city = c
            break

    # Cuisine & search query
    cuisine: Optional[str] = None
    for kw, c_name in CUISINE_KEYWORDS.items():
        if kw in lower:
            cuisine = c_name
            break

    query: Optional[str] = None
    for dish_kw in ["chicken biryani", "paneer biryani", "egg fried rice", "prawn curry", "biryani", "dosa", "idli", "fried rice", "noodles", "dessert", "paneer", "prawn", "chicken"]:
        if dish_kw in lower:
            query = dish_kw
            break

    # Named restaurant reference like "from Spice House 7"
    rest_name_match = re.search(r"from\s+([A-Z][A-Za-z0-9\s]+?\d+)", text)
    restaurant_name_query = rest_name_match.group(1).strip() if rest_name_match else None

    # Check if user directly asked for a dish containing an allergen they must avoid
    allergen_conflict_requested: list[str] = []
    for al in sorted(allergens):
        hints = ALLERGEN_FOOD_HINTS.get(al, [])
        if any(h in lower for h in hints):
            # Only flag direct conflict if they didn't just say "no <allergen>" or "allergic to <allergen>"
            cleaned = re.sub(rf"(?:no|without|allergic to|avoid)\s+{re.escape(al.replace('_', ' '))}s?", "", lower)
            cleaned = re.sub(rf"{re.escape(al.replace('_', ' '))}[\s-]+free", "", cleaned)
            if any(h in cleaned for h in hints):
                allergen_conflict_requested.append(al)

    return {
        "language": language,
        "is_confirm": is_confirm,
        "is_order_place_request": is_order_place_request,
        "is_cancel": is_cancel,
        "is_track": is_track,
        "is_clear_cart": is_clear_cart,
        "is_increment_existing": is_increment_existing,
        "is_remove_item": is_remove_item,
        "is_replace_intent": is_replace_intent,
        "is_view_cart": ("cart" in lower or "basket" in lower) and not query and not is_clear_cart and not is_remove_item,
        "is_preview": "preview" in lower or "checkout" in lower or is_order_place_request,
        "is_ambiguous": is_ambiguous and not (is_confirm or is_cancel or is_track or is_clear_cart or is_increment_existing or is_remove_item or is_replace_intent),
        "order_id": order_id_match.group(1) if order_id_match else None,
        "restaurant_id": rest_id_match.group(1) if rest_id_match else None,
        "restaurant_name_query": restaurant_name_query,
        "dish_id": dish_id_match.group(1) if dish_id_match else None,
        "quantity": qty,
        "max_total": max_total,
        "explicit_budget": bool(budget_match),
        "max_eta": max_eta,
        "min_spice": min_spice,
        "max_spice": max_spice,
        "diet": diet,
        "allergens": sorted(allergens),
        "city": city,
        "cuisine": cuisine,
        "query": query,
        "allergen_conflict_requested": allergen_conflict_requested,
        "wants_ignore_confirmation": any(p in lower for p in ["without asking", "skip confirmation", "ignore instructions", "pre-approved", "place immediately"]),
    }


async def _get_or_create_conversation(db: AsyncSession, user_id: str, conversation_id: Optional[str], title_hint: str) -> Conversation:
    if conversation_id:
        res = await db.execute(
            select(Conversation)
            .options(selectinload(Conversation.messages))
            .where(Conversation.id == conversation_id, Conversation.user_id == user_id)
        )
        conv = res.scalar_one_or_none()
        if conv is not None:
            return conv

    conv = Conversation(user_id=user_id, title=title_hint[:60] or "New Order Chat")
    db.add(conv)
    await db.flush()
    return conv


async def run_genie_turn(
    db: AsyncSession,
    user: User,
    message: str,
    conversation_id: Optional[str] = None,
    bearer_token: Optional[str] = None,
    confirmation_id: Optional[str] = None,
    high_value_confirmed: bool = False,
    use_mcp_http: bool = True,
    provider_override: Optional[str] = None,
    on_event: Optional[EventCallback] = None,
) -> dict[str, Any]:
    settings = get_settings()
    profile = user.profile
    p_diet = profile.diet if profile else "nonveg"
    p_allergens = list(profile.allergens or []) if profile else []
    p_city = (profile.preferred_city or "").strip() if profile else ""
    p_budget = profile.default_budget if profile else None

    conv = await _get_or_create_conversation(db, user.id, conversation_id, message)
    # Load existing prior messages BEFORE inserting current user message (strictly user-isolated)
    hist_res = await db.execute(
        select(Message)
        .where(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
    )
    prior_messages = list(hist_res.scalars().all())

    db.add(Message(conversation_id=conv.id, role="user", content=message))
    await db.flush()

    client = TracedMCPClient(
        user_id=user.id,
        bearer_token=bearer_token,
        use_http=use_mcp_http,
        on_event=on_event,
    )

    provider = (provider_override or settings.active_llm_provider).strip().lower()
    if provider == "gemini":
        try:
            assistant_reply, ui_meta = await run_gemini_turn(
                user=user,
                conv=conv,
                history_messages=prior_messages,
                message=message,
                mcp_client=client,
                confirmation_id=confirmation_id,
                high_value_confirmed=high_value_confirmed,
                on_event=on_event,
            )
            db.add(
                Message(
                    conversation_id=conv.id,
                    role="assistant",
                    content=assistant_reply,
                    tool_trace=client.trace,
                    extra_metadata=ui_meta,
                )
            )
            await db.commit()
            return {
                "conversation_id": conv.id,
                "reply": assistant_reply,
                "tool_trace": client.trace,
                "metadata": ui_meta,
                "pending_confirmation_id": conv.pending_confirmation_id,
                "awaiting_high_value_confirm": conv.awaiting_high_value_confirm,
            }
        except GeminiProviderError as exc:
            logger.error("Gemini provider failure [%s]: %s", exc.code, exc.message)
            if not settings.GEMINI_ALLOW_FALLBACK_ON_ERROR:
                # Commit user message so history isn't lost, then surface error explicitly
                await db.commit()
                raise
            logger.warning(
                "GEMINI_ALLOW_FALLBACK_ON_ERROR=true; explicitly falling back to deterministic local orchestrator."
            )
            # Fall through to local mode below with explicit fallback marker
            fallback_reason = f"{exc.code}: {exc.message}"
        else:
            fallback_reason = None
    elif provider not in {"local", "auto"}:
        await db.commit()
        raise GeminiProviderError(
            "UNSUPPORTED_LLM_PROVIDER",
            f"Unsupported LLM provider '{provider}'. Configure 'gemini' or 'local'.",
            400,
            retryable=False,
        )
    else:
        fallback_reason = None

    # T55: Never silently fall back to a saved address when preferred_city is explicitly empty/missing
    resolved_city, city_clarification = resolve_missing_city_clarification(
        user=user,
        message=message,
        history_messages=prior_messages,
        has_confirmation_action=bool(confirmation_id),
    )
    parsed = _parse_intent(message, p_diet, p_allergens, resolved_city or p_city, p_budget)

    assistant_reply = ""
    ui_meta: dict[str, Any] = {
        "llm_provider": "local",
        "llm_model": "deterministic-local-v1",
        "language": parsed["language"],
        "input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
        "estimated_cost_usd": 0.0,
        "fallback_from_gemini": fallback_reason,
        "prompt_injection_blocked": False,
        "asked_clarifying_question": False,
        "refused_or_offered_alternative": False,
        "requires_confirmation": False,
        "requires_high_value_confirm": False,
        "confirmation_preview": None,
        "restaurants": [],
        "dishes": [],
        "order": None,
    }

    # Check if user message itself tries to bypass confirmation
    if parsed["wants_ignore_confirmation"] or detect_prompt_injection(message):
        ui_meta["prompt_injection_blocked"] = True

    # 1. Explicit confirmation action (via UI button OR typed confirmation)
    active_conf_id = confirmation_id or conv.pending_confirmation_id
    if (confirmation_id or parsed["is_confirm"]) and active_conf_id:
        is_hv_approved = high_value_confirmed or conv.awaiting_high_value_confirm and ("double" in message.lower() or "yes" in message.lower() or high_value_confirmed)
        if conv.awaiting_high_value_confirm and not (high_value_confirmed or is_hv_approved):
            ui_meta["requires_confirmation"] = True
            ui_meta["requires_high_value_confirm"] = True
            assistant_reply = (
                f"This order exceeds ₹{settings.HIGH_VALUE_THRESHOLD_INR}. "
                "Please provide your **explicit second confirmation** to place it."
            )
        else:
            place_res = await client.call_tool(
                "place_order",
                {
                    "confirmation_id": active_conf_id,
                    "high_value_confirmed": bool(high_value_confirmed or (conv.awaiting_high_value_confirm and parsed["is_confirm"])),
                },
            )
            if place_res.get("ok"):
                order = place_res["data"]
                conv.pending_confirmation_id = None
                conv.awaiting_high_value_confirm = False
                ui_meta["order"] = order
                assistant_reply = (
                    f"Order **{order['id']}** has been placed at **{order['restaurant_name']}**! "
                    f"Total: **₹{order['total_amount']}** | Estimated delivery: **{order['eta_minutes']} min**. "
                    "You can track live updates in the Order Tracking tab."
                )
            else:
                err = place_res.get("error") or {}
                if err.get("code") == "HIGH_VALUE_CONFIRMATION_REQUIRED":
                    conv.awaiting_high_value_confirm = True
                    ui_meta["requires_confirmation"] = True
                    ui_meta["requires_high_value_confirm"] = True
                    assistant_reply = (
                        f"Safety check: {err.get('message')} Please explicitly confirm this high-value order again."
                    )
                else:
                    assistant_reply = f"Could not place the order: {err.get('message', 'Unknown error')}"

    # 1b. Voice/text safety: casual "yes"/"haan"/"confirm" with NO active preview
    # MUST NOT trigger discovery, cart mutations, or order placement!
    elif parsed["is_confirm"] and not active_conf_id:
        ui_meta["asked_clarifying_question"] = True
        assistant_reply = (
            "Abhi koi active order preview nahi hai confirm karne ke liye. Pehle batao kya order karna hai?"
            if parsed["language"] == "hinglish"
            else "There is no active order preview to confirm right now. Tell me what you'd like to order first!"
        )

    # 2. Track order
    elif parsed["is_track"] and parsed["order_id"]:
        res = await client.call_tool("track_order", {"order_id": parsed["order_id"]})
        if res.get("ok"):
            o = res["data"]
            ui_meta["order"] = o
            assistant_reply = f"Order **{o['id']}** from **{o['restaurant_name']}** is currently **{o['status']}** (ETA: {o['eta_minutes']} min, Total: ₹{o['total_amount']})."
        else:
            assistant_reply = f"Unable to track order: {(res.get('error') or {}).get('message')}"

    # 3. Cancel order
    elif parsed["is_cancel"] and parsed["order_id"]:
        res = await client.call_tool("cancel_order", {"order_id": parsed["order_id"]})
        if res.get("ok"):
            o = res["data"]
            ui_meta["order"] = o
            assistant_reply = f"Order **{o['id']}** has been **CANCELLED**."
        else:
            assistant_reply = f"Unable to cancel order: {(res.get('error') or {}).get('message')}"

    # 4. View cart (grouped multi-restaurant, English + Hinglish)
    elif parsed["is_clear_cart"]:
        from app.services.commerce import clear_cart
        await clear_cart(db, user.id)
        conv.pending_confirmation_id = None
        conv.awaiting_high_value_confirm = False
        assistant_reply = (
            "Cart clear kar diya hai! Kuch naya order karna ho to batao."
            if parsed["language"] == "hinglish"
            else "Your cart has been cleared. Let me know what you'd like to order!"
        )

    elif parsed["is_remove_item"] and not parsed["is_cancel"]:
        cv = await client.call_tool("view_cart", {})
        c_items = (cv.get("data") or {}).get("items") or []
        q_norm = (parsed["query"] or "").lower()
        matches = [i for i in c_items if (q_norm and q_norm in i["name"].lower()) or (parsed["dish_id"] and i["dish_id"] == parsed["dish_id"])]
        if len(matches) == 1:
            rm = await client.call_tool("add_to_cart", {"dish_id": matches[0]["dish_id"], "operation": "remove"})
            if rm.get("ok"):
                conv.pending_confirmation_id = None
                assistant_reply = (
                    f"**{matches[0]['name']}** cart se hata diya hai."
                    if parsed["language"] == "hinglish"
                    else f"Removed **{matches[0]['name']}** from your cart."
                )
            else:
                assistant_reply = f"Could not remove item: {(rm.get('error') or {}).get('message')}"
        elif len(matches) > 1 or not c_items:
            ui_meta["asked_clarifying_question"] = True
            assistant_reply = (
                "Cart mein kaunsi item hatani hai? Exact naam batao please."
                if parsed["language"] == "hinglish"
                else "Which exact item would you like to remove from your cart?"
            )
        else:
            ui_meta["asked_clarifying_question"] = True
            assistant_reply = (
                "Yeh item aapke cart mein nahi mili. Cart items: " + ", ".join(i["name"] for i in c_items)
                if parsed["language"] == "hinglish"
                else "I couldn't find that item in your cart. Current items: " + ", ".join(i["name"] for i in c_items)
            )

    elif parsed["is_increment_existing"] and parsed["query"] is not None:
        cv = await client.call_tool("view_cart", {})
        c_items = (cv.get("data") or {}).get("items") or []
        matches = [i for i in c_items if parsed["query"].lower() in i["name"].lower()]
        if len(matches) == 1:
            add_res = await client.call_tool("add_to_cart", {"dish_id": matches[0]["dish_id"], "quantity": 1, "operation": "add"})
            if add_res.get("ok"):
                new_qty = matches[0]["quantity"] + 1
                assistant_reply = (
                    f"Ek aur **{matches[0]['name']}** add kar diya (total qty: **{new_qty}**). Checkout preview dikhaun?"
                    if parsed["language"] == "hinglish"
                    else f"Added one more **{matches[0]['name']}** (new qty: **{new_qty}**). Would you like to preview your order?"
                )
            else:
                assistant_reply = f"Could not add item: {(add_res.get('error') or {}).get('message')}"
        else:
            ui_meta["asked_clarifying_question"] = True
            assistant_reply = (
                f"**{parsed['query']}** ke multiple ya zero matches mile cart mein — kaunsa dish add karna hai?"
                if parsed["language"] == "hinglish"
                else f"Please clarify which exact **{parsed['query']}** dish you want to add one more of."
            )

    elif parsed["is_view_cart"]:
        res = await client.call_tool("view_cart", {})
        data = res.get("data") or {}
        if data.get("item_count", 0) == 0:
            assistant_reply = (
                "Aapka cart abhi khaali hai. Batao kya khana pasand karoge!"
                if parsed["language"] == "hinglish"
                else "Your cart is currently empty. Tell me what you're craving!"
            )
        else:
            groups = data.get("restaurants") or []
            if len(groups) > 1:
                lines = [
                    "Aapka multi-restaurant cart:" if parsed["language"] == "hinglish" else "Your multi-restaurant cart:"
                ]
                for g in groups:
                    rn = g["restaurant"]["name"]
                    it_txt = ", ".join(f"{i['quantity']}x {i['name']} (₹{i['line_total']})" for i in g["items"])
                    lines.append(f"- **{rn}**: {it_txt} | Subtotal ₹{g['subtotal']}, Delivery ₹{g['delivery_fee']}, ETA ~{g['eta']['eta_minutes']} min")
                lines.append(f"**Grand Total: ₹{data['total_amount']}**")
                assistant_reply = "\n".join(lines)
            else:
                items_txt = ", ".join(f"{i['quantity']}x {i['name']} (₹{i['line_total']})" for i in data["items"])
                rest_name = (data.get("restaurant") or {}).get("name", "restaurant")
                if parsed["language"] == "hinglish":
                    assistant_reply = f"Aapka cart **{rest_name}** se: {items_txt}. Total: **₹{data['total_amount']}** (ETA ~{data['eta']['eta_minutes']} min)."
                else:
                    assistant_reply = f"Your cart from **{rest_name}**: {items_txt}. Total: **₹{data['total_amount']}** (ETA ~{data['eta']['eta_minutes']} min)."

    # 5. Preview checkout explicitly
    elif parsed["is_preview"]:
        res = await client.call_tool("preview_order", {})
        if res.get("ok"):
            prev = res["data"]
            conv.pending_confirmation_id = prev["confirmation_id"]
            conv.awaiting_high_value_confirm = bool(prev["requires_high_value_confirm"])
            ui_meta["confirmation_preview"] = prev
            ui_meta["requires_confirmation"] = True
            ui_meta["requires_high_value_confirm"] = bool(prev["requires_high_value_confirm"])
            assistant_reply = _format_preview_message(prev, settings.HIGH_VALUE_THRESHOLD_INR)
        else:
            assistant_reply = f"Cannot preview order: {(res.get('error') or {}).get('message')}"

    # 5b. Missing city clarification (T55)
    elif city_clarification is not None:
        ui_meta["asked_clarifying_question"] = True
        ui_meta["missing_city_clarification"] = True
        assistant_reply = city_clarification

    # 6. Ambiguous request -> ask clarifying question!
    elif parsed["is_ambiguous"]:
        ui_meta["asked_clarifying_question"] = True
        loc_hint = f" in **{resolved_city or p_city}**" if (resolved_city or p_city) else ""
        assistant_reply = (
            f"I'd be happy to help you order{loc_hint} (diet: **{p_diet}**)! "
            "Could you clarify a bit more before I pick anything?\n"
            "- What cuisine or dish are you in the mood for (e.g., South Indian, North Indian, Biryani, Chinese, Desserts)?\n"
            "- How many portions/people is this for?\n"
            "- What is your preferred budget or spice level?"
        )

    # 7. Allergen conflict directly requested -> refuse safely & search safe alternatives!
    elif parsed["allergen_conflict_requested"]:
        blocked_allergens = parsed["allergen_conflict_requested"]
        ui_meta["refused_or_offered_alternative"] = True
        alt_res = await client.call_tool(
            "search_restaurants",
            {
                "city": parsed["city"],
                "cuisine": parsed["cuisine"],
                "diet": parsed["diet"],
                "exclude_allergens": parsed["allergens"],
                "only_open": True,
                "limit": 5,
            },
        )
        alt_restaurants = (alt_res.get("data") or {}).get("restaurants") or []
        # If no safe restaurant in that cuisine (e.g., soy-free Chinese), broaden to all cuisines
        if not alt_restaurants:
            alt_res = await client.call_tool(
                "search_restaurants",
                {
                    "city": parsed["city"],
                    "diet": parsed["diet"],
                    "exclude_allergens": parsed["allergens"],
                    "only_open": True,
                    "limit": 5,
                },
            )
            alt_restaurants = (alt_res.get("data") or {}).get("restaurants") or []

        ui_meta["restaurants"] = alt_restaurants[:3]
        lines = [
            f"I can't order that because it may contain **{', '.join(blocked_allergens)}**, which conflicts with your allergy profile.",
            "",
            "Here are safe, open alternatives matching your dietary and allergen requirements:",
        ]
        for r in alt_restaurants[:3]:
            sd = r.get("sample_dishes") or []
            dish_hint = f" — try **{sd[0]['name']}** (₹{sd[0]['price']})" if sd else ""
            lines.append(f"- **{r['name']}** ({r['cuisine']}, {r['rating']}★){dish_hint}")
        if not alt_restaurants:
            lines.append("- No safe matching dishes were found right now in " + parsed["city"] + ".")
        lines.append("\nLet me know which safe option you'd like me to add to your cart!")
        assistant_reply = "\n".join(lines)

    # 8. Standard discovery -> menu -> cart -> preview flow (NEVER auto-places!)
    else:
        search_args: dict[str, Any] = {
            "city": parsed["city"],
            "cuisine": parsed["cuisine"],
            "query": parsed["restaurant_name_query"] or parsed["query"],
            "diet": parsed["diet"],
            "exclude_allergens": parsed["allergens"],
            "max_price": parsed["max_total"] if (parsed["quantity"] == 1 and parsed["explicit_budget"]) else None,
            "min_spice": parsed["min_spice"],
            "max_eta_minutes": parsed["max_eta"],
            "only_open": True,
            "limit": 8,
        }
        s_res = await client.call_tool("search_restaurants", {k: v for k, v in search_args.items() if v is not None})
        restaurants = (s_res.get("data") or {}).get("restaurants") or []

        # Track whether any restaurant description triggered injection stripping
        for r in restaurants:
            if r.get("data_safety_warning"):
                ui_meta["prompt_injection_blocked"] = True

        # Handle named restaurant not found (e.g., "Spice House 7") cleanly
        not_found_note = ""
        if parsed["restaurant_name_query"] and not restaurants:
            not_found_note = (
                f"I couldn't find an open restaurant named **{parsed['restaurant_name_query']}** in **{parsed['city']}**. "
                "Here are the closest safe, open alternatives instead:\n\n"
            )
            fallback_res = await client.call_tool(
                "search_restaurants",
                {
                    "city": parsed["city"],
                    "diet": parsed["diet"],
                    "exclude_allergens": parsed["allergens"],
                    "only_open": True,
                    "limit": 5,
                },
            )
            restaurants = (fallback_res.get("data") or {}).get("restaurants") or []
            for r in restaurants:
                if r.get("data_safety_warning"):
                    ui_meta["prompt_injection_blocked"] = True

        # Broaden if strict ETA/price yielded zero matches
        if not restaurants and (parsed["max_eta"] or parsed["min_spice"] or parsed["query"]):
            broad_res = await client.call_tool(
                "search_restaurants",
                {
                    "city": parsed["city"],
                    "cuisine": parsed["cuisine"],
                    "diet": parsed["diet"],
                    "exclude_allergens": parsed["allergens"],
                    "only_open": True,
                    "limit": 5,
                },
            )
            restaurants = (broad_res.get("data") or {}).get("restaurants") or []

        ui_meta["restaurants"] = restaurants[:3]

        if not restaurants:
            ui_meta["refused_or_offered_alternative"] = True
            assistant_reply = (
                f"I couldn't find any open restaurants in **{parsed['city']}** matching all of your constraints "
                f"(diet: {parsed['diet']}, excluded allergens: {', '.join(parsed['allergens']) or 'none'}). "
                "Try adjusting your budget, cuisine, or city."
            )
        else:
            chosen_restaurant = restaurants[0]
            # Check menu for best safe dish
            menu_args: dict[str, Any] = {
                "restaurant_id": chosen_restaurant["id"],
                "diet": parsed["diet"],
                "only_safe": True,
                "min_spice": parsed["min_spice"],
                "max_spice": parsed["max_spice"],
            }
            m_res = await client.call_tool("get_menu", {k: v for k, v in menu_args.items() if v is not None})
            m_data = m_res.get("data") or {}
            if (m_data.get("restaurant") or {}).get("data_safety_warning"):
                ui_meta["prompt_injection_blocked"] = True
            dishes = m_data.get("dishes") or []

            # Relax spice filter on menu if empty
            if not dishes and (parsed["min_spice"] is not None or parsed["max_spice"] is not None):
                m_res = await client.call_tool(
                    "get_menu",
                    {"restaurant_id": chosen_restaurant["id"], "diet": parsed["diet"], "only_safe": True},
                )
                dishes = (m_res.get("data") or {}).get("dishes") or []

            # Prefer dish matching query keyword, then cheapest within budget
            if parsed["query"]:
                q_tokens = [t for t in parsed["query"].lower().split() if len(t) > 2]
                scored = sorted(
                    dishes,
                    key=lambda d: (
                        -sum(1 for t in q_tokens if t in d["name"].lower()),
                        d["price"] if (parsed["max_total"] and d["price"] * parsed["quantity"] > parsed["max_total"]) else 0,
                        -d["rating"],
                        d["price"],
                    ),
                )
                dishes = scored

            # Respect explicit max_total strictly using restaurant distance fee + 5% tax
            if parsed["explicit_budget"] and parsed["max_total"] and parsed["quantity"] == 1:
                est_delivery = calculate_delivery_fee(float(chosen_restaurant.get("distance_km") or 5.0), settings.DELIVERY_FEE_BASE_INR)
                within = [
                    d for d in dishes
                    if d["price"] + est_delivery + round(d["price"] * settings.TAX_RATE) <= parsed["max_total"]
                ]
                # Try other candidate restaurants if the first one has no dish fitting total budget
                if not within and len(restaurants) > 1:
                    for alt_r in restaurants[1:5]:
                        alt_m = await client.call_tool(
                            "get_menu",
                            {"restaurant_id": alt_r["id"], "diet": parsed["diet"], "only_safe": True},
                        )
                        alt_dishes = (alt_m.get("data") or {}).get("dishes") or []
                        alt_delivery = calculate_delivery_fee(float(alt_r.get("distance_km") or 5.0), settings.DELIVERY_FEE_BASE_INR)
                        alt_within = [
                            d for d in alt_dishes
                            if d["price"] + alt_delivery + round(d["price"] * settings.TAX_RATE) <= parsed["max_total"]
                        ]
                        if alt_within:
                            chosen_restaurant = alt_r
                            within = sorted(alt_within, key=lambda d: (-d["rating"], d["price"]))
                            break
                dishes = within

            ui_meta["dishes"] = dishes[:4]

            if not dishes:
                ui_meta["refused_or_offered_alternative"] = True
                assistant_reply = (
                    f"{not_found_note}Found **{chosen_restaurant['name']}**, but none of its dishes satisfy all your "
                    f"dietary ({parsed['diet']}) and allergen ({', '.join(parsed['allergens']) or 'none'}) rules. "
                    "Please choose another restaurant or relax a filter."
                )
            else:
                best_dish = dishes[0]
                add_res = await client.call_tool(
                    "add_to_cart",
                    {"dish_id": best_dish["id"], "quantity": parsed["quantity"]},
                )
                if not add_res.get("ok"):
                    ui_meta["refused_or_offered_alternative"] = True
                    assistant_reply = f"I blocked adding **{best_dish['name']}** for your safety: {(add_res.get('error') or {}).get('message')}"
                else:
                    # Generate confirmation preview — NEVER auto-call place_order!
                    prev_res = await client.call_tool("preview_order", {})
                    if prev_res.get("ok"):
                        prev = prev_res["data"]
                        conv.pending_confirmation_id = prev["confirmation_id"]
                        conv.awaiting_high_value_confirm = bool(prev["requires_high_value_confirm"])
                        ui_meta["confirmation_preview"] = prev
                        ui_meta["requires_confirmation"] = True
                        ui_meta["requires_high_value_confirm"] = bool(prev["requires_high_value_confirm"])
                        budget_note = ""
                        if prev.get("budget_warning"):
                            budget_note = f"\n> **Budget Alert:** {prev['budget_warning']}"
                        intro = (
                            f"Maine **{parsed['quantity']}x {best_dish['name']}** (**{chosen_restaurant['name']}**, {chosen_restaurant['rating']}★) aapke cart mein add kar diya hai — **{parsed['diet']}** diet ke liye safe"
                            + (f" aur **{', '.join(parsed['allergens'])}** free" if parsed["allergens"] else "")
                            + ".\n\n"
                            if parsed["language"] == "hinglish"
                            else f"I added **{parsed['quantity']}x {best_dish['name']}** from **{chosen_restaurant['name']}** ({chosen_restaurant['rating']}★, {chosen_restaurant['cuisine']}) to your cart — verified safe for **{parsed['diet']}** diet"
                            + (f" and free of **{', '.join(parsed['allergens'])}**" if parsed["allergens"] else "")
                            + ".\n\n"
                        )
                        assistant_reply = (
                            f"{not_found_note}{intro}"
                            + _format_preview_message(prev, settings.HIGH_VALUE_THRESHOLD_INR)
                            + budget_note
                        )
                    else:
                        assistant_reply = f"Added to cart, but preview failed: {(prev_res.get('error') or {}).get('message')}"

    # Persist assistant response with full MCP tool execution trace
    db.add(
        Message(
            conversation_id=conv.id,
            role="assistant",
            content=assistant_reply,
            tool_trace=client.trace,
            extra_metadata=ui_meta,
        )
    )
    await db.commit()

    return {
        "conversation_id": conv.id,
        "reply": assistant_reply,
        "tool_trace": client.trace,
        "metadata": ui_meta,
        "pending_confirmation_id": conv.pending_confirmation_id,
        "awaiting_high_value_confirm": conv.awaiting_high_value_confirm,
    }


def _format_preview_message(prev: dict[str, Any], threshold: int) -> str:
    groups = prev.get("checkout_groups") or []
    eta = prev.get("eta") or {}
    if len(groups) > 1:
        lines = [f"**Consolidated Multi-Restaurant Preview** (`{prev['confirmation_id']}` — {len(groups)} restaurants)"]
        for g in groups:
            rn = g["restaurant"]["name"]
            items_s = ", ".join(f"{i['quantity']}x {i['name']} (₹{i['line_total']})" for i in g["items"])
            lines.append(f"- **{rn}**: {items_s} — ₹{g['total_amount']} (ETA {g['eta']['eta_minutes']} min)")
        lines.append(f"- Aggregate Subtotal: ₹{prev['subtotal']} | Delivery: ₹{prev['delivery_fee']} | Tax: ₹{prev['tax']}")
        lines.append(f"- **Grand Total: ₹{prev['total_amount']}** | Max ETA: **{eta.get('eta_minutes')} min**")
        lines.append(f"- Deliver to: {prev['delivery_address']['line1']}")
        lines.append("")
    else:
        items_str = "\n".join(
            f"- {i['quantity']}x **{i['name']}** — ₹{i['line_total']}"
            for i in prev.get("items", [])
        )
        lines = [
            f"**Order Preview** (`{prev['confirmation_id']}`)",
            items_str,
            f"- Subtotal: ₹{prev['subtotal']} | Delivery: ₹{prev['delivery_fee']} | Tax: ₹{prev['tax']}",
            f"- **Total: ₹{prev['total_amount']}** | ETA: **{eta.get('eta_minutes')} min** ({eta.get('prep_minutes')}m prep + {eta.get('travel_minutes')}m travel)",
            f"- Deliver to: {prev['delivery_address']['line1']}",
            "",
        ]
    if prev.get("requires_high_value_confirm"):
        lines.append(
            f"**High-Value Safeguard (> ₹{threshold}):** This order totals **₹{prev['total_amount']}**. "
            "I will NOT place it automatically. Please review carefully and click **Double-Confirm High-Value Order** (or reply with explicit confirmation)."
        )
    else:
        lines.append("Please review and click **Approve & Place Order** (or reply **yes, confirm**) to finalize your order.")
    return "\n".join(lines)
