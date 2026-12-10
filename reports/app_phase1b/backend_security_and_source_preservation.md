# Security and source preservation

The server binds to 127.0.0.1, restricts CORS to the two local Vite origins, and allows no arbitrary file paths. Model IDs and artifact paths are allowlisted by trusted manifests. APIs are read-only; model loading is lazy; no Earth Engine or network calls occur. JSON serialization removes non-finite values.

A byte-level SHA-256 audit compared all 79 app manifest artifacts, all source dataset manifest files, and saved Phase 2 model artifacts: **128/128 matched**. The locked test files were checked as bytes only; no test rows or targets were parsed or exposed. Machine result: `source_integrity_audit.json`.
