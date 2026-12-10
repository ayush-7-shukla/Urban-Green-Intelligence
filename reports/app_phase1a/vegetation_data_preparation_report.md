# Vegetation data preparation

- Accepted Sentinel-2 SR Harmonized rows: 891,926; annual Parquet files: 9; grid acquisitions through 2026-05-23 00:00:00+00:00; 476 unique observed dates.
- Inputs: nine quality-controlled historical annual partitions. Only `quality_pass=True`, cutoff-exclusive rows were copied into the application data; no new imagery was collected.
- Per-row indices and source/generation/pixel-quality metadata retained. Regional and acquisition summaries calculate means/medians from accepted grid observations; period averages weight acquisitions equally.
- Test-isolation cutoff is 2026-05-25T00:00:00+00:00 (exclusive UTC day from date-only split metadata). NDVI is not tree-cover percent; NDBI is not exact built-up area; NDWI is not direct soil moisture.
