# FuelRoute

Plan fuel purchases on a fixed US driving route. Django 6.1.4, Django REST Framework, PostgreSQL/PostGIS or local SQLite, Leaflet and OSRM.

**Private assessment build** — This archive includes the supplied price snapshot and a local directory of matched points under data/raw. Keep these two files private. Git and Docker build contexts exclude them. Compose mounts them for the initial import. For a clean GitHub checkout the reviewer places the original fuel-prices-for-be-assessment.csv in data/raw before startup. The first run then downloads two public directories to reconstruct locations.csv. Remote directories may change. For the exact run, share the coordinate file privately if authorized.

**Coverage** — 8,151 rows, 620 Canadian rows excluded, 905 redundant US records consolidated, 6,626 distinct US IDs. The snapshot lacks coordinates. 656 stations matched one-to-one by normalized brand, city and state across the supplied file and the corresponding external directory. The other 5,970 are excluded from optimization. These matches are inferred, not field verified. The cost is minimized only over eligible matches on the selected route. No missing price is estimated.

## Start with Docker Compose

Install Docker Desktop. From this folder copy .env.example to .env (PowerShell uses Copy-Item). The supplied defaults bind the app to localhost and are for local demonstrations only.

~~~sh
cp .env.example .env
docker compose up --build
~~~

Open [the planner](http://localhost:8000) and click **Optimize route** for New York to Chicago. The second button requests a live New York to Los Angeles route. Both use the supplied prices. The basemap is local and includes simplified US Census 2024 primary roads (https://www2.census.gov/geo/tiger/TIGER2024/PRIMARYROADS/tl_2024_us_primaryroads.zip), boundaries and GeoNames cities. Live route calculation still needs internet. The route line and markers are rendered locally. See [Swagger](http://localhost:8000/api/docs/) and [readiness](http://localhost:8000/api/v1/ready/). Stop with docker compose down. The named volume retains your imports.

## Alternative local setup

Use a clean Python 3.12 environment. With POSTGRES_HOST unset, Django defaults to SQLite. Local commands read process environment variables directly. Compose reads .env.

~~~sh
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS or Linux instead
# source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py load_prices
python manage.py runserver
~~~

## Load the employer data

Keep the original in data/raw/fuel-prices-for-be-assessment.csv. This directory is ignored by Git and mounted read-only in Docker. Prefix management commands with docker compose exec web when running containers.

~~~sh
python manage.py import_stations --file data/raw/fuel-prices-for-be-assessment.csv --dry-run
python manage.py load_prices
~~~

Check that one row represents one station and one relevant product, priced in USD per US gallon. Confirm units, product and duplicate semantics before loading. The importer accepts UTF-8 BOM or Windows-1252, comma, semicolon or tab delimiters. It normalizes case, spaces and punctuation. Expected columns include OPIS Truckstop ID or external_id, Truckstop Name or name, Address, City, State (two letters), Retail Price or price, and optionally latitude and longitude. A stable hash of the station identity substitutes for missing IDs. Duplicates use the lowest valid price per identifier in this file. Prices support up to eight decimal places. Invalid rows print their line numbers. Verify the dry run before importing. Default upsert retains stations absent from the file. The optional --replace flag clears all stations including the demo in a transaction. Use it only for a complete replacement and reload data/sample.csv afterward.

### When there are no coordinates

Unresolved rows cannot support a route. City centers are never treated as stations. For verified coordinates, create data/raw/locations.csv using this header and one row per exact ID.

~~~csv
external_id,latitude,longitude,precision,source
~~~

~~~sh
python manage.py import_stations --file data/raw/fuel-prices-for-be-assessment.csv --locations data/raw/locations.csv
~~~

Pass the coordinate file again on price refresh. The application accepts verified, address and directory precision. Direct CSV coordinates default to address. Mark approximate coordinates as city to exclude them. Validate road access and ID matches independently. Never publish the raw file without authorization.

With a private Nominatim instance, set PRIVATE_NOMINATIM_URL and run python manage.py geocode_stations --limit 100. This optional command sends unresolved addresses to that instance. Unique building-level matches are saved with precision review. Inspect them with the command below and copy accepted coordinates to locations.csv with precision verified. Ambiguous rows remain unresolved and may require manual correction. Reruns skip staged matches. No bulk public lookup occurs.

~~~sh
python manage.py shell -c "from routes.models import Station; print(list(Station.objects.filter(precision='review').values('external_id','name','address','lat','lon')))"
~~~

## Rebuilding matches

The included locations.csv avoids directory calls during startup. To rebuild it deliberately run python manage.py prepare_prices with the original file present. This uses [TravelCenters](https://www.arcgis.com/home/item.html?id=0f9d2e4563d6440b8408f390e8f7e508) and [Love’s](https://www.arcgis.com/home/item.html?id=b1265dc7e0a847898e2220f66d79bba2) ArcGIS public directory points. Codes tc and lv identify these sources. No employer rows are uploaded. Back up any manual changes to locations.csv first. An ambiguous city/brand pair is skipped. Manually checked corrections can be added by OPIS ID to the private locations.csv before running load_prices. Review matches before navigation. Snapshot duplicate prices lack timestamps. We select the lowest listed figure per US ID, an optimistic choice rather than an assertion about current prices.

## API

For the assessment use POST /api/v1/routes/optimize/ with the following body.

~~~json
{"start":"New York, NY","finish":"Los Angeles, CA"}
~~~

A live OSRM run returned 2,794.20 miles, 44 candidate points, 7 purchases, 229.42 gallons purchased and $777.70 spent. Route geometry and candidate sets can change. For a shorter example New York to Chicago returned one purchase of $99.85 at TA Youngstown. Initial fuel is prepaid in both examples.


~~~sh
curl -X POST http://localhost:8000/api/v1/routes/optimize/ -H 'Content-Type: application/json' -d '{"start":"New York, NY","finish":"Philadelphia, PA"}'
~~~

For a reproducible two-stop example POST this JSON to the same endpoint.

~~~json
{"start":"New York, NY","finish":"Chicago, IL","initial_fuel_gallons":20,"demo":true}
~~~

Verified summary for the recording

~~~json
{"total_distance_miles":790.509052,"total_fuel_consumed_gallons":79.0509052,"total_fuel_purchased_gallons":59.0509052,"remaining_fuel_gallons":0.0,"total_refueling_stops":2,"total_fuel_cost":"192.25","currency":"USD"}
~~~

Use map.url in a browser. GET /api/v1/routes/{uuid}/ returns saved results and GET /api/v1/routes/{uuid}/geojson/ returns a FeatureCollection. Links expire after 24 hours by default. UUID links grant access to anyone holding them. Keep links private. Schedule regular deletion of expired rows with the following maintenance command.

~~~sh
python manage.py shell -c "from routes.models import Trip; from django.utils import timezone; Trip.objects.filter(expires__lt=timezone.now()).delete()"
~~~

Both endpoints of a trip accept a city and state abbreviation or an object like {"latitude":40.7128,"longitude":-74.006}. Coordinates are checked against simplified Census state boundaries including DC. Near-border and coastal precision is limited. Names cover a local subset of US cities. GEOCODER_CONTACT optionally enables public Nominatim for individual uncached lookups. Use only for light manual single-process demos under the [usage policy](https://operations.osmfoundation.org/policies/nominatim/). Leave disabled for multiple workers. No autocomplete. Addresses are sent externally when enabled. The selected routing service receives endpoint coordinates. The default [OSRM demo](https://github.com/Project-OSRM/osrm-backend/wiki/Demo-server) is best effort. Respect rate limits, avoid load tests and configure ROUTING_BASE_URL for your own OSRM server in production. No paid key required. Expect up to two geocoder requests and one route call on a new request. No per-station network calls.

Default departure is a prepaid 50-gallon tank. total_fuel_cost includes purchases at stops only. Pass initial_price in USD per gallon to add estimated_consumption_cost including the initial fuel actually consumed. Zero starting fuel requires a station at mile zero. Covered short routes can cost zero in new purchases. Errors use error.code and error.message. HTTP 422 indicates unavailable coverage or an infeasible plan. See the API schema for request fields.

## Verification

~~~sh
pytest -q --cov=routes
ruff check
ruff format --check
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py spectacular --validate --fail-on-warn --file schema.yml
python manage.py benchmark_routes
~~~

Import both JSON files from postman and select Local. Run folders 01–03 in order. Folder 04 calls live OSRM. Folder 05 requires real station coverage. Folder 06 exercises errors. Use the returned map URL in a browser. See [demo notes](docs/demo.md), [algorithm](docs/algorithm.md), [architecture](docs/architecture.md), [limits](docs/assumptions.md) and [measurements](docs/performance.md).

## Sources

City extract via geonamescache 3.0.2 from [GeoNames](https://www.geonames.org/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), filtered to US names, state codes and coordinates. Simplified [US Census 2023 state boundaries](https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_state_500k.zip). Recorded geometry and map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL, via OSRM. Leaflet 1.9.4 distributed with static/leaflet-LICENSE. Sample station labels and prices are invented for testing.
