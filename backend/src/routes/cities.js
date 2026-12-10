import { Router } from 'express';

import {
  ah,
  HttpError,
  idParam,
  intParam,
  floatParam,
  enumParam,
  boolParam,
  bboxParam,
  listParam,
  sendRows,
  sendGeoJSON,
} from '../http.js';

import {
  RISK_LEVELS,
  REC_TYPES,
  CHANGE_CLASSES,
  ANOMALY_STATUSES,
  ANOMALY_SEVERITIES,
  METRICS,
} from '../lookups.js';

// ---------------------------------------------------------
// Common columns from MySQL view: v_zone_period
// ---------------------------------------------------------

const ZONE_COLS = `
  v.zone_id,
  v.zone_code,
  v.ward_name,
  v.year,
  v.area_km2,
  v.elevation_m,
  v.slope_deg,
  v.ndvi_mean,
  v.lst_mean_c,
  v.veg_pct,
  v.built_up_pct,
  v.open_land_pct,
  v.pop_density_per_km2,
  v.lst_percentile,
  v.observed_risk,
  v.predicted_risk,
  COALESCE(v.predicted_risk, v.observed_risk) AS risk_level,
  v.risk_score,
  v.prob_low,
  v.prob_medium,
  v.prob_high,
  v.prob_very_high,
  v.rec_type,
  v.priority_rank,
  v.priority_score,
  v.est_cooling_c,
  v.has_anomaly
`;

const RISK_IDX = (col) => `
  FIELD(${col}, 'Low', 'Medium', 'High', 'Very High')
`;

// ---------------------------------------------------------
// Main router
// ---------------------------------------------------------

export function citiesRouter({ pool, lookups, config }) {

  const r = Router();

  const { cityYears, assertCity, resolveYear } = lookups;

  // -------------------------------------------------------
  // Pagination helper
  // -------------------------------------------------------

  const page = (q, defLimit = 100, maxLimit = 5000) => ({
    limit: intParam(q.limit, 'limit', {
      min: 1,
      max: maxLimit,
      def: defLimit,
    }),

    offset: intParam(q.offset, 'offset', {
      min: 0,
      def: 0,
    }),
  });

  // -------------------------------------------------------
  // CITY SQL
  // MySQL cities table has lon/lat and bounding-box columns.
  // It does not have centroid or boundary columns.
  // -------------------------------------------------------

  const CITY_SQL = `
    SELECT
      c.city_id,
      c.name,
      c.state,
      c.country,

      c.lon,
      c.lat,

      JSON_ARRAY(
        c.min_lon,
        c.min_lat,
        c.max_lon,
        c.max_lat
      ) AS bbox,

      (
        SELECT COUNT(*)
        FROM zones z
        WHERE z.city_id = c.city_id
      ) AS zone_count

    FROM cities c
  `;

  // GET /api/cities

  r.get('/', ah(async (req, res) => {

    const { rows } = await pool.query(
      `${CITY_SQL} ORDER BY c.name`
    );

    for (const city of rows) {
      city.years = await cityYears(city.city_id);
    }

    res.json({
      data: rows,
      meta: {
        count: rows.length,
      },
    });

  }));

  // GET /api/cities/:cityId

  r.get('/:cityId', ah(async (req, res) => {

    const cityId = idParam(req.params.cityId, 'cityId');

    await assertCity(cityId);

    const { rows } = await pool.query(
      `${CITY_SQL} WHERE c.city_id = $1`,
      [cityId]
    );

    const years = await cityYears(cityId);

    res.json({
      data: {
        ...rows[0],
        years,
        latest_year: years.at(-1) ?? null,
      },
    });

  }));

  // -------------------------------------------------------
  // CITY HISTORICAL SUMMARY
  // GET /api/cities/:cityId/summary
  // -------------------------------------------------------

  r.get('/:cityId/summary', ah(async (req, res) => {

    const cityId = idParam(req.params.cityId, 'cityId');

    await assertCity(cityId);

    const { rows } = await pool.query(
      `
        SELECT
          year,
          avg_ndvi,
          avg_lst_c,
          max_lst_c,
          max_lst_c AS p90_lst_c,
          n_zones_lst_ge_40c,
          avg_veg_pct,
          vegetated_area_ha,
          avg_built_up_pct,
          n_zones

        FROM v_city_period_summary

        WHERE city_id = $1

        ORDER BY year
      `,
      [cityId]
    );

    res.json({
      data: rows,

      meta: {
        count: rows.length,

        note:
          'Heat-risk classes are relative within each year. Use average and maximum LST for trends over time.',
      },
    });

  }));

  // -------------------------------------------------------
  // STATISTICS
  // GET /api/cities/:cityId/stats
  // -------------------------------------------------------

  r.get('/:cityId/stats', ah(async (req, res) => {

    const cityId = idParam(req.params.cityId, 'cityId');

    const year = await resolveYear(
      cityId,
      intParam(req.query.year, 'year', {
        min: 1980,
        max: 2100,
      })
    );

    const numeric = METRICS.filter(
      (m) => m !== 'observed_risk'
    );

    const metrics = listParam(
      req.query.metrics,
      'metrics',
      numeric,
      [
        'ndvi_mean',
        'lst_mean_c',
        'veg_pct',
        'built_up_pct',
      ]
    );

    const { rows: countRows } = await pool.query(
      `
        SELECT COUNT(*) AS n
        FROM v_zone_period
        WHERE city_id = $1
          AND year = $2
      `,
      [cityId, year]
    );

    const count = Number(countRows[0]?.n ?? 0);

    const out = {};

    for (const metric of metrics) {

      const { rows } = await pool.query(
        `
          SELECT
            MIN(${metric}) AS min,
            MAX(${metric}) AS max,
            AVG(${metric}) AS mean

          FROM v_zone_period

          WHERE city_id = $1
            AND year = $2
        `,
        [cityId, year]
      );

      const total = count;

      const percentile = async (p) => {

        if (!total) return null;

        const offset = Math.max(
          0,
          Math.ceil(total * p) - 1
        );

        const result = await pool.query(
          `
            SELECT ${metric} AS value

            FROM v_zone_period

            WHERE city_id = $1
              AND year = $2
              AND ${metric} IS NOT NULL

            ORDER BY ${metric}

            LIMIT 1 OFFSET $3
          `,
          [cityId, year, offset]
        );

        return result.rows[0]?.value ?? null;
      };

      out[metric] = {
        min: rows[0]?.min ?? null,
        p10: await percentile(0.10),
        p50: await percentile(0.50),
        p90: await percentile(0.90),
        max: rows[0]?.max ?? null,
        mean: rows[0]?.mean ?? null,
      };
    }

    res.json({
      data: out,
      meta: {
        year,
        zones: count,
      },
    });

  }));

  // -------------------------------------------------------
  // ZONES MAP
  // GET /api/cities/:cityId/zones
  // -------------------------------------------------------

  r.get('/:cityId/zones', ah(async (req, res) => {

    const cityId = idParam(req.params.cityId, 'cityId');

    const q = req.query;

    const year = await resolveYear(
      cityId,
      intParam(q.year, 'year', {
        min: 1980,
        max: 2100,
      })
    );

    const format = enumParam(
      q.format,
      'format',
      ['geojson', 'json', 'csv'],
      'geojson'
    );

    const minRisk = enumParam(
      q.min_risk,
      'min_risk',
      RISK_LEVELS
    );

    const recType = enumParam(
      q.rec_type,
      'rec_type',
      REC_TYPES
    );

    const hasAnomaly = boolParam(
      q.has_anomaly,
      'has_anomaly'
    );

    const bbox = bboxParam(q.bbox);

    const limit = intParam(
      q.limit,
      'limit',
      {
        min: 1,
        max: config.maxZones,
        def: config.maxZones,
      }
    );

    const where = [
      'v.city_id = $1',
      'v.year = $2',
    ];

    const params = [cityId, year];

    if (minRisk) {
      params.push(minRisk);

      where.push(
        `FIELD(COALESCE(v.predicted_risk, v.observed_risk),
          'Low','Medium','High','Very High')
          >= FIELD($${params.length},
          'Low','Medium','High','Very High')`
      );
    }

    if (recType) {
      params.push(recType);

      where.push(
        `v.rec_type = $${params.length}`
      );
    }

    if (hasAnomaly !== undefined) {
      params.push(hasAnomaly ? 1 : 0);

      where.push(
        `v.has_anomaly = $${params.length}`
      );
    }

    if (bbox) {

      params.push(...bbox);

      where.push(`
        v.max_lon >= $${params.length - 3}
        AND v.min_lon <= $${params.length - 1}
        AND v.max_lat >= $${params.length - 2}
        AND v.min_lat <= $${params.length}
      `);
    }

    params.push(limit + 1);

    const { rows } = await pool.query(
      `
        SELECT
          ${ZONE_COLS},
          v.geometry_json AS geometry

        FROM v_zone_period v

        WHERE ${where.join(' AND ')}

        ORDER BY v.zone_code

        LIMIT $${params.length}
      `,
      params
    );

    const truncated = rows.length > limit;

    if (truncated) rows.pop();

    for (const row of rows) {

      if (typeof row.geometry === 'string') {
        row.geometry = JSON.parse(row.geometry);
      }

    }

    const meta = {
      year,
      truncated,
    };

    if (format === 'geojson') {

      return sendGeoJSON(res, rows, {
        idField: 'zone_id',
        meta,
      });

    }

    return sendRows(res, rows, {
      format,
      filename: `zones_${cityId}_${year}`,
      meta,
    });

  }));

  // -------------------------------------------------------
  // ENVIRONMENTAL DATA
  // GET /api/cities/:cityId/environmental
  // -------------------------------------------------------

  r.get('/:cityId/environmental', ah(async (req, res) => {

    const cityId = idParam(req.params.cityId, 'cityId');

    const q = req.query;

    await assertCity(cityId);

    const format = enumParam(
      q.format,
      'format',
      ['json', 'csv'],
      'json'
    );

    const fields = listParam(
      q.fields,
      'fields',
      METRICS,
      [
        'ndvi_mean',
        'lst_mean_c',
        'veg_pct',
        'built_up_pct',
      ]
    );

    const zoneId = intParam(
      q.zone_id,
      'zone_id',
      { min: 1 }
    );

    const { limit, offset } = page(
      q,
      2000,
      20000
    );

    const params = [cityId];

    const where = [
      'v.city_id = $1',
    ];

    if (String(q.year ?? '').toLowerCase() !== 'all') {

      const year = await resolveYear(
        cityId,
        intParam(q.year, 'year', {
          min: 1980,
          max: 2100,
        })
      );

      params.push(year);

      where.push(
        `v.year = $${params.length}`
      );

    }

    if (zoneId !== undefined) {

      params.push(zoneId);

      where.push(
        `v.zone_id = $${params.length}`
      );

    }

    params.push(limit, offset);

    const { rows } = await pool.query(
      `
        SELECT
          v.zone_id,
          v.zone_code,
          v.year,
          ${fields.map((f) => `v.${f}`).join(', ')}

        FROM v_zone_period v

        WHERE ${where.join(' AND ')}

        ORDER BY v.year, v.zone_code

        LIMIT $${params.length - 1}
        OFFSET $${params.length}
      `,
      params
    );

    sendRows(res, rows, {
      format,
      filename: `environmental_${cityId}`,
      meta: {
        limit,
        offset,
        fields,
      },
    });

  }));

  // -------------------------------------------------------
  // CHANGE DETECTION
  // GET /api/cities/:cityId/changes
  // -------------------------------------------------------

  r.get('/:cityId/changes', ah(async (req, res) => {

    const cityId = idParam(req.params.cityId, 'cityId');

    const q = req.query;

    await assertCity(cityId);

    const years = await cityYears(cityId);

    const from = intParam(
      q.from,
      'from',
      {
        min: 1980,
        max: 2100,
        def: years[0],
      }
    );

    const to = intParam(
      q.to,
      'to',
      {
        min: 1980,
        max: 2100,
        def: years.at(-1),
      }
    );

    const format = enumParam(
      q.format,
      'format',
      ['json', 'geojson', 'csv'],
      'json'
    );

    const significant = boolParam(
      q.significant,
      'significant'
    );

    const cls = enumParam(
      q.change_class,
      'change_class',
      CHANGE_CLASSES
    );

    const { limit, offset } = page(
      q,
      1000,
      20000
    );

    const base = [cityId, from, to];

    const pair = await pool.query(
      `
        SELECT 1

        FROM change_detection cd

        JOIN zones z
          ON z.zone_id = cd.zone_id

        JOIN periods pf
          ON pf.period_id = cd.period_from

        JOIN periods pt
          ON pt.period_id = cd.period_to

        WHERE z.city_id = $1
          AND pf.year = $2
          AND pt.year = $3

        LIMIT 1
      `,
      base
    );

    if (!pair.rows.length) {

      const { rows } = await pool.query(
        `
          SELECT DISTINCT
            pf.year AS \`from\`,
            pt.year AS \`to\`

          FROM change_detection cd

          JOIN zones z
            ON z.zone_id = cd.zone_id

          JOIN periods pf
            ON pf.period_id = cd.period_from

          JOIN periods pt
            ON pt.period_id = cd.period_to

          WHERE z.city_id = $1

          ORDER BY pf.year, pt.year
        `,
        [cityId]
      );

      throw new HttpError(
        404,
        'pair_not_available',
        `No change analysis for ${from} -> ${to}`,
        {
          available_pairs: rows,
        }
      );

    }

    const where = [
      'z.city_id = $1',
      'pf.year = $2',
      'pt.year = $3',
    ];

    const params = [...base];

    if (significant !== undefined) {

      params.push(significant ? 1 : 0);

      where.push(
        `cd.is_significant = $${params.length}`
      );

    }

    if (cls) {

      params.push(cls);

      where.push(
        `cd.change_class = $${params.length}`
      );

    }

    const fromSql = `
      FROM change_detection cd

      JOIN zones z
        ON z.zone_id = cd.zone_id

      JOIN periods pf
        ON pf.period_id = cd.period_from

      JOIN periods pt
        ON pt.period_id = cd.period_to
    `;

    const lim = [...params, limit, offset];

    const [data, summary] = await Promise.all([

      pool.query(
        `
          SELECT
            z.zone_id,
            z.zone_code,
            z.lon,
            z.lat,

            cd.ndvi_from,
            cd.ndvi_to,
            cd.ndvi_change,
            cd.ndvi_change_adj,
            cd.robust_z,
            cd.lst_change_adj_c,
            cd.built_up_change_pct,
            cd.change_class,
            cd.reliable,
            cd.is_significant,

            z.geometry_json AS geometry

          ${fromSql}

          WHERE ${where.join(' AND ')}

          ORDER BY cd.ndvi_change_adj ASC, z.zone_code

          LIMIT $${lim.length - 1}
          OFFSET $${lim.length}
        `,
        lim
      ),

      pool.query(
        `
          SELECT
            cd.change_class,
            COUNT(*) AS zones,

            SUM(
              CASE
                WHEN cd.is_significant = 1 THEN 1
                ELSE 0
              END
            ) AS significant

          ${fromSql}

          WHERE z.city_id = $1
            AND pf.year = $2
            AND pt.year = $3

          GROUP BY cd.change_class

          ORDER BY cd.change_class
        `,
        base
      ),

    ]);

    for (const row of data.rows) {
      if (typeof row.geometry === 'string') {
        row.geometry = JSON.parse(row.geometry);
      }
    }

    const meta = {
      from,
      to,
      limit,
      offset,
      class_counts: summary.rows,

      note:
        'NDVI change is net of the city-wide median change. A change is a lead, not proof of cause.',
    };

    if (format === 'geojson') {

      return sendGeoJSON(res, data.rows, {
        idField: 'zone_id',
        meta,
      });

    }

    return sendRows(res, data.rows, {
      format,
      filename: `changes_${cityId}_${from}_${to}`,
      meta,
    });

  }));

  // -------------------------------------------------------
  // HEAT RISK
  // GET /api/cities/:cityId/heat-risk
  // -------------------------------------------------------

  r.get('/:cityId/heat-risk', ah(async (req, res) => {

    const cityId = idParam(req.params.cityId, 'cityId');

    const year = await resolveYear(
      cityId,
      intParam(req.query.year, 'year', {
        min: 1980,
        max: 2100,
      })
    );

    const top = intParam(
      req.query.top,
      'top',
      {
        min: 0,
        max: 100,
        def: 10,
      }
    );

    const [
      observed,
      predicted,
      agree,
      hottest,
      model,
    ] = await Promise.all([

      pool.query(
        `
          SELECT
            observed_risk AS risk,
            COUNT(*) AS zones,

            ROUND(AVG(lst_mean_c), 2) AS avg_lst_c,
            ROUND(AVG(ndvi_mean), 3) AS avg_ndvi,
            ROUND(AVG(built_up_pct), 1) AS avg_built_up_pct,
            ROUND(AVG(pop_density_per_km2), 0) AS avg_pop_density

          FROM v_zone_period

          WHERE city_id = $1
            AND year = $2
            AND observed_risk IS NOT NULL

          GROUP BY observed_risk

          ORDER BY FIELD(
            observed_risk,
            'Low',
            'Medium',
            'High',
            'Very High'
          )
        `,
        [cityId, year]
      ),

      pool.query(
        `
          SELECT
            predicted_risk AS risk,
            COUNT(*) AS zones

          FROM v_zone_period

          WHERE city_id = $1
            AND year = $2
            AND predicted_risk IS NOT NULL

          GROUP BY predicted_risk

          ORDER BY FIELD(
            predicted_risk,
            'Low',
            'Medium',
            'High',
            'Very High'
          )
        `,
        [cityId, year]
      ),

      pool.query(
        `
          SELECT

            ROUND(
              100 * AVG(
                CASE
                  WHEN predicted_risk = observed_risk THEN 1
                  ELSE 0
                END
              ),
              1
            ) AS agreement_pct,

            ROUND(
              100 * AVG(
                CASE
                  WHEN ABS(
                    ${RISK_IDX('predicted_risk')}
                    -
                    ${RISK_IDX('observed_risk')}
                  ) <= 1
                  THEN 1
                  ELSE 0
                END
              ),
              1
            ) AS within_one_class_pct,

            COUNT(*) AS compared

          FROM v_zone_period

          WHERE city_id = $1
            AND year = $2
            AND predicted_risk IS NOT NULL
            AND observed_risk IS NOT NULL
        `,
        [cityId, year]
      ),

      top === 0
        ? { rows: [] }

        : pool.query(
          `
            SELECT
              zone_id,
              zone_code,
              lon,
              lat,
              lst_mean_c,
              ndvi_mean,
              observed_risk,
              predicted_risk,
              risk_score,
              pop_density_per_km2

            FROM v_zone_period

            WHERE city_id = $1
              AND year = $2

            ORDER BY
              risk_score DESC,
              lst_mean_c DESC

            LIMIT $3
          `,
          [cityId, year, top]
        ),

      pool.query(
        `
          SELECT
            model_run_id,
            model_name,
            feature_set,
            trained_at,

            JSON_EXTRACT(
              metrics,
              '$.future_year_holdout'
            ) AS holdout

          FROM model_runs

          WHERE is_active = 1
            AND task = 'heat_risk_classification'

          LIMIT 1
        `
      ),

    ]);

    res.json({

      data: {

        year,

        observed_by_class: observed.rows,

        predicted_by_class: predicted.rows,

        prediction_vs_observed:
          agree.rows[0]?.compared
            ? agree.rows[0]
            : null,

        hottest_zones: hottest.rows,

        model: model.rows[0] ?? null,

      },

      meta: {

        note:
          'Classes are relative within each year. Prediction-versus-observed uses out-of-fold predictions; see model.holdout for the future-year holdout score.',

      },

    });

  }));

  // -------------------------------------------------------
  // RECOMMENDATIONS
  // GET /api/cities/:cityId/recommendations
  // -------------------------------------------------------

  r.get('/:cityId/recommendations', ah(async (req, res) => {

    const cityId = idParam(req.params.cityId, 'cityId');

    const q = req.query;

    const year = await resolveYear(
      cityId,
      intParam(q.year, 'year', {
        min: 1980,
        max: 2100,
      })
    );

    const format = enumParam(
      q.format,
      'format',
      ['json', 'geojson', 'csv'],
      'json'
    );

    const recType = enumParam(
      q.rec_type,
      'rec_type',
      REC_TYPES
    );

    const minScore = floatParam(
      q.min_score,
      'min_score',
      {
        min: 0,
        max: 1,
      }
    );

    const { limit, offset } = page(
      q,
      20,
      5000
    );

    const where = [
      'v.city_id = $1',
      'v.year = $2',
    ];

    const params = [cityId, year];

    if (recType) {

      params.push(recType);

      where.push(
        `rec.rec_type = $${params.length}`
      );

    }

    if (minScore !== undefined) {

      params.push(minScore);

      where.push(
        `rec.priority_score >= $${params.length}`
      );

    }

    params.push(limit, offset);

    const { rows } = await pool.query(
      `
        SELECT
          v.zone_id,
          v.zone_code,
          v.lon,
          v.lat,

          rec.priority_rank,
          rec.priority_score,
          rec.rec_type,
          rec.est_cooling_c,
          rec.plantable_area_ha,

          rec.heat_component,
          rec.population_component,
          rec.suitability_component,
          rec.cooling_component,

          v.ndvi_mean,
          v.lst_mean_c,
          v.open_land_pct,
          v.pop_density_per_km2,

          COALESCE(
            v.predicted_risk,
            v.observed_risk
          ) AS risk_level,

          rec.rationale,

          v.geometry_json AS geometry

        FROM recommendations rec

        JOIN v_zone_period v
          ON v.zone_id = rec.zone_id
          AND v.period_id = rec.period_id

        WHERE ${where.join(' AND ')}

        ORDER BY rec.priority_rank

        LIMIT $${params.length - 1}
        OFFSET $${params.length}
      `,
      params
    );

    for (const row of rows) {
      if (typeof row.geometry === 'string') {
        row.geometry = JSON.parse(row.geometry);
      }
    }

    const meta = {
      year,
      limit,
      offset,

      note:
        'Estimated cooling is an indicative estimate from observational regression, not a guaranteed outcome.',
    };

    if (format === 'geojson') {

      return sendGeoJSON(res, rows, {
        idField: 'zone_id',
        meta,
      });

    }

    return sendRows(res, rows, {
      format,
      filename: `recommendations_${cityId}_${year}`,
      meta,
    });

  }));

  // -------------------------------------------------------
  // ANOMALIES
  // GET /api/cities/:cityId/anomalies
  // -------------------------------------------------------

  r.get('/:cityId/anomalies', ah(async (req, res) => {

    const cityId = idParam(req.params.cityId, 'cityId');

    const q = req.query;

    await assertCity(cityId);

    const year = intParam(
      q.year,
      'year',
      {
        min: 1980,
        max: 2100,
      }
    );

    const format = enumParam(
      q.format,
      'format',
      ['json', 'geojson', 'csv'],
      'json'
    );

    const status = enumParam(
      q.status,
      'status',
      ANOMALY_STATUSES
    );

    const severity = enumParam(
      q.severity,
      'severity',
      ANOMALY_SEVERITIES
    );

    const { limit, offset } = page(
      q,
      100,
      5000
    );

    const where = [
      'z.city_id = $1',
    ];

    const params = [cityId];

    if (year !== undefined) {

      params.push(year);

      where.push(
        `p.year = $${params.length}`
      );

    }

    if (status) {

      params.push(status);

      where.push(
        `a.status = $${params.length}`
      );

    }

    if (severity) {

      params.push(severity);

      where.push(
        `a.severity = $${params.length}`
      );

    }

    params.push(limit, offset);

    const { rows } = await pool.query(
      `
        SELECT
          a.anomaly_id,
          a.zone_id,
          z.zone_code,
          p.year,

          z.lon,
          z.lat,

          a.severity,
          a.status,
          a.signature,
          a.ndvi_change,
          a.ndvi_change_adj,
          a.robust_z,
          a.area_lost_ha,
          a.built_up_change_pct,
          a.persisted_next_period,
          a.reviewer_notes,
          a.detected_at,
          a.updated_at,

          z.geometry_json AS geometry

        FROM anomalies a

        JOIN zones z
          ON z.zone_id = a.zone_id

        JOIN periods p
          ON p.period_id = a.period_id

        WHERE ${where.join(' AND ')}

        ORDER BY
          p.year DESC,
          FIELD(a.severity, 'High', 'Medium', 'Low'),
          a.area_lost_ha DESC,
          a.anomaly_id

        LIMIT $${params.length - 1}
        OFFSET $${params.length}
      `,
      params
    );

    for (const row of rows) {
      if (typeof row.geometry === 'string') {
        row.geometry = JSON.parse(row.geometry);
      }
    }

    const meta = {
      limit,
      offset,

      note:
        'An alert indicates vegetation loss, not its cause. Ground verification is recommended.',
    };

    if (format === 'geojson') {

      return sendGeoJSON(res, rows, {
        idField: 'anomaly_id',
        meta,
      });

    }

    return sendRows(res, rows, {
      format,
      filename: `anomalies_${cityId}`,
      meta,
    });

  }));

  // -------------------------------------------------------
  // REGRESSION
  // GET /api/cities/:cityId/regression
  // -------------------------------------------------------

  r.get('/:cityId/regression', ah(async (req, res) => {

    const cityId = idParam(req.params.cityId, 'cityId');

    await assertCity(cityId);

    const { rows } = await pool.query(
      `
        SELECT
          g.method,
          p.year,
          g.coefficient,
          g.unit,
          g.ci_low,
          g.ci_high,
          g.r_squared,
          g.n_obs,
          g.controls

        FROM regression_results g

        LEFT JOIN periods p
          ON p.period_id = g.period_id

        WHERE g.city_id = $1

        ORDER BY
          g.method,
          p.year
      `,
      [cityId]
    );

    res.json({
      data: rows,

      meta: {
        count: rows.length,
      },
    });

  }));

  return r;
}