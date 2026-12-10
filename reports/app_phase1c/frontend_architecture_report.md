# Frontend architecture report

## Runtime and packages

Node 24.14.1 and npm 11.11.0. Resolved packages in `package-lock.json`: React/React DOM 19.3.1, React Router DOM 7.18.7, TanStack Query 5.108.7, Vite 8.4.2, TypeScript 7.0.2, Tailwind CSS 4.3.5, Leaflet 1.9.4, React Leaflet 5.0.0, Recharts 3.11.3 and Lucide React 1.89.0. Vitest 5.1.2 with jsdom and Testing Library run unit tests. Biome 2.6.10 performs the configured source lint.

## Structure

- `src/app`: router, shared providers and application root.
- `src/api`: one typed request client and endpoint methods.
- `src/components/layout`: persistent sidebar, responsive navigation and readiness header.
- `src/components/maps`: offline Leaflet geometry/value layers and grid details drawer.
- `src/components/charts`: shared charts and legends.
- `src/components/common`: page cards, filters and loading/error/empty states.
- `src/pages`: six route components and a not-found route.
- `src/types`, `src/utils`, `src/styles`: API types, data/format/color helpers and responsive design system.

Vite proxies `/api` and `/health` to `127.0.0.1:8001` for this workstation. This preserves same-origin requests. Production uses `VITE_API_BASE_URL` and a separately configured local API origin. No credentials are needed or embedded.

## Data flow

TanStack Query keys each request by its selection, cancels stale requests, caches immutable geometry separately, retries only once for transient GET failures, and does not retry inference POST. The React Leaflet canvas renderer draws cell polygons. Geometry and values arrive separately and join by authoritative `grid_id`; values are never associated by array order. Recharts receives the returned summary/metric arrays. Exports serialize the currently selected API-backed data.

## Offline behavior

Local geometry and science layers render without tiles. The map begins in an offline basemap state. A user can explicitly enable optional OpenStreetMap tiles; no API key or paid tile provider is required.
