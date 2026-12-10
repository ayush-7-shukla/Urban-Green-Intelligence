# Backend data integration

The backend starts ready using the 79-artifact application manifest. It serves 6 regions and 2,400 grid features (400 per region), 120,468 archived validation forecast rows across six methods and 522 observed combinations, 891,926 accepted Sentinel-2 observations, and 183,271 accepted historical Landsat observations. Four saved Phase 2 trained models are eligible for archived inference; two registered baselines are analytics-only. Cutoff is exclusive at 2026-05-25 UTC.

Geometry comes from the authoritative WGS84 GeoJSON. Forecast map rows and static geometry remain separate. Historical endpoints use prepared acquisition/month/year/season summaries. Regional/yearly vegetation maps load only the needed annual partitions and filter quality-passing records. Models use the trusted Phase 2 manifest and F13 transformation.
