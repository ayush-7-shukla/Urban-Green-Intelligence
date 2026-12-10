# Backend performance report

Measurements were made on the local Windows Python 3.12 CPU environment using the real packaged artifacts and six TestClient calls per endpoint. First call is reported as cold; warm is the median of the next five. They are local in-process measurements, not network SLA claims.

Startup including FastAPI lifespan: **156.5 ms**. Memory was not measured; no profiling package was installed.

| Operation | Cold ms | Warm median ms | Warm max ms | Response bytes |
|---|---:|---:|---:|---:|
| health | 6.77 | 5.04 | 8.11 | 198 |
| project summary | 6.84 | 5.76 | 8.35 | 4,235 |
| geometry 400 cells | 22.57 | 22.00 | 27.78 | 246,392 |
| forecast availability | 12.01 | 10.01 | 11.52 | 2,189 |
| forecast map 400 | 68.20 | 44.77 | 141.76 | 102,172 |
| forecast summary 400 | 25.99 | 19.81 | 23.63 | 1,235 |
| vegetation map | 48.82 | 27.32 | 31.42 | 64,554 |
| historical yearly | 18.03 | 11.49 | 13.17 | 2,513 |
| model comparison | 11.30 | 9.56 | 10.42 | 5,008 |
| inference ridge | 5430.38 | 17.53 | 26.43 | 492 |

Inference cold time includes Python ML module import and model load; warm times reuse the process-local model cache. Full geometry endpoint size is measured separately through the 400-cell region subset.
