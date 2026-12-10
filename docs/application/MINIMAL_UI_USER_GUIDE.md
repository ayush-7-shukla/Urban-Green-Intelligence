# Minimal application user guide

## Start the local application

Start the FastAPI backend at `http://127.0.0.1:8001` and the Vite frontend at `http://127.0.0.1:5173`. The Vite development proxy forwards `/api` and `/health` to port 8001. The main maps use local polygon and observation data; the optional OpenStreetMap layer is user-triggered.

## Main navigation

- **Overview** shows the study regions, an archived heat-risk example, coverage, and a recent accepted FRI NDVI snapshot.
- **Heat Risk Forecast** is the primary feature. Choose a region, horizon, available target acquisition, and map layer. The method selector is under **Advanced options**. Select a mapped cell for its backend category and temperature; expand technical details for thresholds and forecast inputs.
- **Vegetation Monitoring** opens on NDVI. Choose one of the accepted Sentinel-2 dates and region; NDBI and NDWI remain available in the index selector. Select a cell to inspect its value and quality. Expand the distribution or scientific notes when needed.
- **Historical Trends** displays one prepared time series at a time. Choose region, variable, aggregation, and years. Missing periods are not interpolated. Expand observation support for the detailed table.
- **Research & Analytics** contains regression evaluation, heat-risk validation, AI Prediction Lab, and archived LST details.

## Reading heat-risk categories

Categories describe predicted Landsat land-surface temperature relative to shared historical seasonal P50/P90 thresholds. They are not air temperature or independently validated human health outcomes. “Low” is not a medical safety statement. Some seasonal references may be unavailable when historical support is insufficient; those cells remain `no_data`.

The archive is a historical validation demonstration, not a live forecast. Observed temperatures and errors appear only as clearly marked retrospective evaluation layers/details.
