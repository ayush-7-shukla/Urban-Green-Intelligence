import { Router } from 'express';
import {
  ah,
  HttpError,
  idParam,
  intParam,
  floatParam
} from '../http.js';

const CURRENT_COLS = `
  v.year,
  v.ndvi_mean,
  v.ndvi_std,
  v.lst_mean_c,
  v.veg_pct,
  v.built_up_pct,
  v.open_land_pct,
  v.water_pct,
  v.road_density_km_km2,
  v.pop_density_per_km2,
  v.valid_pixel_pct,
  v.lst_percentile,
  v.observed_risk,
  v.predicted_risk,
  COALESCE(v.predicted_risk, v.observed_risk) AS risk_level,
  v.risk_score,
  v.prob_low,
  v.prob_medium,
  v.prob_high,
  v.prob_very_high,
  v.prediction_basis,
  v.has_anomaly
`;

// Convert MySQL JSON value into a JavaScript object if necessary.
function parseGeometry(value) {
  if (!value) return null;

  if (typeof value === 'string') {
    try {
      return JSON.parse(value);
    } catch {
      return null;
    }
  }

  return value;
}

export function zonesRouter({ pool, lookups }) {
  const r = Router();

  /**
   * Get complete details of a zone for a particular year.
   */
  async function zoneDetail(zoneId, yearParam) {

    // MySQL query: zones table
    const z = await pool.query(
      `SELECT
          zone_id,
          city_id,
          zone_code,
          ward_name,
          area_km2,
          elevation_m,
          slope_deg,
          lon,
          lat,
          geometry_json
       FROM zones
       WHERE zone_id = ?`,
      [zoneId]
    );

    if (!z.rowCount) {
      throw new HttpError(
        404,
        'zone_not_found',
        `No zone with id ${zoneId}`
      );
    }

    const zone = z.rows[0];

    // Resolve selected year
    const year = await lookups.resolveYear(
      zone.city_id,
      yearParam
    );

    // Fetch current readings, recommendations and anomalies
    const [cur, rec, anomalies] = await Promise.all([

      // Environmental and heat-risk information
      pool.query(
        `SELECT ${CURRENT_COLS}
         FROM v_zone_period v
         WHERE v.zone_id = ?
           AND v.year = ?`,
        [zoneId, year]
      ),

      // Recommendations
      pool.query(
        `SELECT
            rec.priority_rank,
            rec.priority_score,
            rec.rec_type,
            rec.est_cooling_c,
            rec.plantable_area_ha,
            rec.heat_component,
            rec.population_component,
            rec.suitability_component,
            rec.cooling_component,
            rec.rationale
         FROM recommendations rec
         JOIN periods p
           ON p.period_id = rec.period_id
         WHERE rec.zone_id = ?
           AND p.year = ?`,
        [zoneId, year]
      ),

      // Anomaly information
      pool.query(
        `SELECT
            a.anomaly_id,
            p.year,
            a.severity,
            a.status,
            a.signature,
            a.ndvi_change_adj,
            a.area_lost_ha,
            a.persisted_next_period,
            a.reviewer_notes
         FROM anomalies a
         JOIN periods p
           ON p.period_id = a.period_id
         WHERE a.zone_id = ?
         ORDER BY p.year DESC`,
        [zoneId]
      )
    ]);

    // Prepare geometry
    const geometry = parseGeometry(zone.geometry_json);

    const {
      geometry_json,
      ...info
    } = zone;

    return {
      zone: info,
      geometry,
      year,
      current: cur.rows[0] ?? null,
      recommendation: rec.rows[0] ?? null,
      anomalies: anomalies.rows
    };
  }


  /**
   * Find which zone contains the clicked map coordinates.
   *
   * GET /api/zones/locate?lon=78.04&lat=30.32
   */
  r.get(
    '/locate',
    ah(async (req, res) => {

      const lon = floatParam(
        req.query.lon,
        'lon',
        {
          min: -180,
          max: 180,
          required: true
        }
      );

      const lat = floatParam(
        req.query.lat,
        'lat',
        {
          min: -90,
          max: 90,
          required: true
        }
      );

      // MySQL bounding-box search
      const hit = await pool.query(
        `SELECT zone_id
         FROM zones
         WHERE ? BETWEEN min_lon AND max_lon
           AND ? BETWEEN min_lat AND max_lat
         ORDER BY zone_id
         LIMIT 1`,
        [lon, lat]
      );

      if (!hit.rowCount) {
        throw new HttpError(
          404,
          'outside_study_area',
          'No zone contains that point'
        );
      }

      const year = intParam(
        req.query.year,
        'year',
        {
          min: 1980,
          max: 2100
        }
      );

      const data = await zoneDetail(
        hit.rows[0].zone_id,
        year
      );

      res.json({ data });
    })
  );


  /**
   * Get details of a particular zone.
   *
   * GET /api/zones/:zoneId
   */
  r.get(
    '/:zoneId',
    ah(async (req, res) => {

      const zoneId = idParam(
        req.params.zoneId,
        'zoneId'
      );

      const year = intParam(
        req.query.year,
        'year',
        {
          min: 1980,
          max: 2100
        }
      );

      const data = await zoneDetail(
        zoneId,
        year
      );

      res.json({ data });
    })
  );


  /**
   * Year-by-year history for charts.
   *
   * GET /api/zones/:zoneId/timeseries
   */
  r.get(
    '/:zoneId/timeseries',
    ah(async (req, res) => {

      const zoneId = idParam(
        req.params.zoneId,
        'zoneId'
      );

      // Check whether zone exists
      const z = await pool.query(
        `SELECT zone_code, city_id
         FROM zones
         WHERE zone_id = ?`,
        [zoneId]
      );

      if (!z.rowCount) {
        throw new HttpError(
          404,
          'zone_not_found',
          `No zone with id ${zoneId}`
        );
      }

      // Fetch historical data and year-on-year changes
      const [series, changes] = await Promise.all([

        // Year-wise environmental readings
        pool.query(
          `SELECT
              v.year,
              v.ndvi_mean,
              v.ndvi_std,
              v.lst_mean_c,
              v.veg_pct,
              v.built_up_pct,
              v.open_land_pct,
              v.lst_percentile,
              v.observed_risk,
              v.predicted_risk,
              v.risk_score,
              v.has_anomaly
           FROM v_zone_period v
           WHERE v.zone_id = ?
           ORDER BY v.year`,
          [zoneId]
        ),

        // Year-on-year change analysis
        pool.query(
          `SELECT
              pf.year AS \`from\`,
              pt.year AS \`to\`,
              cd.ndvi_change,
              cd.ndvi_change_adj,
              cd.robust_z,
              cd.lst_change_adj_c,
              cd.built_up_change_pct,
              cd.change_class,
              cd.is_significant
           FROM change_detection cd
           JOIN periods pf
             ON pf.period_id = cd.period_from
           JOIN periods pt
             ON pt.period_id = cd.period_to
           WHERE cd.zone_id = ?
             AND pt.year = pf.year + 1
           ORDER BY pf.year`,
          [zoneId]
        )
      ]);

      res.json({
        data: {
          zone: {
            zone_id: zoneId,
            ...z.rows[0]
          },
          series: series.rows,
          year_on_year_changes: changes.rows
        },
        meta: {
          years: series.rowCount
        }
      });
    })
  );

  return r;
}