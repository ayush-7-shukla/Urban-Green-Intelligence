# Viva preparation — pipeline basics

- **Why a permanent grid?** It gives every source a stable spatial key so observations can be compared across dates. Boundary cells are retained consistently; `inside_fraction` records how much lies in the original region.
- **What is NDVI?** A normalized contrast between near-infrared and red reflectance used as a vegetation indicator. It is not a direct measure of plant health.
- **What does the SCL mask do?** Sentinel-2 classes 4, 5 and 6 retain vegetation, non-vegetated/bare surface and water. It reduces contamination, but can discard valid pixels and still miss some haze or thin clouds.
- **Why aggregate bands before indices?** B2/B3/B4/B8 are native 10 m, while B11 and SCL are 20 m. Averaging the 10 m reflectance to a shared 20 m EPSG:32644 grid aligns the inputs before calculating ratios.
- **Why use Landsat for LST?** It provides a consistent clear-sky daytime surface-temperature product. It is not air temperature or daily maximum temperature. The thermal signal has about 100 m native support even though the product is distributed on a 30 m grid.
- **Why preserve valid fraction?** A cell mean based on a small surviving patch can mislead. Dividing valid area by the full cell makes missing coverage visible.
- **Why no interpolated daily LST?** A made-up label is not an observed satellite temperature and would make model evaluation misleading.
- **How is weather model consistency handled?** Previous Runs provides fixed 24/48/72 h offsets but no exact run record. The pipeline uses the Single Runs archive with explicit ECMWF IFS HRES model and records the run initialization, estimated availability and valid time separately.
- **How is weather publication delay handled?** Open-Meteo does not expose exact archived-run publication times; global runs usually take 4–6 h after initialization. The pipeline uses a 6 h conservative bound. ERA5 history has a five-day update delay, so the previous-rain window is the latest complete seven days whose values would have been available by issue time; it ends five days before the issue.
- **Why do regional weather values repeat across many cells?** The pilot's six requested points all snap to one 0.25° ERA5 grid point. This is a regional weather estimate, not independent 100 m weather. The data are licensed CC BY 4.0 and are attributed to Open-Meteo.
- **How does satellite availability prevent leakage?** Satellite input rows must have acquisition and conservative source-availability times before issue. Product-generation metadata plus 24 h is used, because exact Earth Engine ingest availability is not exposed.
- **How is leakage prevented?** Every input source's estimated availability must be no later than the forecast issue time. Target LST is separate as the label; no future observed weather is used.
- **What does vegetation/LST association mean?** It is observational association, not proof that vegetation alone caused a temperature difference.
