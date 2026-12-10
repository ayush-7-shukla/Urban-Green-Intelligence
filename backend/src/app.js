import express from 'express';
import cors from 'cors';
import helmet from 'helmet';
import compression from 'compression';
import { rateLimit } from 'express-rate-limit';
import { makeMemo } from './db.js';
import { makeLookups } from './lookups.js';
import { ah, errorHandler, notFound } from './http.js';
import { citiesRouter } from './routes/cities.js';
import { zonesRouter } from './routes/zones.js';
import { anomaliesRouter } from './routes/anomalies.js';
import { modelsRouter } from './routes/models.js';

const ENDPOINTS = [
  'GET  /api/health',
  'GET  /api/cities',
  'GET  /api/cities/:cityId',
  'GET  /api/cities/:cityId/summary                  yearly trend (avg NDVI/LST, vegetated area)',
  'GET  /api/cities/:cityId/stats?year=&metrics=      min/p10/median/p90/max for map legends',
  'GET  /api/cities/:cityId/zones?year=&min_risk=&rec_type=&has_anomaly=&bbox=&format=geojson|json|csv',
  'GET  /api/cities/:cityId/environmental?year=|all&fields=&zone_id=&format=json|csv',
  'GET  /api/cities/:cityId/changes?from=&to=&significant=&change_class=&format=json|geojson|csv',
  'GET  /api/cities/:cityId/heat-risk?year=&top=',
  'GET  /api/cities/:cityId/recommendations?year=&rec_type=&min_score=&limit=&format=json|geojson|csv',
  'GET  /api/cities/:cityId/anomalies?year=&status=&severity=&format=json|geojson|csv',
  'GET  /api/cities/:cityId/regression',
  'GET  /api/zones/locate?lon=&lat=&year=             zone under a map click',
  'GET  /api/zones/:zoneId?year=',
  'GET  /api/zones/:zoneId/timeseries',
  'GET  /api/anomalies/:anomalyId',
  'PATCH /api/anomalies/:anomalyId                    needs x-api-key; body {status, reviewer_notes}',
  'GET  /api/models',
  'GET  /api/models/active',
];

/** Builds the Express app. The pool and config are injected so tests can use their own. */
export function createApp({ pool, config }) {
  const app = express();
  app.set('trust proxy', config.trustProxy);
  app.disable('x-powered-by');

  app.use(helmet({ crossOriginResourcePolicy: { policy: 'cross-origin' } }));
  app.use(cors({
    origin(origin, cb) {
      if (!origin || config.corsOrigins.includes('*') || config.corsOrigins.includes(origin)) return cb(null, true);
      return cb(null, false);                                  // no CORS headers -> the browser blocks it
    },
    methods: ['GET', 'PATCH', 'OPTIONS'],
    allowedHeaders: ['Content-Type', 'x-api-key'],
    maxAge: 600,
  }));
  app.use(compression());
  app.use('/api', rateLimit({
    windowMs: 60_000, limit: config.rateLimitPerMin, standardHeaders: 'draft-7', legacyHeaders: false,
    message: { error: { code: 'rate_limited', message: 'Too many requests. Slow down and retry in a minute.' } },
  }));
  // Data changes only when you re-run the pipeline, so browsers/CDNs may reuse GET answers briefly
  app.use('/api', (req, res, next) => {
    if (req.method === 'GET') res.set('Cache-Control', 'public, max-age=60');
    next();
  });

  const memo = makeMemo(config.cacheTtlMs);
  const lookups = makeLookups(pool, memo);
  const ctx = { pool, config, lookups, memo };

  app.get('/api', (req, res) => res.json({ name: 'Urban Green Intelligence API', version: '1.0.0', endpoints: ENDPOINTS }));

 app.get('/api/health', ah(async (req, res) => {
    res.set('Cache-Control', 'no-store');

    try {
      const { rows } = await pool.query(
        'SELECT COUNT(*) AS zones FROM zones'
      );

      res.json({
        status: 'ok',
        database: 'up',
        database_type: 'MySQL',
        zones: Number(rows[0].zones),
        time: new Date().toISOString()
      });

    } catch (e) {
      console.error('[health]', e.message);

      res.status(503).json({
        status: 'degraded',
        database: 'down'
      });
    }
}));

  app.use('/api/cities', citiesRouter(ctx));
  app.use('/api/zones', zonesRouter(ctx));
  app.use('/api/anomalies', anomaliesRouter(ctx));
  app.use('/api/models', modelsRouter(ctx));

  app.use(notFound);
  app.use(errorHandler);
  return app;
}
