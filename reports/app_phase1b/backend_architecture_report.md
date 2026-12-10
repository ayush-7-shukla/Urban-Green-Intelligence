# Backend architecture

FastAPI application: `backend/app/main.py`. `config.py` resolves paths from the package root; lifespan initializes a read-only `DataStore`, validates essential manifest/schema metadata and exposes readiness. Routers separate health, project/region, geometry, forecasts, vegetation, historical summaries, model analytics and archived inference. `store.py` centralizes allowlisted local artifact access, bounded caches and lazy Parquet reads. Forecast filtering/calculations live in a service module; serialization and strict UTC parsing live in utilities.

Immutable GeoJSON is returned independently from forecast and vegetation map values. Clients join by stable `grid_id`. Model artifacts load lazily on first approved archived replay. There is no database, outbound API, Earth Engine initialization, training route, or source write route.
