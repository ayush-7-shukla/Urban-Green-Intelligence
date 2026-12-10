/** Request validation, response helpers and error handling shared by all routes. */

export class HttpError extends Error {
  constructor(status, code, message, extra = {}) {
    super(message);
    this.status = status;
    this.code = code;
    this.extra = extra;
  }
}

/** Express 4 does not catch rejected promises; Express 5 does. This wrapper makes both behave. */
export const ah = (fn) => (req, res, next) => Promise.resolve(fn(req, res, next)).catch(next);

const bad = (msg) => new HttpError(400, 'invalid_parameter', msg);

function raw1(v, name) {
  if (Array.isArray(v) || (v && typeof v === 'object')) throw bad(`${name} must be given once, as a single value`);
  return v;
}

export function intParam(v, name, { min = -Infinity, max = Infinity, def, required = false } = {}) {
  v = raw1(v, name);
  if (v === undefined || v === '') {
    if (required) throw bad(`${name} is required`);
    return def;
  }
  if (!/^-?\d+$/.test(String(v))) throw bad(`${name} must be an integer`);
  const n = Number(v);
  if (n < min || n > max) throw bad(`${name} must be between ${min} and ${max}`);
  return n;
}

export function floatParam(v, name, { min = -Infinity, max = Infinity, required = false } = {}) {
  v = raw1(v, name);
  if (v === undefined || v === '') {
    if (required) throw bad(`${name} is required`);
    return undefined;
  }
  const n = Number(v);
  if (!Number.isFinite(n) || String(v).trim() === '') throw bad(`${name} must be a number`);
  if (n < min || n > max) throw bad(`${name} must be between ${min} and ${max}`);
  return n;
}

export function enumParam(v, name, allowed, def) {
  v = raw1(v, name);
  if (v === undefined || v === '') return def;
  const hit = allowed.find((a) => a.toLowerCase() === String(v).toLowerCase());
  if (!hit) throw bad(`${name} must be one of: ${allowed.join(', ')}`);
  return hit;                                   // return the canonical spelling, never the raw input
}

export function boolParam(v, name, def) {
  v = raw1(v, name);
  if (v === undefined || v === '') return def;
  if (['true', '1'].includes(String(v).toLowerCase())) return true;
  if (['false', '0'].includes(String(v).toLowerCase())) return false;
  throw bad(`${name} must be true or false`);
}

/** "minLon,minLat,maxLon,maxLat" -> [numbers] */
export function bboxParam(v, name = 'bbox') {
  v = raw1(v, name);
  if (v === undefined || v === '') return undefined;
  const p = String(v).split(',').map((s) => Number(s));
  if (p.length !== 4 || p.some((n) => !Number.isFinite(n))) throw bad(`${name} must be minLon,minLat,maxLon,maxLat`);
  const [x0, y0, x1, y1] = p;
  if (x0 >= x1 || y0 >= y1) throw bad(`${name}: min must be smaller than max`);
  if (x0 < -180 || x1 > 180 || y0 < -90 || y1 > 90) throw bad(`${name} is outside valid longitude/latitude range`);
  return p;
}

/** "a,b,c" -> ['a','b','c'], every item must be in the allowed list (guards against SQL injection by construction). */
export function listParam(v, name, allowed, def) {
  v = raw1(v, name);
  if (v === undefined || v === '') return def;
  const items = [...new Set(String(v).split(',').map((s) => s.trim()).filter(Boolean))];
  const unknown = items.filter((i) => !allowed.includes(i));
  if (unknown.length) throw bad(`${name}: unknown value(s) ${unknown.join(', ')}. Allowed: ${allowed.join(', ')}`);
  if (!items.length) return def;
  return items;
}

export const idParam = (v, name) => intParam(v, name, { min: 1, max: 2_147_483_647, required: true });

// ------------------------------------------------------------------ output
export function toCsv(rows) {
  if (!rows.length) return '';
  const cols = Object.keys(rows[0]);
  const cell = (v) => {
    if (v === null || v === undefined) return '';
    if (v instanceof Date) v = v.toISOString();
    else if (typeof v === 'object') v = JSON.stringify(v);
    let s = String(v);
    // CSV/formula injection: a text cell starting with = + - @ would run as a formula in Excel
    if (typeof v === 'string' && /^[=+\-@\t\r]/.test(s)) s = `'${s}`;
    return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return [cols.join(','), ...rows.map((r) => cols.map((c) => cell(r[c])).join(','))].join('\r\n');
}

/** json (default) or csv for flat row sets. */
export function sendRows(res, rows, { format = 'json', filename = 'data', meta = {} } = {}) {
  if (format === 'csv') {
    res.type('text/csv').set('Content-Disposition', `attachment; filename="${filename}.csv"`);
    return res.send(toCsv(rows));
  }
  return res.json({ data: rows, meta: { count: rows.length, ...meta } });
}

/** Rows containing a `geometry` object -> GeoJSON FeatureCollection. */
export function sendGeoJSON(res, rows, { idField, meta = {} } = {}) {
  const features = rows.map(({ geometry, ...properties }) => ({
    type: 'Feature',
    ...(idField && properties[idField] !== undefined ? { id: properties[idField] } : {}),
    geometry,
    properties,
  }));
  return res.json({ type: 'FeatureCollection', meta: { count: features.length, ...meta }, features });
}

// ------------------------------------------------------------------ errors
export function notFound(req, res) {
  res.status(404).json({ error: { code: 'not_found', message: `No such endpoint: ${req.method} ${req.path}. See GET /api` } });
}

// eslint-disable-next-line no-unused-vars
export function errorHandler(err, req, res, _next) {
  if (err instanceof HttpError) {
    return res.status(err.status).json({ error: { code: err.code, message: err.message, ...err.extra } });
  }
  if (err?.type === 'entity.parse.failed') {
    return res.status(400).json({ error: { code: 'invalid_json', message: 'Request body is not valid JSON.' } });
  }
  if (err?.type === 'entity.too.large') {
    return res.status(413).json({ error: { code: 'payload_too_large', message: 'Request body is too large.' } });
  }
  if (err?.code === '57014') {
    return res.status(504).json({ error: { code: 'query_timeout', message: 'The query took too long. Narrow your filters.' } });
  }
  if (['22P02', '22003', '22007', '22023'].includes(err?.code)) {
    return res.status(400).json({ error: { code: 'invalid_parameter', message: 'A parameter has an invalid value.' } });
  }
  console.error('[error]', req.method, req.originalUrl, err);   // details stay in the server log, not in the response
  return res.status(500).json({ error: { code: 'internal_error', message: 'Something went wrong on the server.' } });
}
