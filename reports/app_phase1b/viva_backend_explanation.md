# Viva explanation — FastAPI backend

FastAPI was selected because it exposes Python data processing through HTTP and generates interactive API documentation from endpoint definitions. A REST API gives the frontend stable URLs for asking for project metadata, map values and historical summaries.

Archived forecasts are selected from the verified local Parquet table using region, model, horizon and exact timestamps. The server returns prediction values keyed by the permanent `grid_id`; GeoJSON is served separately so a map can reuse its geometry.

Saved models can replay an approved validation record using only its forecast-time predictors and the same F13 feature transformation as model development. The actual target is not sent to the model and is not returned by inference.

File-based Parquet/JSON/GeoJSON storage fits this local prototype and preserves the verified outputs. A later multi-user system could migrate these files into PostgreSQL with PostGIS spatial columns and indexed grid IDs.
