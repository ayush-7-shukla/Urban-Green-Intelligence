import { useEffect, useMemo, useRef, useState } from 'react';
import L from 'leaflet';

const API = import.meta.env.VITE_API_URL || 'http://localhost:4000/api';
const GEE_GEOJSON_URL = '/data/fri_gee_points.geojson';

const RISK = { Low: '#2a9d8f', Medium: '#e9c46a', High: '#f4a261', 'Very High': '#d62828' };
const RAMPS = {
  ndvi_mean: ['#f7fcb9', '#addd8e', '#31a354', '#006837'],
  lst_mean_c: ['#ffffb2', '#fecc5c', '#fd8d3c', '#bd0026'],
  built_up_pct: ['#f7f7f7', '#cccccc', '#737373', '#252525']
};
const LAYERS = {
  risk: 'Heat risk',
  ndvi_mean: 'Greenery (NDVI)',
  lst_mean_c: 'Surface temperature (°C)',
  built_up_pct: 'Built-up (%)'
};
const REC = {
  new_plantation: 'Plant trees',
  restore_vegetation: 'Restore vegetation (check site)',
  shade_and_green_roofs: 'Shade / green roofs',
  protect_existing_green: 'Protect existing green'
};
const SEV = { High: '#c0392b', Medium: '#e67e22', Low: '#7f8c8d' };
const n = (v, d = 1) => (v == null || !Number.isFinite(Number(v)) ? '–' : Number(v).toFixed(d));

async function get(path) {
  const r = await fetch(API + path);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error?.message || r.statusText);
  return j;
}

function useApi(path) {
  const [s, set] = useState({ loading: !!path });
  useEffect(() => {
    if (!path) return undefined;
    let live = true;
    set((x) => ({ ...x, loading: true, error: null }));
    get(path)
      .then((d) => live && set({ data: d, loading: false }))
      .catch((e) => live && set({ error: e.message, loading: false }));
    return () => { live = false; };
  }, [path]);
  return s;
}

function colorer(fc, layer) {
  if (layer === 'risk') {
    const f = (p) => RISK[p.risk_level] || '#ccc';
    f.legend = Object.entries(RISK);
    return f;
  }

  const ramp = RAMPS[layer] || RAMPS.ndvi_mean;
  const v = (fc?.features || [])
    .map((x) => Number(x.properties[layer]))
    .filter((x) => Number.isFinite(x))
    .sort((a, b) => a - b);

  const lo = v[Math.floor(v.length * 0.05)] ?? 0;
  const hi = v[Math.floor(v.length * 0.95)] ?? 1;

  const f = (p) => {
    const value = Number(p[layer]);
    if (!Number.isFinite(value)) return '#ccc';
    const index = Math.floor(
      Math.min(0.999, Math.max(0, (value - lo) / (hi - lo || 1))) * 4
    );
    return ramp[index];
  };

  f.legend = ramp.map((c, i) => [`${n(lo + ((hi - lo) * i) / 4, 1)}`, c]);
  return f;
}

function MapView({ fc, layer, onPick, focus, showGeePoints }) {
  const el = useRef();
  const map = useRef();
  const gj = useRef();
  const geeLayer = useRef();
  const fitted = useRef(false);
  const color = useMemo(() => colorer(fc, layer), [fc, layer]);

  // Create the Leaflet map.
  useEffect(() => {
    map.current = L.map(el.current).setView([30.33, 78.05], 11);

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 18,
      attribution: '© OpenStreetMap'
    }).addTo(map.current);

    return () => {
      if (map.current) {
        map.current.remove();
        map.current = null;
      }
    };
  }, []);

  // Existing city-zone polygons from the API.
  useEffect(() => {
    if (!fc || !map.current) return;

    gj.current?.remove();

    gj.current = L.geoJSON(fc, {
      style: (f) => ({
        fillColor: color(f.properties),
        fillOpacity: 0.75,
        weight: f.properties.has_anomaly ? 2.5 : 0.3,
        color: f.properties.has_anomaly ? '#000' : '#666'
      }),
      onEachFeature: (f, l) => {
        const p = f.properties;
        l.bindTooltip(
          `${p.zone_code} · ${p.risk_level || '–'} · ${n(p.lst_mean_c)} °C · NDVI ${n(p.ndvi_mean, 2)}${p.has_anomaly ? ' · ⚠ alert' : ''}`
        );
        l.on('click', () => onPick(p.zone_id));
      }
    }).addTo(map.current);

    if (!fitted.current && gj.current.getBounds().isValid()) {
      map.current.fitBounds(gj.current.getBounds());
      fitted.current = true;
    }
  }, [fc, color]);

  // New layer: the uploaded Google Earth Engine CSV converted to GeoJSON.
  useEffect(() => {
    if (!map.current) return;

    if (!showGeePoints) {
      geeLayer.current?.remove();
      geeLayer.current = null;
      return undefined;
    }

    let cancelled = false;

    fetch(GEE_GEOJSON_URL)
      .then((response) => {
        if (!response.ok) {
          throw new Error(
            `Could not load ${GEE_GEOJSON_URL}. Check that the GeoJSON file is inside dashboard/public/data/.`
          );
        }
        return response.json();
      })
      .then((geojson) => {
        if (cancelled || !map.current) return;

        geeLayer.current?.remove();

        geeLayer.current = L.geoJSON(geojson, {
          pointToLayer: (feature, latlng) => {
            const temperature = Number(feature.properties?.lst_c);
            let fillColor = '#2ecc71';

            if (temperature >= 40) fillColor = '#d62828';
            else if (temperature >= 37) fillColor = '#f77f00';
            else if (temperature >= 34) fillColor = '#fcbf49';

            return L.circleMarker(latlng, {
              radius: 5,
              fillColor,
              color: '#222',
              weight: 0.7,
              opacity: 1,
              fillOpacity: 0.85
            });
          },
          onEachFeature: (feature, marker) => {
            const p = feature.properties || {};
            marker.bindPopup(`
              <div>
                <b>Google Earth Engine measurement</b><br/>
                Point ID: ${p.point_id ?? '–'}<br/>
                Land Surface Temperature: ${n(p.lst_c, 2)} °C<br/>
                NDVI: ${n(p.ndvi, 3)}
              </div>
            `);
          }
        }).addTo(map.current);
      })
      .catch((error) => {
        console.error('[GEE map layer]', error);
      });

    return () => {
      cancelled = true;
    };
  }, [showGeePoints]);

  useEffect(() => {
    if (focus && map.current) {
      map.current.flyTo([focus.lat, focus.lon], 14);
    }
  }, [focus]);

  return (
    <div className="mapwrap">
      <div id="map" ref={el} />
      <div className="legend">
        <b>{LAYERS[layer]}</b><br />
        {color.legend.map(([t, c]) => (
          <span key={t} style={{ marginRight: 6 }}>
            <i style={{ background: c }} /> {t}
          </span>
        ))}
        <br />
        <span style={{ outline: '2px solid #000' }}>&nbsp;&nbsp;</span> alert zone
        {showGeePoints && (
          <div style={{ marginTop: 8, borderTop: '1px solid #ccc', paddingTop: 6 }}>
            <b>GEE point temperature</b><br />
            <span>🟢 &lt; 34°C</span><br />
            <span>🟡 34–36.99°C</span><br />
            <span>🟠 37–39.99°C</span><br />
            <span>🔴 ≥ 40°C</span>
          </div>
        )}
      </div>
    </div>
  );
}

function Trend({ rows, k, label, color }) {
  const pts = rows.filter((r) => r[k] != null);
  if (pts.length < 2) return null;

  const vs = pts.map((r) => r[k]);
  const lo = Math.min(...vs);
  const hi = Math.max(...vs);
  const X = (i) => 30 + (i * 340) / (pts.length - 1);
  const Y = (v) => 70 - ((v - lo) / (hi - lo || 1)) * 55;

  return (
    <svg viewBox="0 0 380 100" width="100%" role="img" aria-label={label}>
      <text x="0" y="10" fontSize="11" fill="#59675f">{label}</text>
      <polyline
        fill="none"
        stroke={color}
        strokeWidth="2.5"
        points={pts.map((r, i) => `${X(i)},${Y(r[k])}`).join(' ')}
      />
      {pts.map((r, i) => (
        <g key={r.year}>
          <circle cx={X(i)} cy={Y(r[k])} r="3" fill={color} />
          <text x={X(i)} y="92" fontSize="10" textAnchor="middle" fill="#59675f">{r.year}</text>
          {(i === 0 || i === pts.length - 1) && (
            <text x={X(i)} y={Y(r[k]) - 6} fontSize="10" textAnchor="middle">
              {n(r[k], k === 'avg_ndvi' ? 2 : 1)}
            </text>
          )}
        </g>
      ))}
    </svg>
  );
}

const Delta = ({ a, b, unit = '', good }) => {
  const d = b - a;
  const bad = good === 'up' ? d < 0 : d > 0;
  return (
    <small className={bad ? 'up' : 'down'}>
      {d > 0 ? '▲' : '▼'} {n(Math.abs(d), 2)}{unit} since{' '}
    </small>
  );
};

function Overview({ cityId, year }) {
  const sum = useApi(`/cities/${cityId}/summary`);
  const hr = useApi(`/cities/${cityId}/heat-risk?year=${year}&top=0`);
  const rows = sum.data?.data || [];
  const a = rows[0];
  const b = rows.at(-1);
  const vh = hr.data?.data.observed_by_class?.find((c) => c.risk === 'Very High');

  if (!rows.length) return <p className="muted">Loading…</p>;

  return (
    <>
      <div className="kpis">
        <div className="kpi">
          <small>Avg surface temp ({b.year})</small>
          <b>{n(b.avg_lst_c)} °C</b>
          <Delta a={a.avg_lst_c} b={b.avg_lst_c} unit=" °C" />{a.year}
        </div>
        <div className="kpi">
          <small>Avg greenery NDVI ({b.year})</small>
          <b>{n(b.avg_ndvi, 2)}</b>
          <Delta a={a.avg_ndvi} b={b.avg_ndvi} good="up" />{a.year}
        </div>
        <div className="kpi">
          <small>Vegetated area</small>
          <b>{Math.round(b.vegetated_area_ha).toLocaleString()} ha</b>
          <Delta a={a.vegetated_area_ha} b={b.vegetated_area_ha} unit=" ha" good="up" />{a.year}
        </div>
        <div className="kpi">
          <small>Zones ≥ 40 °C</small>
          <b>{b.n_zones_lst_ge_40c}</b>
          <Delta a={a.n_zones_lst_ge_40c} b={b.n_zones_lst_ge_40c} />{a.year}
        </div>
      </div>
      <Trend rows={rows} k="avg_lst_c" label="Average surface temperature (°C)" color="#d62828" />
      <Trend rows={rows} k="avg_ndvi" label="Average greenery (NDVI)" color="#2e8b57" />
      {vh && (
        <p className="muted">
          Hottest class in {year}: {vh.zones} zones averaging {n(vh.avg_lst_c)} °C,
          NDVI {n(vh.avg_ndvi, 2)}, {n(vh.avg_built_up_pct, 0)}% built-up.
        </p>
      )}
      <p className="muted">
        Risk classes are relative to the rest of the city in the same year, so use the charts above to see change over time.
      </p>
    </>
  );
}

function Priorities({ cityId, year, pick }) {
  const q = useApi(`/cities/${cityId}/recommendations?year=${year}&limit=25`);

  return (
    <>
      <p className="muted">
        Best places to cool the city first.{' '}
        <a href={`${API}/cities/${cityId}/recommendations?year=${year}&limit=500&format=csv`}>Download CSV</a>
      </p>
      {q.data?.data.map((r) => (
        <div key={r.zone_id} className="row" onClick={() => pick(r.zone_id, r)}>
          <b>#{r.priority_rank}</b>
          <div style={{ flex: 1 }}>
            {r.zone_code} · {REC[r.rec_type]}
            <div className="bar">
              <i style={{ width: `${r.priority_score * 100}%`, background: '#1f4e3d' }} />
            </div>
          </div>
          <span className="muted">−{n(r.est_cooling_c)} °C?</span>
        </div>
      ))}
      <p className="muted">“−°C?” is an indicative estimate from observed patterns, not a guarantee.</p>
    </>
  );
}

function Alerts({ cityId, pick }) {
  const q = useApi(`/cities/${cityId}/anomalies?limit=60`);

  return (
    <>
      <p className="muted">
        Sudden green-cover loss. An alert shows vegetation disappeared, not why: verify on the ground.
      </p>
      {q.data?.data.map((a) => (
        <div key={a.anomaly_id} className="row" onClick={() => pick(a.zone_id, a)}>
          <span className="chip" style={{ background: SEV[a.severity] }}>{a.severity}</span>
          <div style={{ flex: 1 }}>
            {a.zone_code} · {a.year}
            <div className="muted">
              {n(a.area_lost_ha)} ha lost · {a.signature === 'vegetation_loss_with_built_up_gain'
                ? 'built-up increased too'
                : 'vegetation loss only'}
            </div>
          </div>
          <span className="muted">{a.status.replace('_', ' ')}</span>
        </div>
      ))}
      {q.data && !q.data.data.length && <p>No alerts.</p>}
    </>
  );
}

function ZoneCard({ id, year, onClose }) {
  const z = useApi(`/zones/${id}?year=${year}`);
  const t = useApi(`/zones/${id}/timeseries`);
  const d = z.data?.data;

  if (z.error) return <div className="err">{z.error}</div>;
  if (!d) return null;

  const c = d.current || {};
  const probs = [
    ['Low', c.prob_low],
    ['Medium', c.prob_medium],
    ['High', c.prob_high],
    ['Very High', c.prob_very_high]
  ];

  return (
    <div className="card">
      <h2>
        <span>Zone {d.zone.zone_code} · {d.year}</span>
        <button onClick={onClose} aria-label="Close">×</button>
      </h2>
      <span className="chip" style={{ background: RISK[c.risk_level] }}>
        {c.risk_level || '–'} heat risk
      </span>
      <p>
        Temp <b>{n(c.lst_mean_c)} °C</b> · NDVI <b>{n(c.ndvi_mean, 2)}</b> ·
        built-up <b>{n(c.built_up_pct, 0)}%</b> · open land <b>{n(c.open_land_pct, 0)}%</b> ·
        {Math.round(c.pop_density_per_km2 || 0).toLocaleString()} people/km² ·
        {Math.round(d.zone.elevation_m)} m
      </p>
      {c.prob_low != null && probs.map(([k, v]) => (
        <div key={k} className="row" style={{ cursor: 'default', padding: '2px 0' }}>
          <small style={{ width: 62 }}>{k}</small>
          <div className="bar"><i style={{ width: `${v * 100}%`, background: RISK[k] }} /></div>
          <small>{n(v * 100, 0)}%</small>
        </div>
      ))}
      {d.recommendation && (
        <p>
          <b>#{d.recommendation.priority_rank} · {REC[d.recommendation.rec_type]}</b><br />
          <span className="muted">{d.recommendation.rationale}</span>
        </p>
      )}
      {d.anomalies.map((a) => (
        <p key={a.anomaly_id} className="up">
          ⚠ {a.year}: {a.severity} green-cover loss alert ({a.status.replace('_', ' ')}).
        </p>
      ))}
      {t.data && (
        <>
          <Trend rows={t.data.data.series} k="ndvi_mean" label="Greenery (NDVI) over time" color="#2e8b57" />
          <Trend rows={t.data.data.series} k="lst_mean_c" label="Surface temperature (°C)" color="#d62828" />
        </>
      )}
    </div>
  );
}

export default function App() {
  const cities = useApi('/cities');
  const model = useApi('/models/active');
  const city = cities.data?.data[0];

  const [year, setYear] = useState();
  const [layer, setLayer] = useState('risk');
  const [hotOnly, setHotOnly] = useState(false);
  const [showGeePoints, setShowGeePoints] = useState(false);
  const [tab, setTab] = useState('overview');
  const [zoneId, setZoneId] = useState();
  const [focus, setFocus] = useState();

  const y = year ?? city?.latest_year ?? city?.years.at(-1);
  const zones = useApi(
    city && y
      ? `/cities/${city.city_id}/zones?year=${y}${hotOnly ? '&min_risk=High' : ''}`
      : null
  );

  const pick = (id, loc) => {
    setZoneId(id);
    if (loc?.lat) {
      setFocus({ lat: loc.lat, lon: loc.lon, t: Date.now() });
    }
  };

  if (cities.error) {
    return (
      <div className="err">
        <b>Cannot reach the API at {API}.</b><br />
        {cities.error}<br />
        Start it with <code>cd backend &amp;&amp; npm start</code> and check CORS_ORIGINS includes this page’s address.
      </div>
    );
  }

  if (!city) return <p style={{ padding: 20 }}>Loading…</p>;

  const mm = model.data?.data.metrics;

  return (
    <div className="app">
      <header>
        <h1>🌳 Urban Green Intelligence · {city.name}</h1>

        <label>
          Year{' '}
          <select value={y} onChange={(e) => setYear(+e.target.value)}>
            {city.years.map((v) => <option key={v}>{v}</option>)}
          </select>
        </label>

        <label>
          Map{' '}
          <select value={layer} onChange={(e) => setLayer(e.target.value)}>
            {Object.entries(LAYERS).map(([k, v]) => (
              <option key={k} value={k}>{v}</option>
            ))}
          </select>
        </label>

        <label>
          <input
            type="checkbox"
            checked={hotOnly}
            onChange={(e) => setHotOnly(e.target.checked)}
          />
          {' '}High &amp; Very High only
        </label>

        <label>
          <input
            type="checkbox"
            checked={showGeePoints}
            onChange={(e) => setShowGeePoints(e.target.checked)}
          />
          {' '}Show Real GEE Data (FRI)
        </label>
      </header>

      <div className="banner">
        {mm
          ? `Heat-risk model: ${model.data.data.model_name}, macro-F1 ${n(mm.future_year_holdout.f1_macro, 2)} on the unseen year ${mm.future_year_holdout.year}. `
          : ''}
        Surface temperature is a morning satellite reading.
        {showGeePoints ? ' FRI GEE point layer is enabled.' : ''}
        {zones.loading ? ' Loading map…' : ''}
        {zones.error ? ` ${zones.error}` : ''}
      </div>

      <main>
        <MapView
          fc={zones.data}
          layer={layer}
          onPick={pick}
          focus={focus}
          showGeePoints={showGeePoints}
        />

        <aside>
          {zoneId && <ZoneCard id={zoneId} year={y} onClose={() => setZoneId(null)} />}

          <div className="tabs">
            {[
              ['overview', 'Overview'],
              ['priorities', 'Where to plant'],
              ['alerts', 'Alerts']
            ].map(([k, v]) => (
              <button
                key={k}
                className={tab === k ? 'on' : ''}
                onClick={() => setTab(k)}
              >
                {v}
              </button>
            ))}
          </div>

          {tab === 'overview' && <Overview cityId={city.city_id} year={y} />}
          {tab === 'priorities' && <Priorities cityId={city.city_id} year={y} pick={pick} />}
          {tab === 'alerts' && <Alerts cityId={city.city_id} pick={pick} />}
        </aside>
      </main>
    </div>
  );
}
