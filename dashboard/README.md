# Dashboard (React + Leaflet)
```bash
cd dashboard && npm install && cp .env.example .env   # VITE_API_URL = your API address
npm run dev                                           # http://localhost:5173
```
Start the API first (`cd backend && npm start`); its `CORS_ORIGINS` must include `http://localhost:5173`.
Shows: heat-risk / NDVI / temperature / built-up map, year selector, trend KPIs, "where to plant" ranking (CSV download),
green-loss alerts, and a detail card for any zone you click. Not yet compiled or run by the author: run `npm run build` first.
