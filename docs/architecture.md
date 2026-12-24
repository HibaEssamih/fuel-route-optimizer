# Request flow

~~~mermaid
flowchart TD
 A[POST optimize] --> B{Valid saved trip?}
 B -->|Yes| C[JSON and map URL]
 B -->|No| D[Local cities or coordinates]
 D --> E{Route geometry cached?}
 E -->|No| F[OSRM driving route]
 F --> G[Station selection]
 E -->|Yes| G
 H[CSV import] --> I[Station database]
 I --> G
 G --> J[Fuel optimizer]
 J --> K[Save trip and geometry]
 K --> C
~~~

The PostGIS migration creates a GiST expression index on the geography built from lon and lat. ST_DWithin uses the same expression. SQLite scans eligible rows for portability. Both paths index road segments with Shapely STRtree. Nearby segments use a local longitude correction for point projection. WGS84 cumulative segment lengths are scaled to OSRM road distance. Progress clusters separated by more than twice the corridor radius allow repeated passes. The default corridor extends one mile either side.

Each trip stores a JSON response and separate geometry so cache hits can defer the large column. Keys depend on validated inputs, station count and update timestamp, provider and vehicle configuration. Updating prices through the importer refreshes recommendations without evicting the one-hour process-local geometry cache. Saved links remain historical snapshots. GET requests do not call OSRM.
