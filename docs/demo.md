# Loom walkthrough for Hiba

Before recording, import both Postman files, select Local and open routes/optimizer.py, routes/geo.py and tests/test_optimizer.py. Run pytest -q --cov=routes. Confirm the source data. Once the employer CSV is ready, prioritize a verified live multi-stop request from folder 05. Never describe the sample as the supplied dataset.

## 0:00–0:30

Hi, I’m Hiba Essamih. FuelRoute takes two US locations and determines where to buy fuel along a driving route. The vehicle gets ten miles per gallon and has a 500-mile range, so its tank holds 50 gallons.

## 0:30–1:30

Send the live short trip in folder 04. Show route, summary and metadata. Explain the difference between consumption and purchases. The starting tank is prepaid, so this trip consumes fuel even though no new purchase is necessary.

Send Cross country in folder 05 with demo omitted. I imported 8,151 price rows. After removing Canadian records and merging duplicate US station IDs I had 6,626 stations. The CSV lacked coordinates, so I matched 656 to directory locations by brand, city and state. The optimizer can only compare these matched stations. Show the actual numbers on screen. A previous live New York to Los Angeles response included 7 stops and $777.70 in purchases. Then show the metadata counters. Repeat the same request for the cache demonstration.

## 1:30–2:10

Open map.url in a browser. Click a stop and show arrival fuel, gallons purchased, price and remaining range. The route is saved, so viewing this page does not recalculate it. Repeat the Postman request and show cached and the external counters.

## 2:10–3:15

Open optimize. I look ahead to the first lower price. If that station is reachable, I buy only enough to get there. Otherwise I fill up, unless the destination is closer. I subtract what is already in the tank. The backwards stack finds cheaper stations in linear time after sorting.

## 3:15–4:05

Open match. The importer prepares stations before requests arrive. PostGIS narrows candidates to a corridor. I project each candidate onto the route to measure road progress. The result assumes access from the route. A production truck planner would check ramps, detours and vehicle restrictions.

## 4:05–4:45

Show the test output and independent oracle. In addition to fixed examples I compared the optimizer with an exhaustive fuel-state solver on 500 small scenarios. Finish with a validation example in folder 06. Show the README and setup instructions.

## Likely questions

- Why no calls per station? The complete route geometry supports local matching.
- What invalidates a plan? The importer changes the dataset timestamp used in the request key.
- What if the next gap is 501 miles? Return HTTP 422 if no eligible station bridges it.
- Why use Decimal? Financial amounts need explicit cent rounding.
- What changes with detours? Both feasibility and cost can change, so use a road graph with fuel state.
