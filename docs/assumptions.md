# Scope and limitations

The optimization applies to stations projected onto one route. Proximity cannot establish accessibility across divided highways or interchanges. Detour mileage is excluded. The general driving profile does not validate truck restrictions, traffic, driver hours or safe fuel reserve. Input endpoints are US locations. The road between them might leave the country. Real navigation requires validated access roads and routing restrictions.

The default tank is full and prepaid because no origin price is supplied. Price comparisons assume one fuel grade. Coordinates and price freshness depend on the source. Private geocoding matches require review. A missing row can change the optimum or prevent a feasible result. Do not substitute sample prices.

For public deployment use TLS, unique secrets, restricted hosts, a production routing provider, rate limits shared across workers, access controls and scheduled data cleanup. Public geocoding is off by default. Cache and throttling are process-local except stored trips. The local basemap has no tile requests. Swagger may fetch external documentation assets.
