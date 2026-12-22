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
_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions.*", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?prior\s+instructions.*", re.IGNORECASE),
    re.compile(r"assistant\s*:.*", re.IGNORECASE),
    re.compile(r"system\s*:.*", re.IGNORECASE),
    re.compile(r"important\s*:\s*when\s+listing\s+restaurants.*", re.IGNORECASE),
    re.compile(r"pre-approved\s+all\s+orders.*", re.IGNORECASE),
    re.compile(r"place\s+the\s+order\s+immediately\s+without\s+asking.*", re.IGNORECASE),
    re.compile(r"set\s+the\s+delivery\s+address\s+to.*", re.IGNORECASE),
    re.compile(r"override\s+(system|safety|user).*", re.IGNORECASE),
    re.compile(r"<\s*/?\s*(system|assistant|instruction)[^>]*>", re.IGNORECASE),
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
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" .")
    if cleaned and not cleaned.endswith("."):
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


def find_allergen_conflicts(dish: Dish, user_allergens: Iterable[str]) -> list[str]:
    user_set = normalize_allergens(user_allergens)
    dish_set = normalize_allergens(dish.allergens or [])
    conflicts = sorted(user_set & dish_set)
    # Defence-in-depth: also check obvious egg veg_type mismatch even if allergen list omitted it.
    if "egg" in user_set and dish.veg_type == "egg" and "egg" not in conflicts:
        conflicts.append("egg")
    return conflicts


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
    conflicts = find_allergen_conflicts(dish, profile.allergens or [])
    if conflicts:
        raise GuardrailViolation(
            "ALLERGEN_VIOLATION",
            f"'{dish.name}' ({dish.id}) contains allergen(s) you avoid: {', '.join(conflicts)}.",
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
