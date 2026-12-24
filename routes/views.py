import hashlib
import json
import time
from datetime import timedelta
from decimal import Decimal as D

from django.conf import settings as cfg
from django.db import DatabaseError, connection
from django.db.models import Count, Max
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from drf_spectacular.utils import OpenApiExample, extend_schema, extend_schema_field
from rest_framework import serializers as s
from rest_framework.response import Response
from rest_framework.views import APIView, exception_handler

from .geo import MILE, match
from .models import Station, Trip
from .optimizer import Infeasible, money, optimize
from .providers import Problem, resolve, road


def handle(exc, ctx):
    if isinstance(exc, Problem):
        return Response(
            {"success": False, "error": {"code": exc.code, "message": exc.msg}},
            status=exc.status,
        )
    r = exception_handler(exc, ctx)
    if r is not None:
        r.data = {
            "success": False,
            "error": {
                "code": "RATE_LIMIT_EXCEEDED"
                if r.status_code == 429
                else "INVALID_INPUT",
                "message": "Request rejected",
                "details": r.data,
            },
        }
    return r


class Point(s.Serializer):
    latitude = s.FloatField(min_value=-90, max_value=90)
    longitude = s.FloatField(min_value=-180, max_value=180)


@extend_schema_field(
    {
        "oneOf": [
            {"type": "string"},
            {
                "type": "object",
                "required": ["latitude", "longitude"],
                "properties": {
                    "latitude": {"type": "number"},
                    "longitude": {"type": "number"},
                },
            },
        ]
    }
)
class Location(s.Field):
    def to_internal_value(self, v):
        if isinstance(v, str) and 0 < len(v.strip()) <= 200:
            return " ".join(v.split())
        if isinstance(v, dict):
            p = Point(data=v)
            p.is_valid(raise_exception=True)
            return p.validated_data
        raise s.ValidationError("Enter a city, ST or latitude/longitude.")


class Request(s.Serializer):
    start = Location()
    finish = Location()
    initial_fuel_gallons = s.DecimalField(
        10, 5, min_value=D(0), max_value=cfg.CAPACITY, default=cfg.CAPACITY
    )
    initial_price = s.DecimalField(12, 7, min_value=D("0.0000001"), required=False)
    demo = s.BooleanField(default=False)


class Result(s.Serializer):
    success = s.BooleanField()
    route_id = s.UUIDField()
    route = s.DictField()
    vehicle = s.DictField()
    fuel_stops = s.ListField(child=s.DictField())
    summary = s.DictField()
    map = s.DictField()
    metadata = s.DictField()


def stored(pk):
    trip = Trip.objects.defer("geometry").filter(pk=pk).first()
    if not trip:
        raise Problem("ROUTE_NOT_FOUND", "Unknown route.", 404)
    if trip.expires <= timezone.now():
        raise Problem("ROUTE_EXPIRED", "Calculate this route again.", 410)
    return trip


def response(req, t, stats, started):
    url = req.build_absolute_uri
    return Response(
        dict(
            t.result,
            route_id=str(t.pk),
            map={
                "url": url(f"/routes/{t.pk}/map/"),
                "geojson_url": url(f"/api/v1/routes/{t.pk}/geojson/"),
            },
            metadata=dict(
                t.result["metadata"],
                **stats,
                processing_time_ms=round((time.perf_counter() - started) * 1000, 2),
            ),
        )
    )


def stats():
    return {"cached": True, "routing_api_calls": 0, "geocoding_api_calls": 0}


class Optimize(APIView):
    @extend_schema(
        request=Request,
        responses={200: Result, 400: dict, 404: dict, 422: dict, 503: dict},
        examples=[
            OpenApiExample(
                "Recorded example",
                value={"start": "New York, NY", "finish": "Chicago, IL", "demo": True},
                request_only=True,
            )
        ],
    )
    def post(self, req):
        begin = time.perf_counter()
        st = stats()
        ser = Request(data=req.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        demo = v["demo"]
        if demo and (v["start"], v["finish"]) != ("New York, NY", "Chicago, IL"):
            raise Problem(
                "INVALID_INPUT", "Demo supports only New York, NY to Chicago, IL."
            )
        from django.db.models import Q

        version = Station.objects.exclude(source="synthetic").aggregate(
            n=Count("id"),
            updated=Max("updated"),
            mapped=Count(
                "id",
                filter=Q(
                    precision__in=["address", "verified", "directory"],
                    lat__isnull=False,
                    lon__isnull=False,
                ),
            ),
        )
        if demo:
            version["sample"] = Station.objects.filter(source="synthetic").aggregate(
                updated=Max("updated")
            )
        key = hashlib.sha256(
            json.dumps(
                [v, version, cfg.OFFSET, cfg.MPG, cfg.RANGE, cfg.OSRM],
                sort_keys=True,
                default=str,
            ).encode()
        ).hexdigest()
        t = (
            Trip.objects.filter(key=key, expires__gt=timezone.now())
            .defer("geometry")
            .first()
        )
        if t:
            return response(req, t, st, begin)
        st["cached"] = False
        a, b = [resolve(v[k], st) for k in ("start", "finish")]
        if (a["latitude"], a["longitude"]) == (b["latitude"], b["longitude"]):
            raise Problem("IDENTICAL_LOCATIONS", "Choose different locations.")
        if demo:
            b.update(latitude=41.8781, longitude=-87.6298)
        r = road(a, b, st, demo)
        distance = D(str(round(r["distance"] / MILE, 6)))
        if not distance:
            raise Problem("IDENTICAL_LOCATIONS", "Same road point.")
        pumps, details = match(r["geometry"]["coordinates"], distance, demo)
        fuel = v["initial_fuel_gallons"]
        try:
            stops, summary = optimize(distance, pumps, fuel, cfg.MPG, cfg.CAPACITY)
        except Infeasible as e:
            if not pumps or Station.objects.filter(precision="unresolved").exists():
                raise Problem(
                    "INSUFFICIENT_STATION_DATA",
                    f"{e} Import verified station coordinates.",
                    422,
                )
            raise Problem("NO_FEASIBLE_FUEL_PLAN", str(e), 422)
        for p in stops:
            p.update(details[p["station_id"], p["distance_from_start_miles"]])
        if "initial_price" in v:
            summary["estimated_consumption_cost"] = money(
                min(fuel, distance / cfg.MPG) * v["initial_price"]
                + D(summary["total_fuel_cost"])
            )
        seconds = round(r["duration"])
        result = {
            "success": True,
            "route": {
                "start": a,
                "finish": b,
                "distance_miles": float(distance),
                "duration_seconds": seconds,
                "duration_formatted": f"{seconds // 3600}h {seconds // 60 % 60:02}m",
            },
            "vehicle": {
                "max_range_miles": float(cfg.RANGE),
                "fuel_efficiency_mpg": float(cfg.MPG),
                "tank_capacity_gallons": float(cfg.CAPACITY),
                "initial_fuel_gallons": float(fuel),
            },
            "summary": summary,
            "fuel_stops": stops,
            "metadata": {
                "demo": demo,
                "routing_provider": "OSRM recording" if demo else "OSRM",
                "candidate_count": len(pumps),
                "total_stations": version["n"],
                "matched_stations": version["mapped"],
                "price_basis": "lowest listed price by OPIS ID"
                if not demo
                else "fictional sample",
                "coverage": "Directory matches only. Unmatched stations excluded."
                if not demo
                else "Sample",
                "initial_fuel_cost_included": False,
                "optimization_model": "Fixed route, station access and detours unverified",
            },
        }
        t = Trip.objects.create(
            key=key,
            result=result,
            geometry=r["geometry"],
            expires=timezone.now() + timedelta(seconds=cfg.TTL),
        )
        return response(req, t, st, begin)


class Detail(APIView):
    @extend_schema(responses=Result)
    def get(self, req, pk):
        begin = time.perf_counter()
        return response(req, stored(pk), stats(), begin)


class Geo(APIView):
    @extend_schema(responses=dict)
    def get(self, req, pk):
        t = stored(pk)
        return JsonResponse(
            {
                "type": "FeatureCollection",
                "features": [
                    {"type": "Feature", "geometry": t.geometry, "properties": {}}
                ]
                + [
                    {
                        "type": "Feature",
                        "geometry": {
                            "type": "Point",
                            "coordinates": [p["longitude"], p["latitude"]],
                        },
                        "properties": p,
                    }
                    for p in t.result["fuel_stops"]
                ],
            },
            content_type="application/geo+json",
        )


def home(req, pk=None):
    if pk:
        try:
            stored(pk)
        except Problem as e:
            return JsonResponse({"error": e.msg}, status=e.status)
    return render(
        req,
        "index.html",
        {"pk": pk or "", "capacity": cfg.CAPACITY, "range": cfg.RANGE, "mpg": cfg.MPG},
    )


def health(req, ready=False):
    if ready:
        try:
            with connection.cursor() as c:
                c.execute("SELECT 1")
        except DatabaseError:
            return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})
