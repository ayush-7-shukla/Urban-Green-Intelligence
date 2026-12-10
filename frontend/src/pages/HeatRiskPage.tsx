import { useEffect, useState } from 'react'
import { ChevronDown, Info } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api/endpoints'
import { EmptyState, ErrorState, LoadingState } from '../components/common/States'
import { DataBadge, InfoNote, PageHeader, SectionCard, SelectField } from '../components/common/UI'
import { HeatRiskMap, type HeatRiskLayer } from '../components/maps/Maps'
import { count, celsius, localTime, number, percent } from '../utils/format'

const regions = [
  { value: 'clement_town', label: 'Clement Town' }, { value: 'fri', label: 'FRI' },
  { value: 'clock_tower', label: 'Clock Tower' }, { value: 'isbt', label: 'ISBT' },
  { value: 'rajpur', label: 'Rajpur' }, { value: 'rispana', label: 'Rispana' },
]
const models = [
  { value: 'ridge_regression', label: 'Ridge Regression · experimental default' },
  { value: 'historical_climatology', label: 'Historical Climatology · baseline' },
  { value: 'persistence', label: 'Persistence · baseline' },
  { value: 'linear_regression', label: 'Linear Regression' },
  { value: 'random_forest', label: 'Random Forest' },
  { value: 'xgboost', label: 'XGBoost' },
]
const layers: Array<{ value: HeatRiskLayer; label: string }> = [
  { value: 'heat-risk', label: 'Heat Risk · categories' },
  { value: 'predicted-lst', label: 'Predicted LST' },
  { value: 'observed-risk', label: 'Observed Heat Risk · retrospective' },
  { value: 'observed-lst', label: 'Observed LST · retrospective' },
  { value: 'error', label: 'Prediction Error · retrospective' },
]

export default function HeatRiskPage() {
  const [searchParams] = useSearchParams()
  const [region, setRegion] = useState(searchParams.get('region') || 'clement_town')
  const [model, setModel] = useState('ridge_regression')
  const [horizon, setHorizon] = useState(24)
  const [selection, setSelection] = useState('')
  const [layer, setLayer] = useState<HeatRiskLayer>('heat-risk')
  const [gridId, setGridId] = useState('')
  const available = useQuery({ queryKey: ['heat-risk-availability', region, model, horizon], queryFn: ({ signal }) => api.heatRiskAvailability({ region, model, horizon_hours: horizon }, signal) })
  const choices = available.data?.data ?? []
  useEffect(() => {
    if (choices.some(row => `${row.target_acquisition_time_utc}|${row.forecast_issue_time_utc}` === selection)) return
    const preferred = choices.find(row => row.target_acquisition_time_utc.startsWith('2026-05-17')) ?? choices.at(-1)
    setSelection(preferred ? `${preferred.target_acquisition_time_utc}|${preferred.forecast_issue_time_utc}` : '')
    setGridId('')
  }, [choices, selection])
  const chosen = choices.find(row => `${row.target_acquisition_time_utc}|${row.forecast_issue_time_utc}` === selection)
  const filter = chosen ? {
    region, model, horizon_hours: horizon,
    target_acquisition_time_utc: chosen.target_acquisition_time_utc,
    forecast_issue_time_utc: chosen.forecast_issue_time_utc,
  } : null
  const risk = useQuery({ queryKey: ['heat-risk-map', region, model, horizon, selection], queryFn: ({ signal }) => api.heatRiskMap(filter!, signal), enabled: Boolean(filter) })
  const geometry = useQuery({ queryKey: ['grid-geometry', region], queryFn: ({ signal }) => api.gridGeo(region, signal), staleTime: Infinity })
  const boundaries = useQuery({ queryKey: ['region-geometry'], queryFn: ({ signal }) => api.regionGeo(signal), staleTime: Infinity })
  const data = risk.data?.data
  const cells = data?.cells ?? []
  const chosenCell = cells.find(cell => cell.grid_id === gridId)
  const detail = useQuery({ queryKey: ['heat-risk-grid', gridId, region, model, horizon, selection], queryFn: ({ signal }) => api.heatRiskGrid(gridId, filter!, signal), enabled: Boolean(gridId && filter && chosenCell) })
  useEffect(() => {
    if (!cells.length) return
    if (cells.some(cell => cell.grid_id === gridId)) return
    setGridId(cells[0].grid_id)
  }, [cells, gridId])
  const detailFields = detail.data?.data.technical_details ?? {}
  const inputFeatures = (detailFields.forecast_time_input_features ?? {}) as Record<string, unknown>
  const thresholdStatus = data?.threshold_status
  const displayTemperature = (value: unknown) => typeof value === 'number' && Number.isFinite(value) ? celsius(value) : 'Unavailable'

  return <div className="page-stack heat-risk-page">
    <PageHeader eyebrow="ARCHIVED LANDSAT FORECAST · DEHRADUN" title="Heat Risk Forecast" subtitle="Relative surface heat risk — predicted land-surface temperature compared with frozen seasonal history." action={<DataBadge tone="amber">Archived validation example</DataBadge>} />

    <SectionCard className="heat-risk-controls">
      <div className="heat-primary-controls">
        <SelectField label="Study region" value={region} onChange={value => { setRegion(value); setGridId('') }} options={regions} />
        <SelectField label="Forecast horizon" value={String(horizon)} onChange={value => { setHorizon(Number(value)); setGridId('') }} options={[24, 48, 72].map(value => ({ value: String(value), label: `${value} hours` }))} />
        <SelectField label="Available target acquisition" value={selection} onChange={value => { setSelection(value); setGridId('') }} disabled={!choices.length} options={choices.map(row => ({ value: `${row.target_acquisition_time_utc}|${row.forecast_issue_time_utc}`, label: `${row.target_acquisition_time_utc.slice(0, 10)} · ${row.available_prediction_cells}/${row.expected_grid_cells} cells` }))} />
        <SelectField label="Map layer" value={layer} onChange={value => setLayer(value as HeatRiskLayer)} options={layers} />
      </div>
      <details className="heat-advanced-options"><summary><ChevronDown size={15} /> Advanced options <span>Method selection</span></summary><div className="heat-advanced-content"><SelectField label="Forecasting method" value={model} onChange={value => { setModel(value); setGridId('') }} options={models} /><p>Ridge Regression is the experimental demonstration default, not the strongest validation benchmark. Every category is returned by the backend using the same frozen thresholds.</p></div></details>
    </SectionCard>

    {available.isLoading && <LoadingState label="Loading archived forecast availability…" />}
    {available.isError && <ErrorState error={available.error} retry={() => available.refetch()} />}
    {!available.isLoading && !available.isError && !choices.length && <EmptyState title="No archived forecast for this selection">Choose another region, method, or horizon. Only observed archive combinations are offered.</EmptyState>}
    {risk.isLoading && <LoadingState label="Loading backend heat-risk classifications…" />}
    {risk.isError && <ErrorState error={risk.error} retry={() => risk.refetch()} />}
    {data && <>
      <div className="heat-selection-line"><span><strong>{data.region}</strong> · {data.model_display_name} · {data.forecast_horizon_hours} h · target {localTime(data.target_acquisition_time_utc)} IST</span><span>Issue {localTime(data.forecast_issue_time_utc)} IST</span></div>
      <div className="heat-category-kpis">
        <div className="heat-count low"><span>Low</span><strong>{count(data.counts.low)}</strong><small>classified grid cells</small></div>
        <div className="heat-count moderate"><span>Moderate</span><strong>{count(data.counts.moderate)}</strong><small>classified grid cells</small></div>
        <div className="heat-count high"><span>High</span><strong>{count(data.counts.high)}</strong><small>classified grid cells</small></div>
        <div className="heat-count coverage"><span>Classification coverage</span><strong>{percent(data.coverage.classification_coverage_pct)}</strong><small>{count(data.counts.classified_cells)} / {count(data.counts.total_assigned_grid_cells)} assigned cells</small></div>
      </div>
      <div className="heat-layout">
        <SectionCard title={layer === 'heat-risk' ? 'Relative surface heat risk by grid cell' : layers.find(option => option.value === layer)?.label ?? 'Heat-risk map'} subtitle={`${data.region} · ${data.season} · ${count(data.counts.available_predicted_cells)} archived predictions`} className="heat-map-card">
          {geometry.isLoading ? <LoadingState label="Loading authoritative grid geometry…" /> : geometry.isError ? <ErrorState error={geometry.error} retry={() => geometry.refetch()} /> : geometry.data && <HeatRiskMap geometry={geometry.data} boundaries={boundaries.data} cells={cells} layer={layer} onSelect={setGridId} selectedId={gridId} resetKey={`${region}-${selection}`} />}
          <div className="map-disclaimer"><span>Categories and thresholds are supplied by the backend.</span><span>Grid-count percentages are not area percentages.</span></div>
        </SectionCard>
        <SectionCard title="Selected grid cell" subtitle={gridId || 'Select a cell on the map'} className="heat-grid-panel">
          {!gridId || !chosenCell ? <EmptyState title="Select a grid cell">Click any mapped cell to inspect its summary.</EmptyState> : <>
            <div className="heat-grid-summary"><span className={`heat-category-pill ${chosenCell.predicted_category}`}>{chosenCell.predicted_category === 'no_data' ? 'No data' : `${chosenCell.predicted_category} relative surface heat`}</span><strong>{celsius(chosenCell.predicted_LST_Celsius)}</strong><small>Predicted LST · not air temperature</small></div>
            <div className="detail-row"><span>Grid ID</span><b>{gridId}</b></div>
            <div className="detail-row"><span>NDVI</span><b>{number(chosenCell.NDVI, 3)}</b></div>
            <div className="detail-row"><span>Target acquisition</span><b>{localTime(data.target_acquisition_time_utc)} IST</b></div>
            {detail.isLoading && <LoadingState label="Loading selected-cell details…" />}
            {detail.isError && <ErrorState error={detail.error} retry={() => detail.refetch()} />}
            {detail.data && <details className="heat-technical-details"><summary>Technical details</summary>
              <div className="detail-row"><span>Forecast issue time</span><b>{localTime(String(detailFields.forecast_issue_time_utc))} IST</b></div>
              <div className="detail-row"><span>Method / horizon</span><b>{data.model_display_name} · {data.forecast_horizon_hours} h</b></div>
              <div className="detail-row"><span>Season</span><b>{String(detailFields.season)}</b></div>
              <div className="detail-row"><span>Frozen P50</span><b>{displayTemperature(detailFields.p50_celsius)}</b></div>
              <div className="detail-row"><span>Frozen P90</span><b>{displayTemperature(detailFields.p90_celsius)}</b></div>
              <div className="detail-row"><span>Observed category · retrospective</span><b>{String(detailFields.observed_category_retrospective)}</b></div>
              <div className="detail-row"><span>Observed LST · retrospective</span><b>{displayTemperature(detailFields.observed_LST_Celsius_retrospective)}</b></div>
              <div className="detail-row"><span>Prediction error · retrospective</span><b>{displayTemperature(detailFields.prediction_error_predicted_minus_observed_celsius)}</b></div>
              <h4>Forecast-time input features</h4>
              <div className="heat-feature-list">{Object.entries(inputFeatures).map(([key, value]) => <div key={key}><span>{key.replaceAll('_', ' ')}</span><b>{typeof value === 'number' ? number(value, 3) : value == null ? 'Not available' : String(value)}</b></div>)}</div>
              <Link to={`/research?tab=ai-lab&region=${encodeURIComponent(region)}&model_id=${encodeURIComponent(model)}&horizon_hours=${horizon}&grid_id=${encodeURIComponent(gridId)}`} className="plain-link">Open AI Prediction Lab <span>→</span></Link>
            </details>}
          </>}
        </SectionCard>
      </div>
      <details className="heat-method-note"><summary><Info size={15} /> How the categories work</summary><p>Predicted LST below the seasonal P50 is low; P50 inclusive to below P90 is moderate; P90 inclusive and above is high. Thresholds are shared across all six regions and were frozen before validation classification. “Low” is not a medical safety label.</p><div className="heat-threshold-strip">{data.threshold_status === 'available' ? <><span>{data.season} P50 <b>{number(cells.find(cell => cell.p50_celsius != null)?.p50_celsius, 2)} °C</b></span><span>{data.season} P90 <b>{number(cells.find(cell => cell.p90_celsius != null)?.p90_celsius, 2)} °C</b></span></> : <span>This season's reference is unavailable: <b>{thresholdStatus}</b>.</span>}<span>Method: <b>{data.threshold_methodology_version}</b></span></div><Link className="plain-link" to="/research?tab=heat-risk">See validation metrics and methodology <span>→</span></Link></details>
      <InfoNote>Relative surface heat risk based on predicted clear-sky Landsat LST. These categories do not represent air temperature or validated human heat-health risk. This is an archived validation demonstration, not a live forecast.</InfoNote>
    </>}
  </div>
}
