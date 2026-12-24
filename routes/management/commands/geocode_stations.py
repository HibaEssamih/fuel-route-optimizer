"""Resolve unresolved rows with an operator-supplied private Nominatim server."""

import os
import time
from urllib.parse import urlsplit

import httpx
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from routes.geo import inside
from routes.models import Station


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("--limit", type=int, default=100)
        p.add_argument("--delay", type=float, default=1)

    def handle(self, **opts):
        url = os.environ.get("PRIVATE_NOMINATIM_URL", "").rstrip("/")
        host = urlsplit(url).hostname
        if not host or host.endswith("openstreetmap.org"):
            raise CommandError(
                "Configure your own private Nominatim URL. Public bulk queries disabled."
            )
        n = 0
        with httpx.Client(timeout=15) as c:
            for s in Station.objects.filter(precision="unresolved").order_by("pk")[
                : opts["limit"]
            ]:
                if not s.address:
                    continue
                try:
                    r = c.get(
                        url + "/search",
                        params={
                            "q": f"{s.address}, {s.city}, {s.state}",
                            "countrycodes": "us",
                            "format": "jsonv2",
                            "limit": 2,
                        },
                    )
                    r.raise_for_status()
                    hits = r.json()
                    if len(hits) == 1 and hits[0].get("addresstype") in (
                        "amenity",
                        "building",
                        "house",
                        "shop",
                    ):
                        x, y = float(hits[0]["lon"]), float(hits[0]["lat"])
                        if inside(x, y):
                            Station.objects.filter(pk=s.pk).update(
                                lon=x,
                                lat=y,
                                precision="review",
                                source="private Nominatim",
                                updated=timezone.now(),
                            )
                            n += 1
                except (httpx.HTTPError, ValueError, KeyError) as e:
                    raise CommandError(
                        f"Stopped at {s.external_id}. Correct the service and resume. {e}"
                    ) from e
                time.sleep(max(opts["delay"], 0))
        self.stdout.write(
            f"{n} matches staged for review. No unverified matches promoted."
        )
