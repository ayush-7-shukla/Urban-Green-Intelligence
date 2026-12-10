# Frontend and local API performance report

Measurements are from five sequential requests over loopback to the current backend at 127.0.0.1:8001 after startup. Values show median and maximum of five observed round trips; these are workstation checks, not production benchmarks.

| Endpoint | Response | Median | Maximum |
|---|---:|---:|---:|
| Readiness | 383 bytes | 9.2 ms | 30.7 ms |
| Project summary | 4,235 bytes | 20.6 ms | 25.7 ms |
| Region GeoJSON | 2,500 bytes | 5.8 ms | 39.1 ms |
| One 400-cell grid GeoJSON | 246,392 bytes | 19.0 ms | 36.6 ms |
| 400-cell forecast map | 102,172 bytes | 89.7 ms | 135.6 ms |
| 400-cell vegetation map | 64,554 bytes | 57.0 ms | 101.9 ms |
| Monthly historical summary | 16,513 bytes | 42.3 ms | 45.7 ms |
| Model comparison | 5,008 bytes | 6.0 ms | 20.6 ms |

Production build completed in 5.72 seconds for Vite in the final run; the complete command also performs strict TypeScript checking. Generated JavaScript totals 1,058,216 bytes raw and CSS 59,193 bytes. The largest asynchronous chunk is Recharts at 466,702 bytes raw (130.59 kB gzip); main JavaScript is 362,792 bytes raw (114.85 kB gzip), map chunk 158,114 bytes (46.96 kB gzip). Vite emitted no oversized chunk warning; no further bundle splitting was necessary for this local evaluation prototype.

The map canvas avoids thousands of individual DOM polygon nodes. Query caching avoids re-fetching stable geometry when forecast filters change. No performance claim is made beyond these measured local requests and production bundle outputs.
