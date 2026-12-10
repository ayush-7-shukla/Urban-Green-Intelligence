# Exploratory data analysis

All feature–target EDA below uses only the chronological training and validation partitions; the held-out test partition was excluded. This is descriptive analysis, not a model evaluation. Pearson and Spearman associations are descriptive; correlation does not establish causation. IQR fences are diagnostics only; no values were clipped or removed. Seasonal labels use the existing meteorological classification: winter=December–February, spring=March–May, summer=June–August, autumn=September–November.

Development records: 114,907; independent target acquisition times: 28. Target summary (°C): min 12.21, 1st percentile 14.66, median 23.08, mean 26.11, 99th percentile 45.50, max 48.81, standard deviation 8.83. Target distributions by region, year, month, season, and acquisition date are saved in `data/final/samples/`. The only full-cohort summer acquisition is in the held-out test; its target distribution was not used for feature exploration. Figures cover numerical predictor distributions, relationships, region/season target distributions, and spatial grid summaries under `reports/figures/eda/`. No scientific extreme was removed.

## IQR diagnostics (development rows only)

These counts flag observations outside the 1.5×IQR fences for investigation. They were not deleted, clipped or winsorized.

- `NDVI`: 2,133 rows outside diagnostic fences.
- `NDBI`: 11,322 rows outside diagnostic fences.
- `NDWI`: 512 rows outside diagnostic fences.
- `elevation_m`: 1,811 rows outside diagnostic fences.
- `previous_LST_Celsius`: 1,026 rows outside diagnostic fences.
- `LST_age_days`: 3,489 rows outside diagnostic fences.
- `satellite_index_age_days`: 6,037 rows outside diagnostic fences.
- `forecast_air_temperature`: 0 rows outside diagnostic fences.
- `forecast_solar_radiation`: 0 rows outside diagnostic fences.
- `forecast_precipitation`: 0 rows outside diagnostic fences.
- `forecast_cloud_cover`: 19,606 rows outside diagnostic fences.
- `lagged_7day_rainfall_mm`: 26,215 rows outside diagnostic fences.
- `forecast_horizon_hours`: 0 rows outside diagnostic fences.
- `weather_forecast_lead_hours`: 0 rows outside diagnostic fences.
- `target_LST_Celsius`: 0 rows outside diagnostic fences.
