from unittest.mock import patch

import httpx
import pytest
from django.conf import settings
from django.core.cache import cache
from django.core.management import call_command
from django.utils import timezone

from routes.geo import inside
from routes.models import Station, Trip

pytestmark = pytest.mark.django_db
url = "/api/v1/routes/optimize/"
demo = {
    "start": "New York, NY",
    "finish": "Chicago, IL",
    "demo": True,
    "initial_fuel_gallons": 20,
}


@pytest.fixture(autouse=True)
def clean(settings):
    settings.CONTACT = ""
    cache.clear()


def post(c, **kw):
    return c.post(url, kw, content_type="application/json")


def load(**kw):
    call_command(
        "import_stations", file=str(settings.BASE_DIR / "data/sample.csv"), **kw
    )


def test_import():
    load(dry_run=True)
    assert not Station.objects.exists()
    load()
    load()
    assert Station.objects.count() == 5


def test_invalid(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text(
        "OPIS Truckstop ID,Truckstop Name,State,Retail Price\n1,X,OH,3.123\n1,X,OH,3.456\n2,Y,OH,-1\n"
    )
    call_command("import_stations", file=str(p))
    assert Station.objects.get().precision == "unresolved"


def test_recording(client):
    load()
    with patch("routes.providers.client.get", side_effect=AssertionError):
        r = post(client, **demo).json()
        assert r["summary"]["total_fuel_cost"] == "192.25"
        assert len(r["fuel_stops"]) == 2
        assert post(client, **demo).json()["metadata"]["cached"]
        assert client.get(r["map"]["url"]).status_code == 200
        assert len(client.get(r["map"]["geojson_url"]).json()["features"]) == 3
        Trip.objects.update(expires=timezone.now())
        assert client.get(r["map"]["url"]).status_code == 410


@pytest.mark.parametrize(
    "v",
    [
        {},
        {"start": "", "finish": "NY"},
        {"start": "Boston, MA", "finish": "Boston, MA"},
        {"start": "Springfield", "finish": "Dallas, TX"},
        {"start": {"latitude": 45.5, "longitude": -73.6}, "finish": "Dallas, TX"},
        {**demo, "initial_fuel_gallons": 51},
    ],
)
def test_invalid_requests(client, v):
    assert post(client, **v).status_code == 400


def test_missing(client):
    assert post(client, **demo).status_code == 422
    assert post(client, start="not-a-city", finish="Dallas, TX").status_code == 404


def test_boundary():
    assert inside(-74.006, 40.7128) and not inside(-99, 19)


def test_road(client):
    req = {
        "start": {"latitude": 40.7128, "longitude": -74.006},
        "finish": "Philadelphia, PA",
    }
    with patch("routes.providers.client.get") as get:
        get.return_value.json.return_value = {
            "routes": [
                {
                    "distance": 150000,
                    "duration": 5000,
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [[-74.006, 40.7128], [-75.16, 39.95]],
                    },
                }
            ]
        }
        assert post(client, **req).json()["metadata"]["routing_api_calls"] == 1
        assert post(client, **req).json()["metadata"]["routing_api_calls"] == 0
        assert get.call_count == 1
        assert post(client, **req, initial_fuel_gallons=4).status_code == 422
        assert get.call_count == 1
        cache.clear()
        get.side_effect = httpx.ReadTimeout("timeout")
        assert post(client, **req, initial_fuel_gallons=30).status_code == 504


def test_real_mode_excludes_samples(client):
    load()
    with patch("routes.providers.client.get") as get:
        from routes.providers import road

        get.return_value.json.return_value = {"routes": [road(None, None, {}, True)]}
        live = {**demo, "demo": False}
        assert post(client, **live).status_code == 422
        Station.objects.update(source="test fixtures")
        r = post(client, **live).json()
        assert r["summary"]["total_fuel_cost"] == "192.25"
        assert get.call_count == 1
        assert client.get("/api/v1/routes/" + r["route_id"] + "/").status_code == 200


def test_location_file(tmp_path):
    p = tmp_path / "data.csv"
    p.write_text("id,name,city,state,price\nA,Station,New York,NY,3.5\n")
    q = tmp_path / "loc.csv"
    q.write_text(
        "external_id,latitude,longitude,precision,source\nA,40.7128,-74.006,verified,reviewed\n"
    )
    call_command("import_stations", file=str(p), locations=str(q))
    assert Station.objects.get().precision == "verified"


def test_private_lookup(monkeypatch):
    monkeypatch.setenv("PRIVATE_NOMINATIM_URL", "https://local.invalid")
    Station.objects.create(
        name="Test",
        external_id="x",
        address="123 Test",
        state="NY",
        city="New York",
        price="3",
    )
    with patch("routes.management.commands.geocode_stations.httpx.Client") as http:
        http.return_value.__enter__.return_value.get.return_value.json.return_value = [
            {"lon": -74.006, "lat": 40.7128, "addresstype": "house"}
        ]
        call_command("geocode_stations", delay=0)
    assert Station.objects.get().precision == "review"


def test_status(client):
    for uri in ["/", "/api/v1/health/", "/api/v1/ready/", "/api/docs/"]:
        assert client.get(uri).status_code == 200


def test_benchmark():
    load()
    call_command("benchmark_routes")


def test_snapshot_import_precision_and_country(tmp_path):
    p = tmp_path / "prices.csv"
    p.write_text(
        "OPIS Truckstop ID,Truckstop Name,Address,City,State,Rack ID,Retail Price\n5,TA Test,Exit 1,Example,OH,40,3.98765432\n5,TA Test,Exit 1,Example,OH,40,3.12345678\n6,TA Test,Exit 1,Example,ON,50,1.500\n"
    )
    call_command("import_stations", file=str(p))
    assert str(Station.objects.get().price) == "3.12345678"


def test_ambiguous_points():
    from routes.management.commands.prepare_prices import choose, identity

    key = identity("Love's Travel Stop", "New York", "NY")
    assert key == identity("LOVES TRAVEL STOP #123", "NEW YORK   ", "NY")
    assert choose(key, {"lv": {key: [(-74, 40), (-74.5, 40)]}}) is None
    assert choose(key, {"lv": {key: [(-74, 40)]}}) == ((-74, 40), "lv")


def test_directories(tmp_path):
    p = tmp_path / "prices.csv"
    p.write_text(
        "id,name,city,state,price\n1,LOVES TRAVEL STOP #123,New York,NY,3.12345678\n"
    )
    with patch("routes.management.commands.prepare_prices.httpx.get") as http:
        http.return_value.json.side_effect = [
            {"features": []},
            {
                "features": [
                    {
                        "properties": {"City": "New York", "State_Code": "NY"},
                        "geometry": {"coordinates": [-74.006, 40.7128]},
                    }
                ]
            },
        ]
        call_command(
            "prepare_prices", file=str(p), output=str(tmp_path / "locations.csv")
        )
        assert Station.objects.get().precision == "directory"
