from statistics import median
from time import perf_counter

from django.core.management.base import BaseCommand, CommandError
from django.test import Client, override_settings
from django.utils import timezone

from routes.models import Trip


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("--live", action="store_true")

    @override_settings(ALLOWED_HOSTS=["testserver"])
    def handle(self, **o):
        Trip.objects.filter(expires__lt=timezone.now()).delete()
        cases = [
            {
                "start": "New York, NY",
                "finish": "Chicago, IL",
                "demo": True,
                "initial_fuel_gallons": 20,
            }
        ]
        if o["live"]:
            cases += [
                {"start": "New York, NY", "finish": "Philadelphia, PA"},
                {
                    "start": {"latitude": 40.7128, "longitude": -74.006},
                    "finish": "Chicago, IL",
                },
                {"start": "Dallas, TX", "finish": "Los Angeles, CA"},
            ]
        for case in cases:
            c = Client()
            ms = []
            for i in range(11):
                t = perf_counter()
                r = c.post(
                    "/api/v1/routes/optimize/", case, content_type="application/json"
                )
                ms.append(round((perf_counter() - t) * 1000, 2))
                if r.status_code != 200:
                    if not o["live"]:
                        raise CommandError(str(r.content))
                    self.stderr.write(str(r.content))
                    break
                if i == 0:
                    self.stdout.write(f"{case} {r.json()['metadata']}")
            if len(ms) == 11:
                self.stdout.write(
                    f"First {ms[0]} ms. Warm median {median(ms[1:])} ms. Warm max {max(ms[1:])} ms."
                )
