import { ArrowRight, Copy, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { GridDetails } from '../../types/api'
import { celsius, localTime, number } from '../../utils/format'

const featureInfo: Record<string, { label: string; unit: string }> = {
  NDVI: { label: 'NDVI', unit: 'unitless' }, NDBI: { label: 'NDBI', unit: 'unitless' }, NDWI: { label: 'NDWI', unit: 'unitless' }, elevation_m: { label: 'Elevation', unit: 'm' },
  previous_LST_Celsius: { label: 'Previous LST', unit: '°C' }, LST_age_days: { label: 'Previous LST age', unit: 'days' }, satellite_index_age_days: { label: 'Satellite index age', unit: 'days' },
  forecast_air_temperature: { label: 'Forecast air temperature', unit: '°C' }, forecast_solar_radiation: { label: 'Solar radiation', unit: 'W/m²' }, forecast_cloud_cover: { label: 'Cloud cover', unit: '%' }, lagged_7day_rainfall_mm: { label: 'Lagged 7-day rainfall', unit: 'mm' }, month: { label: 'Month', unit: 'calendar month' }, forecast_horizon_hours: { label: 'Horizon', unit: 'hours' },
}
export function GridDetailsPanel({ detail, onClose, recordId }: { detail?: GridDetails; onClose: () => void; recordId?: string }) {
  if (!detail) return null
  const copy = () => navigator.clipboard?.writeText(detail.grid_id)
  return <aside className="details-panel" aria-label="Grid cell details"><div className="details-head"><div><span className="eyebrow">GRID CELL</span><h3>{detail.grid_id}</h3><p>{detail.region_name}</p></div><button className="icon-button" onClick={onClose} aria-label="Close grid details"><X size={18} /></button></div>
    <div className="detail-section"><h4>Forecast result</h4><div className="detail-highlight"><span>Predicted LST</span><strong>{celsius(detail.predicted_LST_Celsius)}</strong></div><div className="detail-row"><span>Forecast horizon</span><b>{detail.forecast_horizon_hours} h</b></div><div className="detail-row"><span>Issue time (IST)</span><b>{localTime(detail.forecast_issue_time_utc)}</b></div><div className="detail-row"><span>Target time (IST)</span><b>{localTime(detail.target_acquisition_time_utc)}</b></div></div>
    <div className="detail-section"><h4>Forecast-time input features</h4>{Object.entries(detail.forecast_time_input_features ?? {}).map(([key, value]) => { const meta = featureInfo[key] ?? { label: key.replaceAll('_', ' '), unit: '' }; return <div className="detail-row" key={key}><span>{meta.label}</span><b>{typeof value === 'number' ? `${number(value, 3)} ${meta.unit}` : value ?? 'Not available'}</b></div> })}</div>
    <div className="detail-section retrospective"><h4>Retrospective evaluation</h4><div className="detail-row"><span>Observed LST</span><b>{celsius(detail.actual_LST_Celsius_retrospective)}</b></div><div className="detail-row"><span>Prediction − actual</span><b>{celsius(detail.prediction_error_predicted_minus_actual_Celsius)}</b></div><p>Observed target values are retrospective validation outcomes, not forecast-time inputs.</p></div>
    <div className="details-actions"><button className="button button-secondary button-small" onClick={copy}><Copy size={14} /> Copy grid ID</button>{recordId && <Link className="button button-primary button-small" to={`/prediction-lab?record_id=${encodeURIComponent(recordId)}&model_id=${encodeURIComponent(detail.model_id)}&grid_id=${encodeURIComponent(detail.grid_id)}`}>Open in Prediction Lab <ArrowRight size={14} /></Link>}</div>
  </aside>
}
