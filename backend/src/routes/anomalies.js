import { Router } from 'express';
import crypto from 'node:crypto';
import express from 'express';
import { ah, HttpError, idParam } from '../http.js';
import { ANOMALY_STATUSES } from '../lookups.js';

/** Constant-time comparison so response timing does not leak the key. */
function keyMatches(given, expected) {
  const a = crypto.createHash('sha256').update(String(given ?? '')).digest();
  const b = crypto.createHash('sha256').update(expected).digest();
  return crypto.timingSafeEqual(a, b);
}

export function requireAdmin(config) {
  return (req, res, next) => {
    if (!config.adminApiKey) {
      return next(new HttpError(503, 'writes_disabled', 'Write endpoints are disabled: set ADMIN_API_KEY on the server.'));
    }
    if (!keyMatches(req.get('x-api-key'), config.adminApiKey)) {
      return next(new HttpError(401, 'unauthorized', 'Missing or wrong x-api-key header.'));
    }
    return next();
  };
}

export function anomaliesRouter({ pool, config }) {
  const r = Router();
  const SELECT = `
    SELECT a.anomaly_id, a.zone_id, z.zone_code, p.year, ST_X(z.centroid) AS lon, ST_Y(z.centroid) AS lat,
           a.severity, a.status, a.signature, a.ndvi_change, a.ndvi_change_adj, a.robust_z, a.area_lost_ha,
           a.built_up_change_pct, a.persisted_next_period, a.reviewer_notes, a.detected_at, a.updated_at
      FROM anomalies a JOIN zones z ON z.zone_id = a.zone_id JOIN periods p ON p.period_id = a.period_id`;

  r.get('/:anomalyId', ah(async (req, res) => {
    const id = idParam(req.params.anomalyId, 'anomalyId');
    const { rows } = await pool.query(`${SELECT} WHERE a.anomaly_id = $1`, [id]);
    if (!rows.length) throw new HttpError(404, 'anomaly_not_found', `No anomaly with id ${id}`);
    res.json({ data: rows[0] });
  }));

  // The ONLY write in the API: an analyst records the outcome of a field check.
  r.patch('/:anomalyId', requireAdmin(config), express.json({ limit: '10kb' }), ah(async (req, res) => {
    const id = idParam(req.params.anomalyId, 'anomalyId');
    const body = req.body && typeof req.body === 'object' && !Array.isArray(req.body) ? req.body : {};
    const unknown = Object.keys(body).filter((k) => !['status', 'reviewer_notes'].includes(k));
    if (unknown.length) throw new HttpError(400, 'invalid_field', `Only status and reviewer_notes can be changed (got: ${unknown.join(', ')})`);
    const sets = [];
    const params = [];
    if (body.status !== undefined) {
      if (!ANOMALY_STATUSES.includes(body.status)) {
        throw new HttpError(400, 'invalid_parameter', `status must be one of: ${ANOMALY_STATUSES.join(', ')}`);
      }
      params.push(body.status); sets.push(`status = $${params.length}::anomaly_status`);
    }
    if (body.reviewer_notes !== undefined) {
      if (body.reviewer_notes !== null && (typeof body.reviewer_notes !== 'string' || body.reviewer_notes.length > 2000)) {
        throw new HttpError(400, 'invalid_parameter', 'reviewer_notes must be text of at most 2000 characters (or null)');
      }
      params.push(body.reviewer_notes); sets.push(`reviewer_notes = $${params.length}`);
    }
    if (!sets.length) throw new HttpError(400, 'nothing_to_update', 'Send status and/or reviewer_notes.');
    params.push(id);
    const upd = await pool.query(`UPDATE anomalies SET ${sets.join(', ')} WHERE anomaly_id = $${params.length}`, params);
    if (!upd.rowCount) throw new HttpError(404, 'anomaly_not_found', `No anomaly with id ${id}`);
    const { rows } = await pool.query(`${SELECT} WHERE a.anomaly_id = $1`, [id]);
    res.set('Cache-Control', 'no-store').json({ data: rows[0] });
  }));

  return r;
}
