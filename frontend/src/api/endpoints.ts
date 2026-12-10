import { qs, request } from './client'
import type { Envelope, FeatureCollection, ForecastAvailability, ForecastMap, ForecastSummary, GridDetails, HistoricalRecord, ModelMetric, PredictionSample, Region, VegetationCell } from '../types/api'

export const api = {
  ready: (signal?: AbortSignal) => request<Envelope<Record<string, unknown>>>('/ready', { signal }),
  summary: (signal?: AbortSignal) => request<Envelope<Record<string, unknown>>>('/project/summary', { signal }),
  regions: (signal?: AbortSignal) => request<Envelope<Region[]>>('/project/regions', { signal }),
  regionGeo: (signal?: AbortSignal) => request<FeatureCollection>('/geometry/regions', { signal }),
  gridGeo: (region: string, signal?: AbortSignal) => request<FeatureCollection>(`/geometry/grids?${qs({ region })}`, { signal }),
  availability: (filter: Record<string, string | number | undefined>, signal?: AbortSignal) => request<Envelope<ForecastAvailability[]>>(`/forecasts/availability?${qs(filter)}`, { signal }),
  forecastMap: (filter: Record<string, string | number | undefined>, signal?: AbortSignal) => request<Envelope<ForecastMap>>(`/forecasts/map?${qs(filter)}`, { signal }),
  forecastSummary: (filter: Record<string, string | number | undefined>, signal?: AbortSignal) => request<Envelope<ForecastSummary>>(`/forecasts/summary?${qs(filter)}`, { signal }),
  gridDetails: (id: string, filter: Record<string, string | number | undefined>, signal?: AbortSignal) => request<Envelope<GridDetails>>(`/forecasts/grid/${encodeURIComponent(id)}?${qs(filter)}`, { signal }),
  vegetationAvailability: (region: string, signal?: AbortSignal) => request<Envelope<Array<{ observation_date: string; accepted_grid_cells: number; coverage_pct: number }>>>(`/vegetation/availability?${qs({ region })}`, { signal }),
  vegetationMap: (region: string, date: string, index: string, signal?: AbortSignal) => request<Envelope<{ region_name: string; index: string; observation_date: string; index_interpretation: string; coverage: ForecastMap['coverage']; cells: VegetationCell[] }>>(`/vegetation/map?${qs({ region, observation_date: date, index })}`, { signal }),
  vegetationSummary: (region: string, signal?: AbortSignal) => request<Envelope<HistoricalRecord[]>>(`/vegetation/summary?${qs({ region })}`, { signal }),
  historical: (dataset: 'lst' | 'vegetation', filter: Record<string, string | number>, signal?: AbortSignal) => request<Envelope<HistoricalRecord[]>>(`/historical/${dataset}?${qs(filter)}`, { signal }),
  models: (signal?: AbortSignal) => request<Envelope<Array<Record<string, unknown>>>>('/models', { signal }),
  comparison: (signal?: AbortSignal) => request<{ cohort: Record<string, unknown>; metrics: ModelMetric[] }>('/models/comparison', { signal }),
  phaseComparison: (signal?: AbortSignal) => request<{ results: Array<Record<string, unknown>> }>('/models/phase-comparison', { signal }),
  regionMetrics: (signal?: AbortSignal) => request<{ metrics: Array<Record<string, unknown>> }>('/models/region-metrics', { signal }),
  horizonMetrics: (signal?: AbortSignal) => request<{ metrics: Array<Record<string, unknown>> }>('/models/horizon-metrics', { signal }),
  temporalCv: (signal?: AbortSignal) => request<Record<string, unknown>>('/models/temporal-cv', { signal }),
  features: (model?: string, signal?: AbortSignal) => request<Envelope<Array<Record<string, unknown>>>>(`/models/feature-importance${model ? `?model_id=${encodeURIComponent(model)}` : ''}`, { signal }),
  hyperparameters: (signal?: AbortSignal) => request<Record<string, unknown>>('/models/hyperparameters', { signal }),
  sample: (filter: Record<string, string | number>, signal?: AbortSignal) => request<Envelope<PredictionSample[]>>(`/models/predictions/sample?${qs(filter)}`, { signal }),
  infer: (record_id: string, model_id: string, signal?: AbortSignal) => request<Envelope<Record<string, unknown>>>('/inference/archived', { method: 'POST', body: JSON.stringify({ record_id, model_id }), signal }),
}
