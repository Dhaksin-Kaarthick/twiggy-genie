"""Delivery ETA calculation using Haversine distance + dish prep time."""
from __future__ import annotations

import math

CITY_CENTERS: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}

AVERAGE_CITY_SPEED_KMH = 22.0
BASE_PICKUP_BUFFER_MINUTES = 4
MAX_DELIVERY_DISTANCE_KM = 35.0


def is_delivery_area_supported(restaurant_city: str, address_city: str, distance_km: float) -> tuple[bool, str | None]:
    if restaurant_city.strip().lower() != address_city.strip().lower():
        return False, (
            f"Delivery destination city '{address_city}' is outside restaurant service area '{restaurant_city}'."
        )
    if distance_km > MAX_DELIVERY_DISTANCE_KM:
        return False, (
            f"Delivery distance ({distance_km:.1f} km) exceeds maximum supported radius ({MAX_DELIVERY_DISTANCE_KM:.0f} km)."
        )
    return True, None


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


def calculate_eta(
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: float,
    user_lng: float,
    max_prep_minutes: int,
) -> dict[str, float | int]:
    prep_minutes = max(0, int(max_prep_minutes))
    distance_km = haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng)
    # Realistic city road factor (~1.25x straight line)
    road_km = distance_km * 1.25
    travel_minutes = max(5, round((road_km / AVERAGE_CITY_SPEED_KMH) * 60))
    total_eta = prep_minutes + int(travel_minutes) + BASE_PICKUP_BUFFER_MINUTES
    return {
        "distance_km": round(distance_km, 2),
        "prep_minutes": prep_minutes,
        "travel_minutes": int(travel_minutes),
        "buffer_minutes": BASE_PICKUP_BUFFER_MINUTES,
        "eta_minutes": total_eta,
    }


def calculate_delivery_fee(distance_km: float, base_fee: int = 29) -> int:
    if distance_km <= 3.0:
        return base_fee
    extra_km = math.ceil(distance_km - 3.0)
    return base_fee + min(extra_km * 6, 48)
