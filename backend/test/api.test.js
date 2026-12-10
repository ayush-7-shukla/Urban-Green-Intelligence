/**
 * API tests. They run against a REAL database (the one in DATABASE_URL, or TEST_DATABASE_URL),
 * so load data first:  python load_to_db.py.   Run:  npm test
 *
 * The PATCH test changes one anomaly and puts it back afterwards.
 */
import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { loadConfig } from '../src/config.js';
import { createPool } from '../src/db.js';
import { createApp } from '../src/app.js';
import { toCsv } from '../src/http.js';

const env = { ...process.env, DATABASE_URL: process.env.TEST_DATABASE_URL || process.env.DATABASE_URL };
const config = { ...loadConfig(env), adminApiKey: 'test-key', cacheTtlMs: 0, rateLimitPerMin: 100000,
  corsOrigins: ['http://localhost:5173'] };
let pool; let server; let base; let cityId; let zoneId; let year;

const get = async (path, opts) => {
  const res = await fetch(base + path, opts);
  const type = res.headers.get('content-type') || '';
  return { status: res.status, headers: res.headers, body: type.includes('json') ? await res.json() : await res.text() };
};
const listen = (app) => new Promise((resolve) => { const s = app.listen(0, () => resolve(s)); });

before(async () => {
  assert.ok(config.databaseUrl, 'Set DATABASE_URL (or TEST_DATABASE_URL) to run the tests');
  pool = createPool(config);
  server = await listen(createApp({ pool, config }));
  base = `http://127.0.0.1:${server.address().port}/api`;
  const cities = await get('/cities');
  assert.ok(cities.body.data.length > 0, 'No city in the database: run load_to_db.py first');
  cityId = cities.body.data[0].city_id;
  year = cities.body.data[0].years.at(-1);
  zoneId = (await get(`/cities/${cityId}/zones?format=json&limit=1`)).body.data[0].zone_id;
});

after(async () => {
  await new Promise((r) => server.close(r));
  await pool.end();
});

// ------------------------------------------------------------------ basics
test('health reports database and PostGIS', async () => {
  const r = await get('/health');
  assert.equal(r.status, 200);
  assert.equal(r.body.database, 'up');
  assert.match(r.body.postgis, /^3\./);
});

test('index lists endpoints; unknown path is a JSON 404', async () => {
  assert.ok((await get('')).body.endpoints.length > 10);
  const r = await get('/nope');
  assert.equal(r.status, 404);
  assert.equal(r.body.error.code, 'not_found');
});

test('security headers present, x-powered-by hidden', async () => {
  const r = await get('/health');
  assert.equal(r.headers.get('x-powered-by'), null);
  assert.ok(r.headers.get('x-content-type-options'));
});

// ------------------------------------------------------------------ city-level
test('cities: has years, bbox and zone count', async () => {
  const c = (await get(`/cities/${cityId}`)).body.data;
  assert.ok(c.years.length >= 2);
  assert.equal(c.latest_year, c.years.at(-1));
  assert.equal(c.bbox.length, 4);
  assert.ok(c.zone_count > 0);
  assert.equal((await get('/cities/999999')).status, 404);
});

test('summary: yearly trend with numeric (not string) values', async () => {
  const { data } = (await get(`/cities/${cityId}/summary`)).body;
  assert.equal(data.length, (await get(`/cities/${cityId}`)).body.data.years.length);
  assert.equal(typeof data[0].avg_lst_c, 'number');
  assert.equal(typeof data[0].n_zones, 'number');
});

test('stats: ordered distribution values', async () => {
  const { data } = (await get(`/cities/${cityId}/stats?metrics=lst_mean_c`)).body;
  const s = data.lst_mean_c;
  assert.ok(s.min <= s.p10 && s.p10 <= s.p50 && s.p50 <= s.p90 && s.p90 <= s.max);
});

test('zones: valid GeoJSON FeatureCollection with latest year by default', async () => {
  const { body } = await get(`/cities/${cityId}/zones`);
  assert.equal(body.type, 'FeatureCollection');
  assert.equal(body.meta.year, year);
  assert.equal(body.meta.truncated, false);
  const f = body.features[0];
  assert.equal(f.type, 'Feature');
  assert.match(f.geometry.type, /Polygon/);
  assert.ok(f.properties.zone_code && 'risk_level' in f.properties);
});

test('zones: min_risk filter keeps only High and Very High', async () => {
  const { body } = await get(`/cities/${cityId}/zones?min_risk=High&format=json`);
  assert.ok(body.data.length > 0);
  assert.ok(body.data.every((z) => ['High', 'Very High'].includes(z.risk_level)));
});

test('zones: bbox filter returns a strict subset', async () => {
  const all = (await get(`/cities/${cityId}/zones?format=json`)).body.data.length;
  const c = (await get(`/cities/${cityId}`)).body.data.bbox;
  const midX = (c[0] + c[2]) / 2;
  const half = (await get(`/cities/${cityId}/zones?format=json&bbox=${c[0]},${c[1]},${midX},${c[3]}`)).body.data.length;
  assert.ok(half > 0 && half < all);
});

test('zones: limit truncates and says so', async () => {
  const { body } = await get(`/cities/${cityId}/zones?format=json&limit=5`);
  assert.equal(body.data.length, 5);
  assert.equal(body.meta.truncated, true);
});

test('zones: unavailable year -> 404 listing the available years', async () => {
  const r = await get(`/cities/${cityId}/zones?year=1999`);
  assert.equal(r.status, 404);
  assert.equal(r.body.error.code, 'year_not_available');
  assert.ok(r.body.error.available_years.includes(year));
});

test('environmental: selects only whitelisted fields; year=all spans years', async () => {
  const one = (await get(`/cities/${cityId}/environmental?fields=ndvi_mean&limit=3`)).body;
  assert.deepEqual(Object.keys(one.data[0]).sort(), ['ndvi_mean', 'year', 'zone_code', 'zone_id']);
  const all = (await get(`/cities/${cityId}/environmental?year=all&zone_id=${zoneId}&fields=lst_mean_c`)).body;
  assert.ok(new Set(all.data.map((r) => r.year)).size >= 2);
});

test('changes: default long-term pair with class counts; bad pair lists available pairs', async () => {
  const { body } = await get(`/cities/${cityId}/changes?limit=5`);
  assert.ok(body.meta.from < body.meta.to);
  assert.ok(body.meta.class_counts.length > 0);
  const bad = await get(`/cities/${cityId}/changes?from=2000&to=2001`);
  assert.equal(bad.status, 404);
  assert.ok(bad.body.error.available_pairs.length > 0);
});

test('changes: significant filter and geojson output', async () => {
  const { body } = await get(`/cities/${cityId}/changes?significant=true&format=geojson&limit=5`);
  assert.equal(body.type, 'FeatureCollection');
  assert.ok(body.features.every((f) => f.properties.is_significant === true && f.geometry));
});

test('heat-risk: class counts add up to the number of zones', async () => {
  const { data } = (await get(`/cities/${cityId}/heat-risk?top=3`)).body;
  const zones = (await get(`/cities/${cityId}`)).body.data.zone_count;
  assert.equal(data.observed_by_class.reduce((s, c) => s + c.zones, 0), zones);
  assert.equal(data.hottest_zones.length, 3);
  assert.ok(data.model);
});

test('recommendations: ranked from 1, limited, csv export', async () => {
  const { data } = (await get(`/cities/${cityId}/recommendations?limit=5`)).body;
  assert.deepEqual(data.map((r) => r.priority_rank), [1, 2, 3, 4, 5]);
  assert.ok(data[0].priority_score >= data[4].priority_score);
  const csv = await get(`/cities/${cityId}/recommendations?limit=5&format=csv`);
  assert.match(csv.headers.get('content-type'), /text\/csv/);
  assert.equal(csv.body.split('\r\n').length, 6);
});

test('regression results are served', async () => {
  const { data } = (await get(`/cities/${cityId}/regression`)).body;
  assert.ok(data.some((r) => r.method === 'land_cover_composition_ols'));
});

// ------------------------------------------------------------------ zones
test('zone detail and timeseries', async () => {
  const d = (await get(`/zones/${zoneId}`)).body.data;
  assert.equal(d.zone.zone_id, zoneId);
  assert.equal(d.year, year);
  assert.ok(d.current.ndvi_mean !== undefined);
  assert.match(d.geometry.type, /Polygon/);
  const ts = (await get(`/zones/${zoneId}/timeseries`)).body.data;
  assert.ok(ts.series.length >= 2);
  assert.ok(ts.year_on_year_changes.every((c) => c.to === c.from + 1));
  assert.equal((await get('/zones/99999999')).status, 404);
});

test('zones/locate: a click inside the study area finds its zone; outside gives 404', async () => {
  const z = (await get(`/zones/${zoneId}`)).body.data.zone;
  const hit = await get(`/zones/locate?lon=${z.lon}&lat=${z.lat}`);
  assert.equal(hit.status, 200);
  assert.equal(hit.body.data.zone.zone_id, zoneId);
  assert.equal((await get('/zones/locate?lon=0&lat=0')).status, 404);
  assert.equal((await get('/zones/locate?lon=abc&lat=1')).status, 400);
});

// ------------------------------------------------------------------ models
test('models/active: metrics and feature importance', async () => {
  const { data } = (await get('/models/active')).body;
  assert.ok(data.metrics.future_year_holdout.f1_macro > 0);
  assert.ok(data.feature_importance.length > 0);
  assert.ok((await get('/models')).body.data.some((m) => m.is_active));
});

// ------------------------------------------------------------------ validation + injection
test('bad parameters return 400 with a clear message, never 500', async () => {
  for (const q of ['year=abc', 'min_risk=Extreme', 'limit=-1', 'limit=999999', 'bbox=1,2,3', 'has_anomaly=maybe',
    'format=xml', 'year=2024&year=2025']) {
    const r = await get(`/cities/${cityId}/zones?${q}`);
    assert.equal(r.status, 400, `${q} should be 400, got ${r.status}`);
    assert.ok(r.body.error.message);
  }
  assert.equal((await get('/cities/abc')).status, 400);
  assert.equal((await get('/zones/1.5')).status, 400);
});

test('SQL injection attempts are rejected or harmless', async () => {
  const attacks = [
    `/cities/${cityId}/environmental?fields=${encodeURIComponent('ndvi_mean; DROP TABLE zones;--')}`,
    `/cities/${cityId}/environmental?fields=${encodeURIComponent('ndvi_mean,(SELECT version())')}`,
    `/cities/${cityId}/zones?min_risk=${encodeURIComponent("High' OR '1'='1")}`,
    `/cities/${cityId}/stats?metrics=${encodeURIComponent('lst_mean_c) FROM zones; --')}`,
    `/cities/${cityId}/anomalies?status=${encodeURIComponent("new' OR 1=1 --")}`,
    `/cities/${cityId}/zones?year=${encodeURIComponent('2025 OR 1=1')}`,
  ];
  for (const a of attacks) assert.equal((await get(a)).status, 400, a);
  assert.equal((await get(`/cities/${cityId}/zones?format=json&limit=1`)).status, 200);   // tables still there
});

test('toCsv neutralises spreadsheet formulas and quotes special characters', () => {
  const csv = toCsv([{ a: '=HYPERLINK("http://evil")', b: 'x,y', c: -5, d: null, e: 'say "hi"' }]);
  const row = csv.split('\r\n')[1];
  assert.ok(row.startsWith(`"'=HYPERLINK`));
  assert.ok(row.includes('"x,y"') && row.includes(',-5,') && row.includes('"say ""hi"""'));
});

// ------------------------------------------------------------------ anomalies + the only write
test('anomalies: list, filter, detail', async () => {
  const all = (await get(`/cities/${cityId}/anomalies?limit=1000`)).body.data;
  assert.ok(all.length > 0);
  const high = (await get(`/cities/${cityId}/anomalies?severity=High`)).body.data;
  assert.ok(high.every((a) => a.severity === 'High'));
  const one = (await get(`/anomalies/${all[0].anomaly_id}`)).body.data;
  assert.equal(one.anomaly_id, all[0].anomaly_id);
  assert.equal((await get('/anomalies/99999999')).status, 404);
});

test('PATCH anomaly: needs the key, validates input, then updates and restores', async () => {
  const target = (await get(`/cities/${cityId}/anomalies?limit=1`)).body.data[0];
  const url = `${base}/anomalies/${target.anomaly_id}`;
  const patch = (body, key) => fetch(url, { method: 'PATCH',
    headers: { 'content-type': 'application/json', ...(key ? { 'x-api-key': key } : {}) }, body: JSON.stringify(body) });

  assert.equal((await patch({ status: 'confirmed' })).status, 401);                       // no key
  assert.equal((await patch({ status: 'confirmed' }, 'wrong-key')).status, 401);          // wrong key
  assert.equal((await patch({ status: 'bogus' }, 'test-key')).status, 400);                // bad status
  assert.equal((await patch({ ndvi_change: 0 }, 'test-key')).status, 400);                 // field not editable
  assert.equal((await patch({}, 'test-key')).status, 400);                                 // nothing to do
  assert.equal((await patch({ reviewer_notes: 'x'.repeat(2001) }, 'test-key')).status, 400);
  const badJson = await fetch(url, { method: 'PATCH', headers: { 'content-type': 'application/json', 'x-api-key': 'test-key' }, body: '{nope' });
  assert.equal(badJson.status, 400);

  try {
    const ok = await patch({ status: 'under_review', reviewer_notes: 'checked by test' }, 'test-key');
    assert.equal(ok.status, 200);
    const body = await ok.json();
    assert.equal(body.data.status, 'under_review');
    assert.equal(body.data.reviewer_notes, 'checked by test');
    assert.equal((await get(`/anomalies/${target.anomaly_id}`)).body.data.status, 'under_review');
    assert.equal((await fetch(`${base}/anomalies/99999999`, { method: 'PATCH',
      headers: { 'content-type': 'application/json', 'x-api-key': 'test-key' }, body: '{"status":"new"}' })).status, 404);
  } finally {
    await patch({ status: target.status, reviewer_notes: target.reviewer_notes }, 'test-key');
  }
  assert.equal((await get(`/anomalies/${target.anomaly_id}`)).body.data.status, target.status);
});

test('PATCH is disabled when no ADMIN_API_KEY is configured', async () => {
  const app = createApp({ pool, config: { ...config, adminApiKey: '' } });
  const s = await listen(app);
  try {
    const r = await fetch(`http://127.0.0.1:${s.address().port}/api/anomalies/1`, { method: 'PATCH',
      headers: { 'content-type': 'application/json', 'x-api-key': '' }, body: '{"status":"new"}' });
    assert.equal(r.status, 503);
  } finally { await new Promise((res) => s.close(res)); }
});

// ------------------------------------------------------------------ platform behaviour
test('CORS: allowed origin gets headers, others do not', async () => {
  const ok = await fetch(`${base}/health`, { headers: { Origin: 'http://localhost:5173' } });
  assert.equal(ok.headers.get('access-control-allow-origin'), 'http://localhost:5173');
  const no = await fetch(`${base}/health`, { headers: { Origin: 'http://evil.example' } });
  assert.equal(no.headers.get('access-control-allow-origin'), null);
});

test('rate limiting returns 429 with a JSON error', async () => {
  const s = await listen(createApp({ pool, config: { ...config, rateLimitPerMin: 3 } }));
  try {
    const url = `http://127.0.0.1:${s.address().port}/api/cities`;
    const codes = [];
    for (let i = 0; i < 5; i += 1) codes.push((await fetch(url)).status);
    assert.deepEqual(codes, [200, 200, 200, 429, 429]);
    assert.equal((await (await fetch(url)).json()).error.code, 'rate_limited');
  } finally { await new Promise((res) => s.close(res)); }
});

test('database outage: health returns 503, data routes return a safe 500', async () => {
  const dead = createPool({ ...config, databaseUrl: 'postgresql://nobody:x@127.0.0.1:1/none' });
  const s = await listen(createApp({ pool: dead, config }));
  try {
    const b = `http://127.0.0.1:${s.address().port}/api`;
    assert.equal((await fetch(`${b}/health`)).status, 503);
    const r = await fetch(`${b}/cities`);
    assert.equal(r.status, 500);
    assert.equal((await r.json()).error.code, 'internal_error');       // no stack trace or connection details leaked
  } finally { await new Promise((res) => s.close(res)); await dead.end(); }
});
