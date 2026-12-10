import type { FeatureCollection, ForecastAvailability, ModelMetric } from '../types/api'

export const availabilityKey = (x: Pick<ForecastAvailability, 'target_acquisition_time_utc' | 'forecast_issue_time_utc'>) => `${x.target_acquisition_time_utc}|${x.forecast_issue_time_utc}`
export function selectAvailability(rows: ForecastAvailability[], current: string, preferredTarget?: string) {
  if (rows.some(r => availabilityKey(r) === current)) return current
  const chosen = rows.find(r => r.target_acquisition_time_utc === preferredTarget) ?? rows.at(-1)
  return chosen ? availabilityKey(chosen) : ''
}
export function joinValuesByGridId(geometry: FeatureCollection, rows: Array<{ grid_id: string; value: number | null }>) {
  const available = new Map(rows.map(row => [row.grid_id, row.value]))
  return new Map(geometry.features.map(feature => {
    const id = String(feature.properties.grid_id ?? '')
    return [id, available.get(id) ?? null] as const
  }))
}
export function sortMetrics(rows: ModelMetric[], metric: string, ascending = true) {
  const higher = metric === 'R2' || metric === 'within_3C_pct'
  return [...rows].sort((a, b) => {
    if (metric === 'bias_pred_minus_actual_Celsius') return Math.abs(a[metric] ?? Infinity) - Math.abs(b[metric] ?? Infinity)
    const av = a[metric], bv = b[metric]
    if (typeof av !== 'number') return 1
    if (typeof bv !== 'number') return -1
    return (av - bv) * (higher ? -1 : 1) * (ascending ? 1 : -1)
  })
}
