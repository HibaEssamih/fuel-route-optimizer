# Local measurements

Python 3.12.16, Django 6.1.4, SQLite, five sample stations. Django test client, no network or map tiles. First two-stop recorded request 97.14 ms. Ten repeats with stored results had a 1.23 ms median and 2.09 ms maximum. These small samples do not establish production latency. Run python manage.py benchmark_routes in a fresh development database after importing samples. Check cached in the first result. The command also removes expired trip rows.

A separate live New York to Philadelphia request returned HTTP 200 and 94.42 miles with a full tank. Separate OSRM runs returned New York to Chicago in 2.97 s, New York to Los Angeles in 735 ms and Los Angeles to Dallas in 587 ms, one route call each. These are single observations with variable provider latency. The optional --live flag adds short, medium and long requests. Use only with a routing instance permitting benchmarks. Compare reported external calls, cached flags and timing. Supply real stations before measuring long routes.

Verified locally with 28 pytest tests and 86% coverage of routes, including 100% of optimizer.py. Chromium exercised the demo, linked popup and stored map. Docker, PostGIS, GitHub Actions and the Postman desktop client were not executed here. CI is configured to run tests against PostGIS.
