import csv
import hashlib
import io
import re
from collections import Counter
from decimal import Decimal as D
from decimal import InvalidOperation
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from routes.geo import inside
from routes.models import Station


def norm(s):
    return re.sub("[^a-z0-9]", "", s.lower())


def read(path):
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeError:
        text = raw.decode("cp1252")
    r = csv.DictReader(
        io.StringIO(text), delimiter=max(",;\t", key=text.splitlines()[0].count)
    )
    if not r.fieldnames:
        raise CommandError("Empty CSV")
    r.fieldnames = [norm(k) for k in r.fieldnames]
    return r


class Command(BaseCommand):
    help = "Upsert one product. Optional offline coordinate file keyed by external_id."

    def add_arguments(self, p):
        p.add_argument("--file", required=True)
        p.add_argument("--locations")
        p.add_argument("--dry-run", action="store_true")
        p.add_argument(
            "--replace", action="store_true", help="Replace dataset atomically"
        )
        p.add_argument("--batch-size", type=int, default=500)
        p.add_argument(
            "--update-existing", action="store_true", help="Default behavior"
        )

    @transaction.atomic
    def handle(self, **o):
        reader = read(o["file"])
        if not {"price", "retailprice"} & set(reader.fieldnames) or not {
            "name",
            "truckstopname",
            "stationname",
        } & set(reader.fieldnames):
            raise CommandError(
                f"Missing station name or price. Columns {reader.fieldnames}"
            )
        locations = (
            {r["externalid"].strip(): r for r in read(o["locations"])}
            if o["locations"]
            else {}
        )
        rows = {}
        counts = Counter()
        for i, r in enumerate(reader, 2):
            counts["rows"] += 1

            def get(*keys, r=r):
                return next((" ".join(r[k].split()) for k in keys if r.get(k)), "")

            name = get("truckstopname", "name", "stationname")
            address, city, state = get("address"), get("city"), get("state").upper()
            key = (
                get("opistruckstopid", "externalid", "truckstopid", "id")
                or hashlib.sha256(
                    repr((name, address, city, state)).encode()
                ).hexdigest()
            )
            if state in [
                "AB",
                "BC",
                "MB",
                "NB",
                "NL",
                "NS",
                "NT",
                "NU",
                "ON",
                "PE",
                "QC",
                "SK",
                "YT",
            ]:
                counts["outside_us"] += 1
                continue
            if key in locations:
                r.update(
                    {
                        k: v
                        for k, v in locations[key].items()
                        if k in ("latitude", "longitude", "precision", "source")
                    }
                )
            try:
                price = D(get("retailprice", "price").lstrip("$"))
                if (
                    not price.is_finite()
                    or not 0 < price < 100000
                    or price.as_tuple().exponent < -8
                    or not name
                    or len(state) != 2
                ):
                    raise ValueError()
                lat = lon = None
                precision = "unresolved"
                if get("latitude", "lat") or get("longitude", "lon", "lng"):
                    lat, lon = (
                        float(get("latitude", "lat")),
                        float(get("longitude", "lon", "lng")),
                    )
                    if not inside(lon, lat):
                        raise ValueError()
                    precision = get("precision").lower() or "address"
                if key in rows:
                    counts["duplicates"] += 1
                    if rows[key].price <= price:
                        continue
                rows[key] = Station(
                    external_id=key,
                    name=name,
                    address=address,
                    city=city,
                    state=state,
                    price=price,
                    lat=lat,
                    lon=lon,
                    precision=precision,
                    source=get("source") or "CSV",
                )
            except (InvalidOperation, ValueError):
                counts["invalid"] += 1
                self.stderr.write(f"Invalid row {i}")
        if not rows:
            raise CommandError("No valid rows")
        if o["replace"]:
            if counts["invalid"]:
                raise CommandError("Fix invalid rows before replacing")
            Station.objects.all().delete()
        counts["updated"] = Station.objects.filter(external_id__in=rows.keys()).count()
        counts["inserted"] = len(rows) - counts["updated"]
        counts.update(s.precision for s in rows.values())
        Station.objects.bulk_create(
            list(rows.values()),
            batch_size=o["batch_size"],
            update_conflicts=True,
            unique_fields=["external_id"],
            update_fields=[
                "name",
                "address",
                "city",
                "state",
                "price",
                "lat",
                "lon",
                "precision",
                "source",
                "updated",
            ],
        )
        if o["dry_run"]:
            transaction.set_rollback(True)
        self.stdout.write(str(dict(counts)))
