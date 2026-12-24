import gzip
import json
import time
from functools import lru_cache

import httpx
from django.conf import settings as cfg
from django.core.cache import cache

from .geo import inside


class Problem(Exception):
    def __init__(self, code, msg, status=400):
        self.code, self.msg, self.status = code, msg, status


@lru_cache
def cities():
    with gzip.open(cfg.BASE_DIR / "data/cities.json.gz", "rt") as f:
        return json.load(f) + [["New York", "NY", -74.006, 40.7128]]


client = httpx.Client(
    timeout=10, headers={"User-Agent": f"FuelRoute/1.0 {cfg.CONTACT}".strip()}
)


def fetch(url, kind, stats, **params):
    stats[kind + "_api_calls"] += 1
    try:
        r = client.get(url, params=params)
        if r.status_code == 429:
            raise Problem("RATE_LIMIT_EXCEEDED", "Provider rate limit reached.", 429)
        if r.status_code == 400 and kind == "routing":
            raise Problem("ROUTE_NOT_FOUND", "No driving route.", 404)
        r.raise_for_status()
        return r.json()
    except httpx.TimeoutException:
        raise Problem(kind.upper() + "_TIMEOUT", "Provider timed out.", 504)
    except (httpx.HTTPError, ValueError):
        raise Problem(
            kind.upper() + "_PROVIDER_UNAVAILABLE", "Provider unavailable.", 503
        )


def resolve(v, stats):
    if isinstance(v, dict):
        x, y = v["longitude"], v["latitude"]
        name = f"{y}, {x}"
    else:
        name = v.strip()
        parts = [p.strip().lower() for p in name.split(",")]
        hits = {
            (a, b): (x, y)
            for a, b, x, y in cities()
            if a.lower() == parts[0]
            and (len(parts) == 1 or (len(parts) == 2 and b.lower() == parts[1]))
        }
        if len(hits) > 1:
            raise Problem("AMBIGUOUS_LOCATION", "Include the two-letter state.")
        if hits:
            label, (x, y) = next(iter(hits.items()))
            name = ", ".join(label)
        else:
            if not cfg.CONTACT:
                raise Problem(
                    "LOCATION_NOT_FOUND",
                    "Use a known US city, ST or coordinates. Address lookup is disabled.",
                    404,
                )
            import hashlib

            k = hashlib.sha256(name.lower().encode()).hexdigest()
            hit = cache.get(k)
            if not hit:
                if not cache.add("nominatim-lock", True, 15):
                    raise Problem(
                        "RATE_LIMIT_EXCEEDED", "Geocoder busy. Retry shortly.", 429
                    )
                try:
                    hits = fetch(
                        "https://nominatim.openstreetmap.org/search",
                        "geocoding",
                        stats,
                        q=name,
                        format="jsonv2",
                        countrycodes="us",
                        limit=2,
                    )
                    if not hits:
                        raise Problem("LOCATION_NOT_FOUND", "No US match.", 404)
                    if len(hits) > 1:
                        raise Problem(
                            "AMBIGUOUS_LOCATION", "Give a more specific address."
                        )
                    hit = hits[0]
                    cache.set(k, hit, 604800)
                finally:
                    time.sleep(1.05)
                    cache.delete("nominatim-lock")
            x, y = float(hit["lon"]), float(hit["lat"])
    if not inside(x, y):
        raise Problem("LOCATION_OUTSIDE_USA", "Choose a US location.")
    return {"name": name, "latitude": y, "longitude": x}


def road(a, b, stats, demo):
    if demo:
        with gzip.open(cfg.BASE_DIR / "data/example.json.gz", "rt") as f:
            return json.load(f)
    pair = ";".join(f"{p['longitude']},{p['latitude']}" for p in [a, b])
    k = f"road:{cfg.OSRM}:{pair}"
    data = cache.get(k)
    if data:
        return data
    obj = fetch(
        f"{cfg.OSRM}/route/v1/driving/{pair}",
        "routing",
        stats,
        overview="full",
        geometries="geojson",
        steps="false",
    )
    if obj.get("code") in ("NoRoute", "NoSegment"):
        raise Problem("ROUTE_NOT_FOUND", "No driving route.", 404)
    try:
        data = obj["routes"][0]
        if (
            data["distance"] <= 0
            or data["duration"] < 0
            or len(data["geometry"]["coordinates"]) < 2
        ):
            raise ValueError()
    except (KeyError, IndexError, TypeError, ValueError):
        raise Problem("INVALID_PROVIDER_RESPONSE", "Invalid route.", 502)
    cache.set(k, data, 3600)
    return data
