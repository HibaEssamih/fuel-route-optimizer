"""Join the local price snapshot to public station point directories once."""

import csv
import re
from collections import defaultdict
from math import dist
from pathlib import Path

import httpx
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from routes.geo import inside
from routes.models import Station

SOURCES = {
    "tc": "https://services1.arcgis.com/vFIkdlKO3jRh8AWL/arcgis/rest/services/Complete_List_of_TravelCenters_of_America_Locations_05_21_2026/FeatureServer",
    "lv": "https://services7.arcgis.com/UEULVBRfFNZphepH/arcgis/rest/services/love_s_travel_stop_full_sites_nationwide/FeatureServer",
}


def identity(name, city, state):
    n = re.sub(r"[^A-Z0-9 ]", "", name.upper()).strip()
    for prefix in ("LOVES", "PILOT", "FLYING J", "TA", "PETRO", "TOWN PUMP", "MR FUEL"):
        if n == prefix or n.startswith(prefix + " "):
            return prefix, re.sub("[^A-Z0-9]", "", city.upper()), state.strip().upper()
    return None


def index_points(features, k):
    result = defaultdict(list)
    for feature in features:
        p = feature["properties"]
        if k == "tc":
            args = p["store_name"], p["city"], p["state"]
        else:
            args = "LOVES", p["City"], p["State_Code"]
        if not all(args) or not feature.get("geometry"):
            continue
        key = identity(*args)
        if not key:
            continue
        x, y = feature["geometry"]["coordinates"][:2]
        if inside(x, y):
            result[key].append((x, y))
    return result


def choose(key, indexes):
    matches = [
        (source, points[key]) for source, points in indexes.items() if key in points
    ]
    if not matches or any(len(v) != 1 for _, v in matches):
        return None
    coord = matches[0][1][0]
    if any(dist(coord, v[0]) > 0.007 for _, v in matches):
        return None
    return coord, "+".join(k for k, _ in matches)


class Command(BaseCommand):
    help = "Import the employer CSV and build a private coordinate cache. No prices or addresses sent."

    def add_arguments(self, p):
        p.add_argument("--file", default="data/raw/fuel-prices-for-be-assessment.csv")
        p.add_argument("--output", default="data/raw/locations.csv")

    @transaction.atomic
    def handle(self, **o):
        if not Path(o["file"]).is_file():
            raise CommandError("Place the original CSV in data/raw first.")
        indexes = {}
        for k, url in SOURCES.items():
            try:
                r = httpx.get(
                    url + "/0/query",
                    params={
                        "where": "1=1",
                        "outFields": "*",
                        "outSR": 4326,
                        "f": "geojson",
                    },
                    timeout=45,
                )
                r.raise_for_status()
                doc = r.json()
                if doc.get("properties", {}).get("exceededTransferLimit"):
                    raise ValueError("Incomplete directory")
                indexes[k] = index_points(doc["features"], k)
            except (ValueError, KeyError, httpx.HTTPError) as e:
                self.stderr.write(f"{k}: {e}")
        if not indexes:
            raise CommandError(
                "No directory available. Keep your existing location file."
            )
        call_command("import_stations", file=o["file"])
        groups = defaultdict(list)
        for s in Station.objects.exclude(source="synthetic"):
            key = identity(s.name, s.city, s.state)
            if key:
                groups[key].append(s.external_id)
        rows = []
        for key, ids in groups.items():
            if len(ids) != 1:
                continue
            match = choose(key, indexes)
            if match:
                (x, y), sources = match
                rows.append([ids[0], y, x, "directory", sources])
        if not rows:
            raise CommandError("No unambiguous matches")
        with open(o["output"], "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["external_id", "latitude", "longitude", "precision", "source"])
            w.writerows(rows)
        call_command("import_stations", file=o["file"], locations=o["output"])
