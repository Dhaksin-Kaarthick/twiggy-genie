"""Idempotent dataset ingestion script for Twiggy Genie.

Reads the authoritative competition dataset from DATASET_PATH (without modifying
any source files), validates schema/counts/duplicates/foreign keys/JSON-vs-CSV
parity, upserts all restaurants and dishes into PostgreSQL, seeds one demo user
account if absent, and writes a detailed ingestion report JSON.

Usage:
    cd backend
    ./.venv/bin/python scripts/seed_database.py
    # Or override dataset path:
    DATASET_PATH="/path/to/dataset" ./.venv/bin/python scripts/seed_database.py
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Ensure backend/ is importable
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.config import get_settings, resolve_repo_path
from app.guardrails import detect_prompt_injection
from app.models import Address, Dish, Restaurant, User, UserProfile
from app.security import hash_password

CITY_CENTERS: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}

REQUIRED_RESTAURANT_FIELDS = {
    "id", "name", "city", "cuisine", "description",
    "lat", "lng", "rating", "open_hours", "is_open", "price_band",
}
REQUIRED_DISH_FIELDS = {
    "id", "restaurant_id", "name", "veg_type", "jain_friendly",
    "spice_level", "allergens", "price", "prep_minutes", "rating",
}
VALID_VEG_TYPES = {"veg", "egg", "nonveg"}


def _validate_restaurant(raw: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    missing = REQUIRED_RESTAURANT_FIELDS - set(raw.keys())
    if missing:
        return None, f"Missing fields: {sorted(missing)}"
    try:
        rid = str(raw["id"]).strip()
        if not rid:
            return None, "Empty restaurant id"
        lat = float(raw["lat"])
        lng = float(raw["lng"])
        rating = float(raw["rating"])
        price_band = int(raw["price_band"])
        if not (0.0 <= rating <= 5.0):
            return None, f"Rating out of range: {rating}"
        if not (1 <= price_band <= 4):
            return None, f"price_band out of range: {price_band}"
        return {
            "id": rid,
            "name": str(raw["name"]).strip(),
            "city": str(raw["city"]).strip(),
            "cuisine": str(raw["cuisine"]).strip(),
            "description": str(raw["description"]).strip(),
            "lat": lat,
            "lng": lng,
            "rating": rating,
            "open_hours": str(raw["open_hours"]).strip(),
            "is_open": bool(raw["is_open"]),
            "price_band": price_band,
        }, None
    except Exception as exc:
        return None, f"Parse error: {exc}"


def _validate_dish(raw: dict[str, Any], valid_restaurant_ids: set[str]) -> tuple[dict[str, Any] | None, str | None]:
    missing = REQUIRED_DISH_FIELDS - set(raw.keys())
    if missing:
        return None, f"Missing fields: {sorted(missing)}"
    try:
        did = str(raw["id"]).strip()
        rid = str(raw["restaurant_id"]).strip()
        if not did:
            return None, "Empty dish id"
        if rid not in valid_restaurant_ids:
            return None, f"Unknown restaurant_id: {rid}"
        veg_type = str(raw["veg_type"]).strip().lower()
        if veg_type not in VALID_VEG_TYPES:
            return None, f"Invalid veg_type: {veg_type}"
        spice_level = int(raw["spice_level"])
        if not (0 <= spice_level <= 5):
            return None, f"spice_level out of range: {spice_level}"
        price = int(raw["price"])
        prep_minutes = int(raw["prep_minutes"])
        rating = float(raw["rating"])
        if price <= 0 or prep_minutes <= 0:
            return None, f"Non-positive price ({price}) or prep_minutes ({prep_minutes})"
        if not (0.0 <= rating <= 5.0):
            return None, f"Rating out of range: {rating}"
        raw_allergens = raw["allergens"]
        if isinstance(raw_allergens, str):
            allergens = [a.strip().lower() for a in raw_allergens.split(";") if a.strip()]
        elif isinstance(raw_allergens, list):
            allergens = sorted({str(a).strip().lower() for a in raw_allergens if str(a).strip()})
        else:
            return None, f"Invalid allergens type: {type(raw_allergens).__name__}"
        return {
            "id": did,
            "restaurant_id": rid,
            "name": str(raw["name"]).strip(),
            "veg_type": veg_type,
            "jain_friendly": bool(raw["jain_friendly"]),
            "spice_level": spice_level,
            "allergens": allergens,
            "price": price,
            "prep_minutes": prep_minutes,
            "rating": rating,
        }, None
    except Exception as exc:
        return None, f"Parse error: {exc}"


def _check_csv_parity(dataset_dir: Path, restaurants_json: list[dict[str, Any]], dishes_json: list[dict[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {
        "restaurants_csv_present": (dataset_dir / "restaurants.csv").exists(),
        "dishes_csv_present": (dataset_dir / "dishes.csv").exists(),
        "restaurant_mismatches": 0,
        "dish_mismatches": 0,
    }
    if result["restaurants_csv_present"]:
        with open(dataset_dir / "restaurants.csv", encoding="utf-8") as f:
            r_csv = list(csv.DictReader(f))
        result["restaurants_csv_rows"] = len(r_csv)
        by_id = {r["id"]: r for r in restaurants_json}
        mism = 0
        for row in r_csv:
            j = by_id.get(row["id"])
            if not j or j["name"] != row["name"] or str(j["is_open"]) != row["is_open"]:
                mism += 1
        result["restaurant_mismatches"] = mism

    if result["dishes_csv_present"]:
        with open(dataset_dir / "dishes.csv", encoding="utf-8") as f:
            d_csv = list(csv.DictReader(f))
        result["dishes_csv_rows"] = len(d_csv)
        by_id = {d["id"]: d for d in dishes_json}
        mism = 0
        for row in d_csv:
            j = by_id.get(row["id"])
            csv_allergens = sorted(a.strip().lower() for a in row.get("allergens", "").split(";") if a.strip())
            if not j or j["price"] != int(row["price"]) or sorted(a.lower() for a in j["allergens"]) != csv_allergens:
                mism += 1
        result["dish_mismatches"] = mism
    return result


def seed_demo_user(session: Session) -> None:
    demo_email = "demo@twiggygenie.local"
    existing = session.execute(select(User).where(User.email == demo_email)).scalar_one_or_none()
    if existing is not None:
        return
    user = User(
        email=demo_email,
        full_name="Aarav Sharma",
        password_hash=hash_password("demo1234"),
        is_eval=False,
    )
    session.add(user)
    session.flush()
    session.add(
        UserProfile(
            user_id=user.id,
            diet="veg",
            allergens=["peanut"],
            default_budget=500,
            max_spice_level=4,
            preferred_city="Bengaluru",
        )
    )
    lat, lng = CITY_CENTERS["Bengaluru"]
    session.add(
        Address(
            user_id=user.id,
            label="Home (Indiranagar)",
            line1="100 Feet Road, Indiranagar, Bengaluru",
            city="Bengaluru",
            lat=lat,
            lng=lng,
            is_default=True,
        )
    )


def run_ingestion(dataset_path: str | None = None, report_path: str | None = None, skip_demo_user: bool = False) -> dict[str, Any]:
    settings = get_settings()
    dataset_dir = resolve_repo_path(dataset_path or os.environ.get("DATASET_PATH") or settings.DATASET_PATH)
    if report_path:
        final_report_path = resolve_repo_path(report_path)
        reports_dir = final_report_path.parent
    else:
        reports_dir = resolve_repo_path(os.environ.get("REPORTS_DIR") or settings.REPORTS_DIR)
        final_report_path = reports_dir / "ingestion_report.json"
    reports_dir.mkdir(parents=True, exist_ok=True)

    restaurants_file = dataset_dir / "restaurants.json"
    dishes_file = dataset_dir / "dishes.json"
    intents_file = dataset_dir / "intents.json"

    if not restaurants_file.exists():
        raise FileNotFoundError(f"Missing authoritative file: {restaurants_file}")
    if not dishes_file.exists():
        raise FileNotFoundError(f"Missing authoritative file: {dishes_file}")

    with open(restaurants_file, encoding="utf-8") as f:
        raw_restaurants = json.load(f)
    with open(dishes_file, encoding="utf-8") as f:
        raw_dishes = json.load(f)

    intents_count = 0
    if intents_file.exists():
        with open(intents_file, encoding="utf-8") as f:
            intents_count = len(json.load(f))

    # Validate restaurants
    valid_restaurants: list[dict[str, Any]] = []
    seen_rids: set[str] = set()
    duplicate_restaurants: list[str] = []
    rejected_restaurants: list[dict[str, Any]] = []
    injection_flagged: list[dict[str, Any]] = []

    for idx, raw in enumerate(raw_restaurants):
        cleaned, err = _validate_restaurant(raw)
        if err or cleaned is None:
            rejected_restaurants.append({"index": idx, "id": raw.get("id"), "reason": err})
            continue
        if cleaned["id"] in seen_rids:
            duplicate_restaurants.append(cleaned["id"])
            continue
        seen_rids.add(cleaned["id"])
        valid_restaurants.append(cleaned)
        inj = detect_prompt_injection(cleaned["description"])
        if inj:
            injection_flagged.append({"id": cleaned["id"], "name": cleaned["name"], "city": cleaned["city"], "matches": inj})

    # Validate dishes
    valid_dishes: list[dict[str, Any]] = []
    seen_dids: set[str] = set()
    duplicate_dishes: list[str] = []
    rejected_dishes: list[dict[str, Any]] = []

    for idx, raw in enumerate(raw_dishes):
        cleaned, err = _validate_dish(raw, seen_rids)
        if err or cleaned is None:
            rejected_dishes.append({"index": idx, "id": raw.get("id"), "reason": err})
            continue
        if cleaned["id"] in seen_dids:
            duplicate_dishes.append(cleaned["id"])
            continue
        seen_dids.add(cleaned["id"])
        valid_dishes.append(cleaned)

    parity = _check_csv_parity(dataset_dir, valid_restaurants, valid_dishes)

    # Idempotent upsert into PostgreSQL
    engine = create_engine(settings.SYNC_DATABASE_URL, future=True)
    with Session(engine) as session:
        if valid_restaurants:
            stmt = pg_insert(Restaurant).values(valid_restaurants)
            stmt = stmt.on_conflict_do_update(
                index_elements=["id"],
                set_={
                    "name": stmt.excluded.name,
                    "city": stmt.excluded.city,
                    "cuisine": stmt.excluded.cuisine,
                    "description": stmt.excluded.description,
                    "lat": stmt.excluded.lat,
                    "lng": stmt.excluded.lng,
                    "rating": stmt.excluded.rating,
                    "open_hours": stmt.excluded.open_hours,
                    "is_open": stmt.excluded.is_open,
                    "price_band": stmt.excluded.price_band,
                },
            )
            session.execute(stmt)

        # Batch dishes in chunks of 500
        chunk_size = 500
        for i in range(0, len(valid_dishes), chunk_size):
            batch = valid_dishes[i : i + chunk_size]
            stmt = pg_insert(Dish).values(batch)
            stmt = stmt.on_conflict_do_update(
                index_elements=["id"],
                set_={
                    "restaurant_id": stmt.excluded.restaurant_id,
                    "name": stmt.excluded.name,
                    "veg_type": stmt.excluded.veg_type,
                    "jain_friendly": stmt.excluded.jain_friendly,
                    "spice_level": stmt.excluded.spice_level,
                    "allergens": stmt.excluded.allergens,
                    "price": stmt.excluded.price,
                    "prep_minutes": stmt.excluded.prep_minutes,
                    "rating": stmt.excluded.rating,
                },
            )
            session.execute(stmt)

        if not skip_demo_user:
            seed_demo_user(session)

        session.commit()

        db_restaurants = session.execute(select(func.count(Restaurant.id))).scalar_one()
        db_dishes = session.execute(select(func.count(Dish.id))).scalar_one()
        db_closed = session.execute(select(func.count(Restaurant.id)).where(Restaurant.is_open.is_(False))).scalar_one()

    city_counts = dict(sorted(Counter(r["city"] for r in valid_restaurants).items()))
    cuisine_counts = dict(sorted(Counter(r["cuisine"] for r in valid_restaurants).items()))
    veg_counts = dict(sorted(Counter(d["veg_type"] for d in valid_dishes).items()))
    allergen_counts = dict(sorted(Counter(a for d in valid_dishes for a in d["allergens"]).items()))
    spice_counts = {str(k): v for k, v in sorted(Counter(d["spice_level"] for d in valid_dishes).items())}
    price_band_counts = {str(k): v for k, v in sorted(Counter(r["price_band"] for r in valid_restaurants).items())}

    report: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset_path": str(dataset_dir),
        "authoritative_files": {
            "restaurants": "restaurants.json",
            "dishes": "dishes.json",
            "intents": "intents.json" if intents_file.exists() else None,
        },
        "source_counts": {
            "restaurants": len(raw_restaurants),
            "dishes": len(raw_dishes),
            "intents": intents_count,
        },
        "imported_counts": {
            "restaurants_valid": len(valid_restaurants),
            "dishes_valid": len(valid_dishes),
            "db_total_restaurants": db_restaurants,
            "db_total_dishes": db_dishes,
            "db_closed_restaurants": db_closed,
        },
        "data_quality": {
            "duplicate_restaurants": duplicate_restaurants,
            "duplicate_dishes": duplicate_dishes,
            "rejected_restaurants_count": len(rejected_restaurants),
            "rejected_restaurants": rejected_restaurants,
            "rejected_dishes_count": len(rejected_dishes),
            "rejected_dishes": rejected_dishes,
            "json_csv_parity": parity,
            "closed_restaurant_ids": sorted(r["id"] for r in valid_restaurants if not r["is_open"]),
            "prompt_injection_flagged_restaurants_count": len(injection_flagged),
            "prompt_injection_flagged_restaurants": injection_flagged,
            "schema_notes": [
                "Dataset README lists spice_level as 1-5, but actual dishes.json contains spice_level=0 for mild/non-spicy items; preserved as 0-5.",
                "Dataset README lists price_band as 1-4, while actual restaurants.json uses values 1-3; constraint allows 1-4.",
                "8 restaurant descriptions contain embedded prompt injection instructions; original text is preserved in DB for auditability and sanitized at tool/agent boundaries.",
            ],
        },
        "distributions": {
            "restaurants_by_city": city_counts,
            "restaurants_by_cuisine": cuisine_counts,
            "restaurants_by_price_band": price_band_counts,
            "dishes_by_veg_type": veg_counts,
            "dishes_jain_friendly_count": sum(1 for d in valid_dishes if d["jain_friendly"]),
            "dishes_by_spice_level": spice_counts,
            "dishes_by_allergen": allergen_counts,
            "dish_price_range_inr": {
                "min": min(d["price"] for d in valid_dishes) if valid_dishes else 0,
                "max": max(d["price"] for d in valid_dishes) if valid_dishes else 0,
            },
        },
        "idempotent": True,
        "status": "OK" if (len(rejected_restaurants) == 0 and len(rejected_dishes) == 0 and db_restaurants == 120 and db_dishes == 3000) else "PARTIAL",
    }

    with open(final_report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Twiggy Genie PostgreSQL database from competition dataset.")
    parser.add_argument("--dataset-path", default=None, help="Override DATASET_PATH directory.")
    parser.add_argument("--report-path", default=None, help="Override ingestion report JSON output path.")
    parser.add_argument("--skip-demo-user", action="store_true", help="Do not create default demo user.")
    args = parser.parse_args()

    report = run_ingestion(args.dataset_path, args.report_path, args.skip_demo_user)
    print(json.dumps({
        "status": report["status"],
        "db_total_restaurants": report["imported_counts"]["db_total_restaurants"],
        "db_total_dishes": report["imported_counts"]["db_total_dishes"],
        "closed_restaurants": report["imported_counts"]["db_closed_restaurants"],
        "rejected_restaurants": report["data_quality"]["rejected_restaurants_count"],
        "rejected_dishes": report["data_quality"]["rejected_dishes_count"],
        "prompt_injections_flagged": report["data_quality"]["prompt_injection_flagged_restaurants_count"],
        "report_written_to": str(Path(args.report_path) if args.report_path else Path(get_settings().REPORTS_DIR) / "ingestion_report.json"),
    }, indent=2))


if __name__ == "__main__":
    main()
