from pathlib import Path

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction

from routes.models import Station


class Command(BaseCommand):
    help = "Load the private price snapshot or initialize the sample-only checkout."

    @transaction.atomic
    def handle(self, **opts):
        root = Path("data/raw")
        prices = root / "fuel-prices-for-be-assessment.csv"
        points = root / "locations.csv"
        if prices.exists():
            if points.exists():
                call_command("import_stations", file=str(prices), locations=str(points))
            else:
                call_command("prepare_prices")
        elif not Station.objects.exclude(source="synthetic").exists():
            self.stderr.write(
                "No employer CSV in data/raw. Only recorded examples have stations."
            )
        call_command("import_stations", file="data/sample.csv")
