export type Envelope<T> = { status: 'success'; data: T; metadata: Record<string, unknown> }
export type ApiErrorBody = { status: 'error'; error: { code: string; message: string; details?: unknown } }
export type Feature = { type: 'Feature'; geometry: GeoJSON.Geometry; properties: Record<string, unknown> }
export type FeatureCollection = { type: 'FeatureCollection'; features: Feature[] }
export type Region = { region_id: number; region_name: string; region_slug: string; grid_cell_count: number; bounds?: number[]; [key: string]: unknown }
export type ForecastAvailability = { region_name: string; region_id: number; model_id: string; model_display_name: string; forecast_horizon_hours: number; forecast_issue_time_utc: string; target_acquisition_time_utc: string; available_grid_cells: number; total_assigned_grid_cells: number; missing_grid_cells: number; coverage_pct: number; status: string }
export type ForecastCell = { grid_id: string; region_name: string; predicted_LST_Celsius: number | null; actual_LST_Celsius_retrospective: number | null; prediction_error_predicted_minus_actual_Celsius: number | null; availability_status: string }
export type ForecastMap = { application_mode: string; region: string; model_id: string; model_display_name: string; forecast_horizon_hours: number; forecast_issue_time_utc: string; target_acquisition_time_utc: string; coverage: { expected_grid_cells: number; available_grid_cells: number; missing_grid_cells: number; coverage_pct: number }; missing_grid_ids: string[]; cells: ForecastCell[] }
export type ForecastSummary = { metrics: { mean_predicted_LST_Celsius: number | null; minimum_predicted_LST_Celsius: number | null; maximum_predicted_LST_Celsius: number | null; median_predicted_LST_Celsius: number | null; standard_deviation_predicted_LST_Celsius: number | null; retrospective_evaluation: { paired_observation_count: number; mean_actual_LST_Celsius: number | null; MAE_Celsius: number | null; RMSE_Celsius: number | null; mean_signed_error_predicted_minus_actual_Celsius: number | null } }; coverage: ForecastMap['coverage']; [key: string]: unknown }
export type GridDetails = { grid_id: string; region_name: string; model_id: string; forecast_horizon_hours: number; forecast_issue_time_utc: string; target_acquisition_time_utc: string; predicted_LST_Celsius: number | null; actual_LST_Celsius_retrospective: number | null; prediction_error_predicted_minus_actual_Celsius: number | null; forecast_time_input_features: Record<string, number | string | null>; [key: string]: unknown }
export type ModelMetric = { model_name: string; records: number; acquisitions: number; MAE_Celsius: number; RMSE_Celsius: number; R2: number | null; bias_pred_minus_actual_Celsius: number; acquisition_balanced_MAE_Celsius: number; within_3C_pct: number; [key: string]: unknown }
export type VegetationCell = { grid_id: string; region_name: string; observation_date: string; index: string; value: number | null; quality_pass: boolean; valid_fraction: number | null }
export type HistoricalRecord = { region_name: string; year?: number; month?: number; season?: string; observation_date?: string; acquisition_time_utc?: string; contributing_acquisitions?: number; mean_acquisition_grid_count?: number; mean_spatial_coverage_pct?: number; [key: string]: string | number | null | undefined }
export type PredictionSample = { record_id: string; grid_id: string; region_name: string; forecast_issue_time: string; target_acquisition_time: string; forecast_horizon_hours: number; model_name: string; predicted_LST_Celsius: number; actual_LST_Celsius: number; signed_error_Celsius: number }
export type HeatCategory = 'low' | 'moderate' | 'high' | 'no_data'
export type HeatRiskCell = {
  grid_id: string
  predicted_LST_Celsius: number | null
  predicted_category: HeatCategory
  classification_status: string
  season: string | null
  p50_celsius: number | null
  p90_celsius: number | null
  observed_LST_Celsius_retrospective: number | null
  observed_category_retrospective: HeatCategory
  prediction_error_predicted_minus_observed_celsius: number | null
  NDVI: number | null
}
export type HeatRiskForecast = {
  application_mode: string
  region: string
  region_id: number
  model_id: string
  model_display_name: string
  forecast_horizon_hours: number
  forecast_issue_time_utc: string
  target_acquisition_time_utc: string
  season: string
  threshold_methodology_version: string
  threshold_status: string
  counts: { total_assigned_grid_cells: number; available_predicted_cells: number; classified_cells: number; unclassified_cells: number; missing_prediction_cells: number; low: number; moderate: number; high: number }
  category_percentages_among_classified_cells: Record<'low' | 'moderate' | 'high', number | null>
  coverage: { grid_coverage_pct: number; classification_coverage_pct: number; denominator: string }
  predicted_lst_summary_celsius: { mean: number | null; minimum: number | null; maximum: number | null }
  cells: HeatRiskCell[]
  actual_is_retrospective_evaluation_only: true
}
export type HeatRiskAvailability = { region_name: string; region_id: number; model_id: string; model_display_name: string; forecast_horizon_hours: number; forecast_issue_time_utc: string; target_acquisition_time_utc: string; season: string; threshold_status: string; available_prediction_cells: number; classified_cells: number; expected_grid_cells: number; classification_coverage_pct: number }
export type HeatRiskThresholds = { methodology_version: string; reference_cutoff_utc: string; season_timezone: string; season_definitions: Record<string, number[]>; seasons: Array<Record<string, unknown>>; limitations: string[] }
export type HeatRiskGridDetail = { grid_id: string; region_name: string; predicted_category: HeatCategory; classification_status: string; predicted_LST_Celsius: number | null; NDVI: number | null; target_acquisition_time_utc: string; technical_details: Record<string, unknown> }
