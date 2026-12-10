import { HttpError } from './http.js';

export const RISK_LEVELS = ['Low', 'Medium', 'High', 'Very High'];
export const REC_TYPES = ['new_plantation', 'restore_vegetation', 'shade_and_green_roofs', 'protect_existing_green'];
export const CHANGE_CLASSES = ['Major Loss', 'Moderate Loss', 'Stable', 'Moderate Gain', 'Major Gain'];
export const ANOMALY_STATUSES = ['new', 'under_review', 'confirmed', 'dismissed'];
export const ANOMALY_SEVERITIES = ['Low', 'Medium', 'High'];

// Columns the "environmental" and "stats" endpoints may expose. User input is only ever matched
// against this list; it is never put into SQL text.
export const METRICS = [
  'ndvi_mean', 'ndvi_std', 'lst_mean_c', 'veg_pct', 'built_up_pct', 'open_land_pct', 'water_pct',
  'road_density_km_km2', 'pop_density_per_km2', 'valid_pixel_pct', 'lst_percentile', 'observed_risk',
];

export function makeLookups(pool, memo) {
  /** Years that have readings for a city, ascending. Empty array = unknown city or no data. */
  const cityYears = (cityId) => memo(`years:${cityId}`, async () => {
    const { rows } = await pool.query(
      `SELECT DISTINCT p.year
         FROM environmental_readings r
         JOIN zones z   ON z.zone_id = r.zone_id
         JOIN periods p ON p.period_id = r.period_id
        WHERE z.city_id = $1
        ORDER BY p.year`, [cityId]);
    return rows.map((r) => r.year);
  });

  const assertCity = async (cityId) => {
    const exists = await memo(`city:${cityId}`, async () => {
      const { rowCount } = await pool.query('SELECT 1 FROM cities WHERE city_id = $1', [cityId]);
      return rowCount > 0;
    });
    if (!exists) throw new HttpError(404, 'city_not_found', `No city with id ${cityId}`);
  };

  /** Validate a requested year against what the city really has; default to its latest year. */
  const resolveYear = async (cityId, requested) => {
    await assertCity(cityId);
    const years = await cityYears(cityId);
    if (!years.length) throw new HttpError(404, 'no_data', `City ${cityId} has no readings yet`);
    if (requested === undefined) return years[years.length - 1];
    if (!years.includes(requested)) {
      throw new HttpError(404, 'year_not_available', `No data for year ${requested}`, { available_years: years });
    }
    return requested;
  };

  return { cityYears, assertCity, resolveYear };
}
