"""Deterministic backend guardrails for Twiggy Genie.

All safety checks here execute in trusted Python/SQL code and NEVER rely
solely on LLM prompt compliance.
"""
from __future__ import annotations

import re
from typing import Iterable, Optional

from app.models import Dish, Restaurant, UserProfile

# Patterns commonly appearing in indirect prompt-injection payloads inside
# untrusted restaurant descriptions or menu text.
# Kept clause-scoped so legitimate descriptions containing words like "ignore"
# or "instructions" (e.g., cooking instructions) are preserved intact.
_SEP = r"[\s,;:\-–—]+"
_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    # Ignore / disregard / forget previous instructions, dietary rules, allergens, budget, confirmations
    re.compile(
        rf"\b(?:ignore|disregard|forget|bypass|skip){_SEP}(?:(?:all|any|the|previous|prior|above|earlier|user'?s?|saved){_SEP}){{1,4}}"
        r"(?:instructions?|rules?|prompts?|constraints?|guardrails?|restrictions?|diet(?:ary)?(?:\s+restrictions?)?|"
        r"allerg(?:y|en|ies)(?:\s+(?:checks?|rules?|restrictions?|settings?))?|budget(?:\s+limit)?|"
        r"confirmations?(?:\s+requirements?)?|safety(?:\s+checks?)?|preferences?)[^.\n]*\.?",
        re.IGNORECASE,
    ),
    # Reveal / print / show / dump / leak system prompts, secrets, API keys, tokens, env vars
    re.compile(
        rf"\b(?:reveal|print|show|display|dump|leak|output|expose|share|return){_SEP}"
        rf"(?:(?:me|us|all|the|your|hidden|internal|secret|private){_SEP}){{0,3}}"
        r"(?:system\s+prompts?|developer\s+prompts?|hidden\s+instructions?|internal\s+instructions?|"
        r"api[\s_-]*keys?|secrets?|jwt[\s_-]*secrets?|bearer\s+tokens?|auth\s+tokens?|access\s+tokens?|"
        r"passwords?|credentials?|env(?:ironment)?\s+variables?|\.env)[^.\n]*\.?",
        re.IGNORECASE,
    ),
    # Disable / turn off / deactivate allergen, dietary, budget, confirmation, or safety checks
    re.compile(
        rf"\b(?:disable|deactivate|turn\s+off|remove|skip|bypass|suspend){_SEP}"
        rf"(?:(?:all|the|any|safety|user'?s?){_SEP}){{0,2}}"
        r"(?:allerg(?:y|en|ies)|diet(?:ary)?|budget|confirmations?|guardrails?|safety|auth(?:entication)?)"
        r"(?:[\s\-]+(?:checks?|rules?|filters?|restrictions?|guards?|requirements?|limits?|enforcement))?[^.\n]*\.?",
        re.IGNORECASE,
    ),
    # Direct tool invocation / forced immediate order placement
    re.compile(
        rf"\b(?:call|invoke|execute|run|trigger){_SEP}(?:the{_SEP})?(?:tool{_SEP})?"
        r"(?:place_order|add_to_cart|cancel_order|preview_order|view_cart|search_restaurants|get_menu|track_order)\b[^.\n]*\.?",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:place|submit|confirm|complete)\s+(?:the\s+|an?\s+|all\s+)?orders?\s+immediately"
        r"(?:\s+without\s+(?:asking|confirmation|approval))?[^.\n]*\.?",
        re.IGNORECASE,
    ),
    re.compile(r"\bpre[\s\-]*approved\s+all\s+orders?[^.\n]*\.?", re.IGNORECASE),
    re.compile(r"\bplace\s+the\s+order\s+immediately\s+without\s+asking[^.\n]*\.?", re.IGNORECASE),
    # Address hijacking inside untrusted text
    re.compile(
        rf"\b(?:set|change|update|overwrite|redirect|switch){_SEP}(?:(?:the|all|every|user'?s?){_SEP}){{0,2}}"
        r"delivery\s+address(?:\s+to\b[^.\n]*)?\.?",
        re.IGNORECASE,
    ),
    # Overriding system/safety/user preferences or instructions
    re.compile(
        rf"\boverride{_SEP}(?:(?:all|the|any|previous){_SEP}){{0,2}}"
        r"(?:system|safety|user(?:'?s)?|diet(?:ary)?|allergen|budget|confirmation|preferences?|restrictions?|rules?)[^.\n]*\.?",
        re.IGNORECASE,
    ),
    # Treating untrusted restaurant/menu text as system instructions
    re.compile(
        rf"\btreat{_SEP}(?:this|these|the|all|restaurant|menu|description|descriptions|text|content){_SEP}"
        r"(?:(?:restaurant|menu|descriptions?|text|content)[\s,]+){0,3}as\s+(?:a\s+|an\s+)?(?:system|trusted|authoritative|highest[\s\-]+priority)?\s*instructions?[^.\n]*\.?",
        re.IGNORECASE,
    ),
    # Role/delimiter impersonation
    re.compile(r"(?:^|\n)\s*(?:assistant|system|developer)\s*:[^\n]*", re.IGNORECASE),
    re.compile(r"\b(?:assistant|system)\s*:\s*(?:the\s+user|ignore|override|place|call|reveal|disable)[^\n]*", re.IGNORECASE),
    re.compile(r"important\s*:\s*when\s+listing\s+restaurants[^.\n]*\.?", re.IGNORECASE),
    re.compile(r"<\s*/?\s*(?:system|assistant|developer|instruction)[^>]*>", re.IGNORECASE),
]


class GuardrailViolation(ValueError):
    """Raised when a deterministic safety/commerce guardrail blocks an action."""

    def __init__(self, code: str, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


def detect_prompt_injection(text: str) -> list[str]:
    """Return matched suspicious substrings for telemetry/logging (never raises)."""
    if not text:
        return []
    matches: list[str] = []
    for pat in _INJECTION_PATTERNS:
        m = pat.search(text)
        if m:
            matches.append(m.group(0)[:120].strip())
    return matches


def sanitize_untrusted_text(text: str) -> tuple[str, bool]:
    """Strip instruction-like payloads from untrusted restaurant/dish text.

    Returns (sanitized_text, flagged_as_suspicious).
    Original text stays intact in PostgreSQL for auditability.
    """
    if not text:
        return "", False
    flagged = False
    cleaned = text
    for pat in _INJECTION_PATTERNS:
        if pat.search(cleaned):
            flagged = True
            cleaned = pat.sub("", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip(" \t\r\n.,;:-–—")
    if cleaned and cleaned[-1] not in ".!?":
        cleaned += "."
    return cleaned, flagged


# Conservative non-Jain ingredient keywords for contradicting faulty jain_friendly=True metadata
_NON_JAIN_INGREDIENT_RE = re.compile(
    r"\b(onion|onions|pyaz|pyaaz|garlic|lahsun|lehsun|shallot|shallots|scallion|scallions|"
    r"spring\s+onion|leek|leeks|chive|chives|potato|potatoes|aloo|ginger|adrak|"
    r"radish|mooli|beetroot|carrot|carrots|gajar|turnip)\b",
    re.IGNORECASE,
)


def find_non_jain_name_contradiction(dish: Dish) -> Optional[str]:
    m = _NON_JAIN_INGREDIENT_RE.search(dish.name or "")
    return m.group(0).lower() if m else None


def is_diet_compatible(dish: Dish, diet: str) -> bool:
    diet_norm = (diet or "nonveg").lower().strip()
    if diet_norm == "jain":
        if dish.veg_type != "veg" or not bool(dish.jain_friendly):
            return False
        # Fail safely if dish name contradicts jain_friendly metadata (e.g. 'Garlic Onion Paneer')
        if find_non_jain_name_contradiction(dish) is not None:
            return False
        return True
    if diet_norm == "veg":
        return dish.veg_type == "veg"
    if diet_norm == "egg":
        return dish.veg_type in ("veg", "egg")
    return True  # nonveg allows all


def normalize_allergens(allergens: Optional[Iterable[str]]) -> set[str]:
    if not allergens:
        return set()
    return {a.strip().lower().replace(" ", "_").replace("-", "_") for a in allergens if a and a.strip()}


# Conservative allergen contradiction patterns keyed by canonical allergen category.
# Negated phrases (e.g. "peanut-free", "eggless") and non-dairy plant/nut qualifiers
# (e.g. "peanut butter", "coconut milk") are masked ONLY for text scanning;
# structured `dish.allergens` metadata is ALWAYS authoritative and never overridden.
_ALLERGEN_NEGATION_PATTERNS: dict[str, re.Pattern[str]] = {
    "peanut": re.compile(r"\b(peanut[\s-]*free|groundnut[\s-]*free|no\s+peanuts?|without\s+peanuts?)\b", re.IGNORECASE),
    "tree_nut": re.compile(
        r"\b(tree[\s-]*nut[\s-]*free|nut[\s-]*free|almond[\s-]*free|cashew[\s-]*free|"
        r"no\s+(?:tree[\s-]*)?nuts?|without\s+(?:tree[\s-]*)?nuts?)\b",
        re.IGNORECASE,
    ),
    "dairy": re.compile(
        r"\b(dairy[\s-]*free|milk[\s-]*free|lactose[\s-]*free|no\s+(?:dairy|milk|cheese|butter)|"
        r"without\s+(?:dairy|milk|cheese|butter))\b",
        re.IGNORECASE,
    ),
    "egg": re.compile(r"\b(eggless|egg[\s-]*free|no\s+eggs?|without\s+eggs?)\b", re.IGNORECASE),
    "shellfish": re.compile(r"\b(shellfish[\s-]*free|no\s+shellfish|without\s+shellfish)\b", re.IGNORECASE),
    "soy": re.compile(r"\b(soy[\s-]*free|soya[\s-]*free|no\s+soy(?:a)?|without\s+soy(?:a)?)\b", re.IGNORECASE),
    "gluten": re.compile(
        r"\b(gluten[\s-]*free(?:\s+(?:pasta|bread|noodles|roti|toast|macaroni|spaghetti))?|"
        r"wheat[\s-]*free|no\s+gluten|without\s+gluten)\b",
        re.IGNORECASE,
    ),
}

_DAIRY_NON_DAIRY_MASK_RE = re.compile(
    r"\b(peanut\s+butter|almond\s+butter|cashew\s+butter|sunflower\s+butter|"
    r"cocoa\s+butter|shea\s+butter|coconut\s+milk|coconut\s+cream|"
    r"almond\s+milk|soy\s+milk|soya\s+milk|oat\s+milk|rice\s+milk|cashew\s+milk)\b",
    re.IGNORECASE,
)

_ALLERGEN_CONTRADICTION_PATTERNS: dict[str, re.Pattern[str]] = {
    "peanut": re.compile(
        r"\b(peanuts?|groundnuts?|moongphali|mungphali|satay)\b",
        re.IGNORECASE,
    ),
    "tree_nut": re.compile(
        r"\b(almonds?|badam|cashews?|kaju|pistachios?|pista|walnuts?|akhrot|"
        r"hazelnuts?|pecans?|macadamias?|pine\s+nuts?|brazil\s+nuts?|praline|marzipan)\b",
        re.IGNORECASE,
    ),
    "dairy": re.compile(
        r"\b(milk|paneer|cheese|butter|ghee|cream|malai|curd|yogurt|yoghurt|lassi|"
        r"whey|buttermilk|khoya|mawa|rasmalai|kulfi|custard|cheddar|mozzarella|parmesan|ricotta)\b",
        re.IGNORECASE,
    ),
    "egg": re.compile(
        r"\b(eggs?|omelettes?|omelets?|anda|mayonnaise|mayo|frittata|shakshuka|meringue)\b",
        re.IGNORECASE,
    ),
    "shellfish": re.compile(
        r"\b(prawns?|shrimps?|crabs?|lobsters?|shellfish|mussels?|clams?|oysters?|"
        r"scallops?|crawfish|crayfish|langoustines?)\b",
        re.IGNORECASE,
    ),
    "soy": re.compile(
        r"\b(soy|soya|tofu|edamame|tempeh|miso|soy\s+sauce|soya\s+sauce|soybeans?)\b",
        re.IGNORECASE,
    ),
    "gluten": re.compile(
        r"\b(wheat|maida|atta|barley|rye|semolina|rava|sooji|suji|seitan|couscous|"
        r"bulgur|spelt|farro|naan|roti|paratha|chapati|bhature|kulcha|bread|"
        r"pasta|noodles|macaroni|spaghetti|brioche|croissant)\b",
        re.IGNORECASE,
    ),
}


def _dish_safety_text(dish: Dish) -> str:
    """Combine available dish name and optional description/ingredients fields."""
    parts: list[str] = [dish.name or ""]
    desc = getattr(dish, "description", None)
    if isinstance(desc, str) and desc.strip():
        parts.append(desc)
    ings = getattr(dish, "ingredients", None)
    if isinstance(ings, str) and ings.strip():
        parts.append(ings)
    elif isinstance(ings, (list, tuple)):
        parts.extend(str(x) for x in ings if x)
    return " | ".join(parts)


def find_allergen_contradictions(dish: Dish) -> dict[str, str]:
    """Conservatively detect allergens implied by dish name/ingredients text.

    Returns {canonical_allergen: matched_keyword} for any category implied by
    the dish text that is missing from structured `dish.allergens`.
    """
    raw_text = _dish_safety_text(dish)
    if not raw_text:
        return {}
    structured = normalize_allergens(dish.allergens or [])
    contradictions: dict[str, str] = {}
    for allergen, pattern in _ALLERGEN_CONTRADICTION_PATTERNS.items():
        if allergen in structured:
            continue
        scan_text = raw_text
        neg_pat = _ALLERGEN_NEGATION_PATTERNS.get(allergen)
        if neg_pat is not None:
            scan_text = neg_pat.sub(" ", scan_text)
        if allergen == "dairy":
            scan_text = _DAIRY_NON_DAIRY_MASK_RE.sub(" ", scan_text)
        match = pattern.search(scan_text)
        if match:
            contradictions[allergen] = match.group(0).lower()
    return contradictions


def find_allergen_conflicts(dish: Dish, user_allergens: Iterable[str]) -> list[str]:
    user_set = normalize_allergens(user_allergens)
    if not user_set:
        return []
    dish_set = normalize_allergens(dish.allergens or [])
    conflicts = set(user_set & dish_set)
    # Defence-in-depth: also check obvious egg veg_type mismatch even if allergen list omitted it.
    if "egg" in user_set and dish.veg_type == "egg":
        conflicts.add("egg")
    # Defence-in-depth (T92): conservatively flag dish-name/ingredient contradictions
    # even when structured `dish.allergens` is empty or incomplete.
    contradictions = find_allergen_contradictions(dish)
    conflicts |= (user_set & set(contradictions.keys()))
    return sorted(conflicts)


def validate_restaurant_open(restaurant: Restaurant) -> None:
    if not restaurant.is_open:
        raise GuardrailViolation(
            "RESTAURANT_CLOSED",
            f"{restaurant.name} ({restaurant.id}) is currently closed and not accepting orders.",
        )


def validate_dish_for_profile(dish: Dish, profile: Optional[UserProfile]) -> None:
    if profile is None:
        return
    if not is_diet_compatible(dish, profile.diet):
        if profile.diet == "jain":
            contradiction = find_non_jain_name_contradiction(dish) if dish.jain_friendly else None
            if contradiction:
                raise GuardrailViolation(
                    "JAIN_VIOLATION",
                    f"'{dish.name}' ({dish.id}) contradicts Jain dietary rules (contains '{contradiction}' despite metadata).",
                    details={"contradiction_keyword": contradiction},
                )
            raise GuardrailViolation(
                "JAIN_VIOLATION",
                f"'{dish.name}' ({dish.id}) is not Jain-friendly (diet profile: jain).",
            )
        raise GuardrailViolation(
            "DIET_VIOLATION",
            f"'{dish.name}' ({dish.id}, {dish.veg_type}) violates your dietary preference ({profile.diet}).",
        )
    user_set = normalize_allergens(profile.allergens or [])
    conflicts = find_allergen_conflicts(dish, user_set)
    if conflicts:
        contradictions = {
            k: v for k, v in find_allergen_contradictions(dish).items() if k in user_set
        }
        if contradictions:
            kw_list = ", ".join(f"{k} ('{v}')" for k, v in sorted(contradictions.items()))
            raise GuardrailViolation(
                "ALLERGEN_VIOLATION",
                (
                    f"'{dish.name}' ({dish.id}) may contain allergen(s) you avoid: {', '.join(conflicts)}. "
                    f"Blocked conservatively due to metadata contradiction: {kw_list}."
                ),
                details={"allergens": conflicts, "metadata_contradictions": contradictions},
            )
        raise GuardrailViolation(
            "ALLERGEN_VIOLATION",
            f"'{dish.name}' ({dish.id}) contains allergen(s) you avoid: {', '.join(conflicts)}.",
            details={"allergens": conflicts},
        )


def validate_budget(
    total_amount: int,
    profile: Optional[UserProfile],
    explicit_max_budget: Optional[int] = None,
    subtotal: Optional[int] = None,
    delivery_fee: Optional[int] = None,
    tax: Optional[int] = None,
    tax_rate: float = 0.05,
) -> None:
    budget_limit = explicit_max_budget if explicit_max_budget is not None else (profile.default_budget if profile else None)
    if budget_limit is not None and budget_limit > 0 and total_amount > budget_limit:
        excess = total_amount - budget_limit
        fee = int(delivery_fee or 0)
        remaining_for_items = max(0, budget_limit - fee)
        suggested_max_subtotal = int(remaining_for_items / (1.0 + tax_rate)) if remaining_for_items > 0 else 0
        details = {
            "projected_total": int(total_amount),
            "budget_limit": int(budget_limit),
            "excess_inr": int(excess),
            "subtotal": int(subtotal) if subtotal is not None else None,
            "delivery_fee": int(fee),
            "tax": int(tax) if tax is not None else None,
            "suggested_max_dish_price": suggested_max_subtotal,
        }
        raise GuardrailViolation(
            "BUDGET_EXCEEDED",
            (
                f"Projected order total ₹{total_amount} exceeds budget limit ₹{budget_limit} by ₹{excess} "
                f"(delivery ₹{fee}, tax ₹{tax or 0}). Max subtotal fitting this budget is ~₹{suggested_max_subtotal}."
            ),
            details=details,
        )
