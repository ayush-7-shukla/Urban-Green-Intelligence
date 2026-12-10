import { useMemo, useState } from 'react'
import { Download, History, Info } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api/endpoints'
import { PageHeader, MetricCard, SectionCard, SelectField, DataBadge, InfoNote } from '../components/common/UI'
import { EmptyState, ErrorState, LoadingState } from '../components/common/States'
import { TimeSeriesChart } from '../components/charts/Charts'
import { count, number, percent, downloadCsv } from '../utils/format'

const regions = ['FRI', 'Clock Tower', 'ISBT', 'Rajpur', 'Clement Town', 'Rispana'].map(x => ({ value: x.toLowerCase().replaceAll(' ', '_'), label: x }))
const frequencies = [{ value: 'acquisition', label: 'Acquisition-level' }, { value: 'monthly', label: 'Monthly' }, { value: 'yearly', label: 'Yearly' }, { value: 'seasonal', label: 'Seasonal' }]
const variables = [{ value: 'lst', label: 'Historical Landsat LST' }, { value: 'NDVI', label: 'NDVI' }, { value: 'NDBI', label: 'NDBI' }, { value: 'NDWI', label: 'NDWI' }]
const valKey = (variable: string, frequency: string) => variable === 'lst' ? frequency === 'acquisition' ? 'LST_Celsius_mean' : 'LST_Celsius_mean_equal_acquisition' : `${variable}_${frequency === 'acquisition' ? 'mean' : 'mean_equal_acquisition'}`
export default function HistoricalPage() {
  const [region, setRegion] = useState('clement_town'), [variable, setVariable] = useState('lst'), [frequency, setFrequency] = useState('yearly'), [start, setStart] = useState('2018'), [end, setEnd] = useState('2026')
  const filter = { region, frequency, start_year: Number(start), end_year: Number(end) }
  const history = useQuery({ queryKey: ['historical', variable, region, frequency, start, end], queryFn: ({ signal }) => api.historical(variable === 'lst' ? 'lst' : 'vegetation', filter, signal) })
  const rows = history.data?.data ?? []
  const field = valKey(variable, frequency), entries = rows.map(r => Number(r[field])).filter(Number.isFinite)
  const means = entries.length ? entries.reduce((a, b) => a + b, 0) / entries.length : null
  const totalObs = rows.reduce((a, r) => a + Number(r.contributing_acquisitions ?? (frequency === 'acquisition' ? 1 : 0)), 0)
  const supportMean = rows.length ? rows.reduce((a, r) => a + Number(r.mean_spatial_coverage_pct ?? 0), 0) / rows.length : null
  const yearOptions = Array.from({ length: 9 }, (_, i) => String(2018 + i))
  const sorted = useMemo(() => [...rows].sort((a, b) => {
    const aa = String(a.acquisition_time_utc ?? a.observation_date ?? `${a.year ?? ''}-${String(a.month ?? 1).padStart(2, '0')}-${a.season ?? ''}`)
    const bb = String(b.acquisition_time_utc ?? b.observation_date ?? `${b.year ?? ''}-${String(b.month ?? 1).padStart(2, '0')}-${b.season ?? ''}`)
    return aa.localeCompare(bb)
  }), [rows])
  return <div className="page-stack">
    <PageHeader eyebrow="QUALITY-CONTROLLED SATELLITE HISTORY" title="Historical Analysis" subtitle="Review intermittent satellite acquisitions and acquisition-balanced trends without filling missing periods." action={<DataBadge tone="blue">Cutoff · 25 May 2026 UTC</DataBadge>} />
    <SectionCard className="filter-card"><div className="filter-grid five"><SelectField label="Study region" value={region} onChange={setRegion} options={regions} /><SelectField label="Data variable" value={variable} onChange={setVariable} options={variables} /><SelectField label="Aggregation" value={frequency} onChange={setFrequency} options={frequencies} /><SelectField label="From year" value={start} onChange={v => setStart(v > end ? end : v)} options={yearOptions.filter(y => Number(y) <= Number(end)).map(y => ({ value: y, label: y }))} /><SelectField label="Through year" value={end} onChange={v => setEnd(v < start ? start : v)} options={yearOptions.filter(y => Number(y) >= Number(start)).map(y => ({ value: y, label: y }))} /></div><div className="filter-foot"><span><History size={14} /> Prepared API summaries · no daily interpolation.</span><span className="subtle-text">Timeseries values preserve actual observation support.</span></div></SectionCard>
    {history.isLoading && <LoadingState label="Loading prepared historical summary…" />}{history.isError && <ErrorState error={history.error} retry={() => history.refetch()} />}
    {!history.isLoading && !history.isError && !rows.length && <EmptyState title="No historical periods in this range">Try a different region, variable or year range.</EmptyState>}
    {rows.length > 0 && <>
      <div className="metric-grid historical-kpis"><MetricCard label="Returned periods" value={count(rows.length)} caption={`${frequency} aggregation`} icon={<History size={17} />} /><MetricCard label="Contributing acquisitions" value={count(totalObs)} caption="Actual satellite support" icon={<Info size={17} />} /><MetricCard label="Mean period value" value={`${number(means, variable === 'lst' ? 2 : 3)} ${variable === 'lst' ? '°C' : 'unitless'}`} caption="Unweighted mean of returned period summaries" icon={<Info size={17} />} /><MetricCard label="Mean spatial coverage" value={percent(supportMean)} caption="Across returned summary periods" icon={<Info size={17} />} /></div>
      <SectionCard title={`${variable === 'lst' ? 'Land surface temperature' : variable} trend`} subtitle={`${region.replaceAll('_', ' ')} · ${start}–${end} · ${frequency}`} action={<button className="button button-secondary button-small" onClick={() => downloadCsv(`ugi_historical_${variable}_${region}.csv`, sorted)}><Download size={14} /> Export rows</button>}><TimeSeriesChart rows={sorted as Array<Record<string, unknown>>} valueKey={field} unit={variable === 'lst' ? '°C' : 'unitless'} /><div className="chart-footnote">{frequency === 'acquisition' ? 'Each point is an observed satellite acquisition.' : 'Each period value equally weights its contributing acquisition summaries. Missing periods are not interpolated.'} Landsat LST represents daytime clear-sky surface temperature, not daily air temperature.</div></SectionCard>
      <details className="progressive-detail"><summary>Observation support and period detail</summary>
        {frequency === 'seasonal' && <SectionCard title="Seasonal observation support" subtitle="Project-defined seasonal labels from the prepared summaries"><div className="season-grid">{['Winter', 'Spring', 'Summer', 'Autumn'].map(season => { const matches = rows.filter(r => String(r.season ?? '').toLowerCase() === season.toLowerCase()); const values = matches.flatMap(r => typeof r[field] === 'number' ? [Number(r[field])] : []); return <div className="season-card" key={season}><span>{season}</span><strong>{number(values.length ? values.reduce((a,b) => a+b,0)/values.length : null, 3)}{variable === 'lst' ? ' °C' : ''}</strong><small>{count(matches.reduce((a,r) => a+Number(r.contributing_acquisitions ?? 1),0))} supporting acquisitions</small></div> })}</div></SectionCard>}
        <SectionCard title="Acquisition and coverage detail" subtitle="Actual support available in the selected historical view"><div className="table-scroll"><table className="data-table"><thead><tr><th>Period / acquisition</th><th>Mean value</th><th>Acquisitions</th><th>Mean valid cells</th><th>Coverage</th></tr></thead><tbody>{sorted.map((r,i) => <tr key={`${r.observation_date ?? r.year}-${r.month ?? ''}-${r.season ?? ''}-${i}`}><td>{r.observation_date ?? r.acquisition_time_utc ?? [r.year, r.month, r.season].filter(Boolean).join(' · ')}</td><td>{number(r[field],3)} {variable === 'lst' ? '°C' : ''}</td><td>{count(r.contributing_acquisitions ?? 1)}</td><td>{number(r.mean_acquisition_grid_count,1)}</td><td>{percent(r.mean_spatial_coverage_pct)}</td></tr>)}</tbody></table></div></SectionCard>
      </details>
    </>}
    <InfoNote>Historical products are quality-controlled satellite observations aggregated at regional acquisition level. Clouds, satellite schedules and quality filtering leave gaps. The exclusive 25 May 2026 UTC cutoff protects the locked test period.</InfoNote>
  </div>
}
