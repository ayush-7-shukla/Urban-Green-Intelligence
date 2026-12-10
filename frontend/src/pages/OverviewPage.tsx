import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ArrowRight, Leaf, MapPinned, ThermometerSun } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api/endpoints'
import { ErrorState, LoadingState } from '../components/common/States'
import { MetricCard, SectionCard } from '../components/common/UI'
import { StudyRegionMap } from '../components/maps/Maps'
import { count, localTime, number, percent } from '../utils/format'

const names: Record<string, string> = { fri: 'FRI', clock_tower: 'Clock Tower', isbt: 'ISBT', rajpur: 'Rajpur', clement_town: 'Clement Town', rispana: 'Rispana' }
export default function OverviewPage() {
  const [searchParams] = useSearchParams()
  const [region, setRegion] = useState(searchParams.get('region') || 'clement_town')
  const regions = useQuery({ queryKey: ['regions'], queryFn: ({ signal }) => api.regions(signal), staleTime: Infinity })
  const boundaries = useQuery({ queryKey: ['region-geometry'], queryFn: ({ signal }) => api.regionGeo(signal), staleTime: Infinity })
  const availability = useQuery({ queryKey: ['heat-risk-availability', region, 'ridge_regression', 24], queryFn: ({ signal }) => api.heatRiskAvailability({ region, model: 'ridge_regression', horizon_hours: 24 }, signal) })
  const choices = availability.data?.data ?? []
  const [selection, setSelection] = useState('')
  useEffect(() => {
    if (choices.some(row => `${row.target_acquisition_time_utc}|${row.forecast_issue_time_utc}` === selection)) return
    const target = choices.find(row => row.target_acquisition_time_utc.startsWith('2026-05-17')) ?? choices.at(-1)
    setSelection(target ? `${target.target_acquisition_time_utc}|${target.forecast_issue_time_utc}` : '')
  }, [choices, selection])
  const chosen = choices.find(row => `${row.target_acquisition_time_utc}|${row.forecast_issue_time_utc}` === selection)
  const filter = chosen ? { region, model: 'ridge_regression', horizon_hours: 24, target_acquisition_time_utc: chosen.target_acquisition_time_utc, forecast_issue_time_utc: chosen.forecast_issue_time_utc } : null
  const heat = useQuery({ queryKey: ['heat-risk-overview', region, selection], queryFn: ({ signal }) => api.heatRiskSummary(filter!, signal), enabled: Boolean(filter) })
  const vegetationDates = useQuery({ queryKey: ['vegetation-dates-overview', 'fri'], queryFn: ({ signal }) => api.vegetationAvailability('fri', signal), staleTime: Infinity })
  const vegDate = vegetationDates.data?.data.at(-1)?.observation_date ?? ''
  const vegetation = useQuery({ queryKey: ['vegetation-overview', 'fri', vegDate], queryFn: ({ signal }) => api.vegetationMap('fri', vegDate, 'NDVI', signal), enabled: Boolean(vegDate) })
  const vegCells = vegetation.data?.data.cells ?? []
  const validVeg = vegCells.flatMap(cell => typeof cell.value === 'number' && Number.isFinite(cell.value) ? [cell.value] : [])
  const vegMean = validVeg.length ? validVeg.reduce((sum, value) => sum + value, 0) / validVeg.length : null
  const data = heat.data?.data
  const total = data?.counts.classified_cells || 1
  const regionName = names[region] ?? region
  if (regions.isLoading || boundaries.isLoading) return <LoadingState label="Loading study overview…" />
  if (regions.isError || boundaries.isError) return <ErrorState error={regions.error || boundaries.error} retry={() => { regions.refetch(); boundaries.refetch() }} />
  return <div className="page-stack overview-minimal">
    <div className="overview-welcome"><div><span className="eyebrow">URBAN GREEN INTELLIGENCE · DEHRADUN</span><h1>See where the surface is warmer.</h1><p>Explore archived surface heat-risk categories and satellite vegetation observations across six study regions.</p></div><Link to={`/heat-risk?region=${region}`} className="button button-primary">Open Heat Risk Forecast <ArrowRight size={16} /></Link></div>
    <div className="metric-grid overview-minimal-kpis">
      <MetricCard label="Study regions" value="6" caption="Across Dehradun" icon={<MapPinned size={18} />} />
      <MetricCard label="Monitored grid cells" value="2,400" caption="Authoritative 100 m grid" icon={<MapPinned size={18} />} />
      <MetricCard label="Selected forecast coverage" value={data ? percent(data.coverage.classification_coverage_pct) : availability.isLoading ? '…' : 'Unavailable'} caption={data ? `${regionName} · Ridge · 24 h` : 'Select a region below'} icon={<ThermometerSun size={18} />} />
      <MetricCard label="Vegetation snapshot · FRI" value={vegDate || 'Loading'} caption={vegDate ? `NDVI · ${vegDate} · ${count(vegCells.length)} cells` : 'No accepted observation'} icon={<Leaf size={18} />} />
    </div>

    <div className="overview-minimal-grid">
      <SectionCard title="Heat Risk Forecast" subtitle={data ? `${data.region} · Ridge Regression · 24-hour horizon · target ${localTime(data.target_acquisition_time_utc)} IST` : 'Archived validation example'} action={<Link className="plain-link" to={`/heat-risk?region=${region}`}>Open forecast <ArrowRight size={14} /></Link>} className="overview-risk-card">
        {heat.isLoading || availability.isLoading ? <LoadingState label="Loading archived heat-risk summary…" /> : heat.isError ? <ErrorState error={heat.error} retry={() => heat.refetch()} /> : data && <>
          <div className="overview-risk-counts"><div className="low"><span>Low</span><strong>{count(data.counts.low)}</strong></div><div className="moderate"><span>Moderate</span><strong>{count(data.counts.moderate)}</strong></div><div className="high"><span>High</span><strong>{count(data.counts.high)}</strong></div></div>
          <div className="overview-risk-bar" role="img" aria-label={`Category distribution: ${data.counts.low} low, ${data.counts.moderate} moderate, ${data.counts.high} high`}><i className="low" style={{ width: `${data.counts.low / total * 100}%` }} /><i className="moderate" style={{ width: `${data.counts.moderate / total * 100}%` }} /><i className="high" style={{ width: `${data.counts.high / total * 100}%` }} /></div>
          <div className="overview-risk-scope"><span>{count(data.counts.classified_cells)} of {count(data.counts.total_assigned_grid_cells)} assigned cells classified</span><span>{data.season} seasonal thresholds</span></div>
          <p className="overview-scope-note">Relative surface heat risk from predicted Landsat surface temperature. Not a human health-risk score.</p>
        </>}
      </SectionCard>
      <SectionCard title="Study regions" subtitle="Select a boundary to update the archived heat-risk summary." className="overview-region-card"><div className="overview-map-wrap"><StudyRegionMap data={boundaries.data!} selectedSlug={region} onSelect={setRegion} /></div><div className="overview-region-links">{(regions.data?.data ?? []).map(item => <button key={item.region_slug} className={region === item.region_slug ? 'active' : ''} onClick={() => setRegion(item.region_slug)}>{item.region_name}<small>{item.grid_cell_count}</small></button>)}</div></SectionCard>
    </div>
    <SectionCard title="Vegetation snapshot" subtitle={`NDVI indicates spectral vegetation greenness · FRI · ${vegDate || 'selected observation date'}`} action={<Link className="plain-link" to="/vegetation?region=fri">Open vegetation monitoring <ArrowRight size={14} /></Link>} className="overview-vegetation-card">
      {vegetation.isLoading ? <LoadingState label="Loading accepted NDVI observation…" /> : vegetation.isError ? <ErrorState error={vegetation.error} retry={() => vegetation.refetch()} /> : <div className="overview-veg-summary"><div><span>Mean NDVI</span><strong>{number(vegMean, 3)}</strong></div><div><span>Grid coverage</span><strong>{percent(vegetation.data?.data.coverage.coverage_pct)}</strong></div><div><span>Observation date</span><strong>{vegDate || 'Unavailable'}</strong></div><span className="overview-veg-note">NDVI is not an exact vegetation coverage percentage.</span></div>}
    </SectionCard>
  </div>
}
