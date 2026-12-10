import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Activity, ArrowRight, ArrowUpRight, BarChart3, Clock3, Leaf, MapPinned, Satellite, Sparkles, ThermometerSun, Trees, Wifi } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api/endpoints'
import type { ModelMetric } from '../types/api'
import { MetricCard, SectionCard, DataBadge } from '../components/common/UI'
import { ErrorState, LoadingState } from '../components/common/States'
import { StudyRegionMap } from '../components/maps/Maps'
import { ModelComparisonChart } from '../components/charts/Charts'
import { count, number } from '../utils/format'

export default function OverviewPage() {
  const summary = useQuery({ queryKey: ['project-summary'], queryFn: ({ signal }) => api.summary(signal) })
  const regions = useQuery({ queryKey: ['regions'], queryFn: ({ signal }) => api.regions(signal) })
  const map = useQuery({ queryKey: ['region-geometry'], queryFn: ({ signal }) => api.regionGeo(signal), staleTime: Infinity })
  const comparison = useQuery({ queryKey: ['model-comparison'], queryFn: ({ signal }) => api.comparison(signal) })
  const historyLST = useQuery({ queryKey: ['historical-lst-count'], queryFn: ({ signal }) => api.historical('lst', { frequency: 'acquisition' }, signal), staleTime: Infinity })
  const [selected, setSelected] = useState('')
  const data = summary.data?.data
  const appData = data?.application_data as Record<string, unknown> | undefined
  const histRows = historyLST.data?.data ?? []
  const lstCellRows = histRows.reduce((sum, row) => sum + Number(row.accepted_rows ?? 0), 0)
  const modelMetrics = useMemo(() => (comparison.data?.metrics ?? []) as ModelMetric[], [comparison.data])
  if (summary.isLoading || regions.isLoading || map.isLoading) return <LoadingState label="Loading verified project overview…" />
  if (summary.isError || regions.isError || map.isError) return <ErrorState error={summary.error || regions.error || map.error} retry={() => { summary.refetch(); regions.refetch(); map.refetch() }} />
  const registered = Array.isArray(data?.forecasting_methods) ? data.forecasting_methods : []
  const overviewActions = [
    { to: '/forecast', title: 'Explore LST forecasts', copy: 'Compare archived surface-temperature scenarios.', icon: ThermometerSun, tint: 'mint' },
    { to: '/vegetation', title: 'Monitor vegetation', copy: 'Explore accepted satellite index observations.', icon: Leaf, tint: 'leaf' },
    { to: '/models', title: 'Compare AI models', copy: 'Review validation metrics and temporal evaluation.', icon: BarChart3, tint: 'violet' },
    { to: '/prediction-lab', title: 'Run archived inference', copy: 'Replay saved models on an approved validation record.', icon: Sparkles, tint: 'amber' },
  ]
  return <div className="page-stack">
    <section className="hero-overview"><div className="hero-copy"><div className="eyebrow light"><span className="pulse-dot" /> SATELLITE-POWERED ENVIRONMENTAL INTELLIGENCE</div><h1>Urban Green<br /><em>Intelligence</em></h1><p>Explore surface temperature, vegetation patterns and archived model results across six Dehradun study regions.</p><div className="hero-meta"><span><MapPinned size={15} /> Dehradun, Uttarakhand</span><span><Clock3 size={15} /> Historical archive through May 2026</span></div></div><div className="hero-orbit"><div className="orbit orbit-one" /><div className="orbit orbit-two" /><div className="hero-satellite"><Satellite size={31} /></div><div className="hero-leaf"><Trees size={28} /></div><div className="hero-tag"><span>100 m</span><small>grid resolution</small></div></div><div className="hero-archive"><Wifi size={14} /> ARCHIVED RESEARCH DATA</div></section>

    <div className="metric-grid overview-kpis"><MetricCard label="Study regions" value={count(data?.study_region_count)} caption="Across Dehradun" icon={<MapPinned size={18} />} /><MetricCard label="Authoritative grid cells" value={count(data?.unique_grid_cell_count)} caption={`${number(data?.nominal_grid_resolution_m, 0)} m nominal resolution`} icon={<Activity size={18} />} /><MetricCard label="Nominal grid area" value={`${number(data?.nominal_total_grid_area_km2, 1)} km²`} caption="24.024 km² source region area" icon={<Trees size={18} />} /><MetricCard label="Forecast methods" value={count(registered.length || data?.forecasting_method_count)} caption={`${count(data?.trained_ML_model_count)} trained ML models`} icon={<BarChart3 size={18} />} /></div>

    <div className="overview-main-grid"><SectionCard title="Study regions" subtitle="Authoritative Google Earth Engine boundaries · WGS84" action={<DataBadge tone="green">6 regions · 2,400 cells</DataBadge>} className="region-panel"><div className="overview-map-wrap">{map.data && <StudyRegionMap data={map.data} selectedSlug={selected} onSelect={setSelected} />}</div><div className="region-list">{(regions.data?.data ?? []).map(region => <div key={region.region_id} className={`region-pill ${selected === region.region_slug ? 'selected' : ''}`}><button type="button" className="region-select" aria-pressed={selected === region.region_slug} onClick={() => setSelected(region.region_slug)}><span className="region-dot" />{region.region_name}<small>{region.grid_cell_count} cells</small></button><Link to={`/forecast?region=${region.region_slug}`} aria-label={`Forecast ${region.region_name}`} title={`Forecast ${region.region_name}`}><ArrowUpRight size={14} /></Link><Link to={`/vegetation?region=${region.region_slug}`} aria-label={`Monitor vegetation ${region.region_name}`} title={`Monitor vegetation ${region.region_name}`}><Leaf size={14} /></Link></div>)}</div></SectionCard>
      <SectionCard title="Validation model performance" subtitle="MAE by method · lower is better" action={<Link className="plain-link" to="/models">Full analysis <ArrowRight size={14} /></Link>} className="overview-chart-panel">{comparison.isLoading ? <LoadingState label="Loading saved validation metrics…" /> : comparison.isError ? <ErrorState error={comparison.error} retry={() => comparison.refetch()} /> : <><ModelComparisonChart rows={modelMetrics} metric="MAE_Celsius" /><div className="model-callouts"><div><span className="callout-mark forest" /><p><strong>Climatology</strong><small>Strongest overall validation benchmark</small></p></div><div><span className="callout-mark leaf" /><p><strong>XGBoost</strong><small>Lowest row-level MAE among trained ML models</small></p></div></div><Link className="button button-secondary full-width" to="/models">Explore model analytics <ArrowRight size={16} /></Link></>}</SectionCard></div>

    <div className="dataset-strip"><div className="dataset-intro"><span className="eyebrow">VERIFIED APPLICATION DATA</span><h2>One shared view of<br />the local environment.</h2><p>Prepared satellite and archived forecast products, joined to the permanent 100 m analysis grid.</p></div><div className="dataset-stats"><div><Leaf size={18} /><strong>{count(appData?.accepted_vegetation_observations)}</strong><span>accepted Sentinel-2 grid observations</span></div><div><ThermometerSun size={18} /><strong>{historyLST.isLoading ? '…' : count(lstCellRows)}</strong><span>accepted historical Landsat grid observations</span></div><div><Activity size={18} /><strong>{count(appData?.archived_validation_prediction_rows)}</strong><span>method-specific validation rows</span></div><div><Clock3 size={18} /><strong>{Array.isArray(data?.forecast_horizons_hours) ? data.forecast_horizons_hours.join(' · ') : '—'} h</strong><span>archived forecast horizons</span></div></div></div>

    <SectionCard title="Research pipeline" subtitle="Verified project sources → prepared local artifacts → dashboard insights" className="pipeline-card"><div className="pipeline-flow">{[{ icon: Satellite, title: 'Satellite & weather', text: 'Sentinel-2 · Landsat 8/9 · ERA5 · ECMWF IFS' }, { icon: Activity, title: 'Quality control', text: 'Cloud, product and availability checks' }, { icon: MapPinned, title: '100 m grid', text: 'Authoritative region and cell geometry' }, { icon: BarChart3, title: 'Prepared analysis', text: 'Historical summaries and saved ML evaluation' }, { icon: Sparkles, title: 'Local dashboard', text: 'Archived maps, model analytics and replay' }].map((s, i, a) => <div className="pipeline-step" key={s.title}><div className="pipeline-icon"><s.icon size={19} /></div><strong>{s.title}</strong><span>{s.text}</span>{i < a.length - 1 && <i className="pipeline-arrow">→</i>}</div>)}</div><p className="pipeline-note">Products were processed upstream and are served from the verified local application package. The dashboard does not query Earth Engine or live weather services.</p></SectionCard>

    <div className="quick-actions">{overviewActions.map(a => <Link to={a.to} className="quick-action" key={a.to}><span className={`quick-icon ${a.tint}`}><a.icon size={19} /></span><div><strong>{a.title}</strong><small>{a.copy}</small></div><ArrowRight size={16} /></Link>)}</div>
    <div className="science-note"><div><span className="eyebrow">SCIENTIFIC SCOPE</span><p>This prototype analyzes daytime clear-sky Landsat land surface temperature and satellite spectral indices. LST is not air temperature or an independently validated human heat-risk measure. Final held-out test data remain locked.</p></div><Link to="/historical">Methodology & history <ArrowUpRight size={14} /></Link></div>
  </div>
}
