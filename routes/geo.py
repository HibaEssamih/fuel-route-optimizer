import gzip
import math
from decimal import Decimal as D
from functools import lru_cache
from itertools import accumulate, pairwise

import shapely as sh
from django.conf import settings as cfg
from django.db import connection
from pyproj import Geod

from .models import Station
from .optimizer import Pump

MILE = 1609.344


@lru_cache
def boundary():
    with gzip.open(cfg.BASE_DIR / "data/us.wkb.gz") as f:
        b = sh.from_wkb(f.read())
    sh.prepare(b)
    return b


def inside(x, y):
    return bool(sh.intersects_xy(boundary(), x, y))


def match(coords, distance, demo=False):
    stations = (
        Station.objects.filter(precision__in=["verified", "address", "directory"])
        .exclude(lat=None)
        .exclude(lon=None)
    )
    stations = (
        stations.filter(source="synthetic")
        if demo
        else stations.exclude(source="synthetic")
    )
    if connection.vendor == "postgresql":
        stations = stations.extra(
            where=[
                "ST_DWithin(ST_SetSRID(ST_MakePoint(lon,lat),4326)::geography, ST_GeogFromWKB(%s), %s)"
            ],
            params=[sh.LineString(coords).wkb, cfg.OFFSET * MILE + 30],
        )
    # Index segments separately so self-intersections preserve route order.
    tree = sh.STRtree(sh.linestrings(list(pairwise(coords))))
    xs, ys = zip(*coords)
    lengths = Geod(ellps="WGS84").line_lengths(xs, ys)
    cumulative = list(accumulate(lengths, initial=0))
    pumps = []
    details = {}
    for s in stations:
        x, y = s.lon, s.lat
        scale = math.cos(math.radians(y))
        r = cfg.OFFSET / 68
        ids = sorted(tree.query(sh.box(x - r / scale, y - r, x + r / scale, y + r)))
        passes = []
        for j in ids:
            (a, b), (c, d) = coords[j], coords[j + 1]
            u, v = (a - x) * scale, b - y
            dx, dy = (c - a) * scale, d - b
            t = min(1, max(0, -(u * dx + v * dy) / (dx * dx + dy * dy or 1)))
            offset = math.hypot(u + t * dx, v + t * dy) * 69.1
            if offset > cfg.OFFSET:
                continue
            mile = (cumulative[j] + t * lengths[j]) / cumulative[-1] * float(distance)
            if not passes or mile - passes[-1][2] > 2 * cfg.OFFSET:
                passes.append([offset, mile, mile])
            else:
                passes[-1][2] = mile
                if offset < passes[-1][0]:
                    passes[-1][:2] = offset, mile
        for offset, mile, _ in passes:
            m = D(str(round(mile, 6)))
            pumps.append(Pump(m, s.price, s.external_id))
            details[s.external_id, float(m)] = {
                "station_name": s.name,
                "address": s.address,
                "city": s.city,
                "state": s.state,
                "latitude": y,
                "longitude": x,
                "distance_from_route_miles": round(offset, 4),
                "location_precision": s.precision,
                "coordinate_source": s.source,
                "access_verified": False,
            }
    return pumps, details
