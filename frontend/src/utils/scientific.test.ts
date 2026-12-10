import { describe, expect, it } from 'vitest'
import { colorFor, range } from './colors'
import { availabilityKey, joinValuesByGridId, selectAvailability, sortMetrics } from './scientific'
import type { FeatureCollection, ForecastAvailability, ModelMetric } from '../types/api'

const a = (target: string, issue = '2026-05-01T00:00:00.000000+00:00'): ForecastAvailability => ({ region_name: 'FRI', region_id: 1, model_id: 'ridge_regression', model_display_name: 'Ridge', forecast_horizon_hours: 24, forecast_issue_time_utc: issue, target_acquisition_time_utc: target, available_grid_cells: 1, total_assigned_grid_cells: 1, missing_grid_cells: 0, coverage_pct: 100, status: 'archived_validation_forecast' })
describe('scientific display utilities', () => {
  it('preserves exact issue and target timestamp strings in availability keys', () => {
    const item = a('2026-05-17T05:17:34.218000+00:00', '2026-05-16T05:17:34.218000+00:00')
    expect(availabilityKey(item)).toBe('2026-05-17T05:17:34.218000+00:00|2026-05-16T05:17:34.218000+00:00')
  })
  it('keeps a valid selection, prefers the recommended scenario, and never invents a combination', () => {
    const list = [a('2026-05-01T00:00:00+00:00'), a('2026-05-17T05:17:34.218000+00:00')]
    expect(selectAvailability(list, availabilityKey(list[0]))).toBe(availabilityKey(list[0]))
    expect(selectAvailability(list, '', '2026-05-17T05:17:34.218000+00:00')).toBe(availabilityKey(list[1]))
    expect(selectAvailability([], '')).toBe('')
  })
  it('joins grid values by authoritative grid_id and leaves missing cells null', () => {
    const geometry = { type: 'FeatureCollection', features: [{ type: 'Feature', properties: { grid_id: 'G1' }, geometry: { type: 'Point', coordinates: [0, 0] } }, { type: 'Feature', properties: { grid_id: 'G2' }, geometry: { type: 'Point', coordinates: [0, 0] } }] } as FeatureCollection
    const values = joinValuesByGridId(geometry, [{ grid_id: 'G2', value: -0.25 }])
    expect(values.get('G1')).toBeNull(); expect(values.get('G2')).toBe(-0.25)
  })
  it('handles constant, empty, negative-index, and zero-centred error scales', () => {
    expect(range([], 'lst')).toEqual([0, 1])
    expect(range([5, 5], 'lst')[0]).toBeLessThan(5)
    expect(colorFor(-0.4, 'ndwi')).toMatch(/^#[0-9a-f]{6}$/i)
    const errorRange = range([-2, 1], 'error'); expect(errorRange).toEqual([-2, 2])
    expect(colorFor(0, 'error', errorRange)).toBe('#f8fafc')
  })
  it('sorts model metrics with negative values and absolute-bias preference', () => {
    const rows = [{ model_name: 'negative-r2', R2: -1, MAE_Celsius: 2, bias_pred_minus_actual_Celsius: -0.1 }, { model_name: 'positive-r2', R2: 0.7, MAE_Celsius: 3, bias_pred_minus_actual_Celsius: 0.2 }] as ModelMetric[]
    expect(sortMetrics(rows, 'R2')[0].model_name).toBe('positive-r2')
    expect(sortMetrics(rows, 'MAE_Celsius')[0].model_name).toBe('negative-r2')
    expect(sortMetrics(rows, 'bias_pred_minus_actual_Celsius')[0].model_name).toBe('negative-r2')
  })
})
