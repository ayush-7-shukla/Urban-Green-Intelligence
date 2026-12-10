import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Download, Leaf, Sprout } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api/endpoints'
import { PageHeader, MetricCard, SectionCard, SelectField, DataBadge, InfoNote } from '../components/common/UI'
import { EmptyState, ErrorState, LoadingState } from '../components/common/States'
import { GridMap } from '../components/maps/Maps'
import { DistributionChart } from '../components/charts/Charts'
import type { ScaleMode } from '../utils/colors'
import { count, number, percent, slug, downloadCsv } from '../utils/format'
import { joinValuesByGridId } from '../utils/scientific'

const regions = [{ value: 'fri', label: 'FRI' }, { value: 'clock_tower', label: 'Clock Tower' }, { value: 'isbt', label: 'ISBT' }, { value: 'rajpur', label: 'Rajpur' }, { value: 'clement_town', label: 'Clement Town' }, { value: 'rispana', label: 'Rispana' }]
const indices = [{ value: 'NDVI', label: 'NDVI · vegetation greenness' }, { value: 'NDBI', label: 'NDBI · built-up/bare spectral signal' }, { value: 'NDWI', label: 'NDWI · water-related spectral signal' }]
const interpretations: Record<string, string> = { NDVI: 'Normalized Difference Vegetation Index. Indicates spectral vegetation greenness; it is not a tree-canopy percentage.', NDBI: 'Normalized Difference Built-up Index. Indicates spectral characteristics associated with built-up or bare surfaces; it is not exact building coverage.', NDWI: 'Normalized Difference Water Index using the project green and near-infrared formulation. It is not a direct soil-moisture measurement.' }

export default function VegetationPage() {
  const [params, setParams] = useSearchParams()
  const [region, setRegion] = useState(params.get('region') || 'fri'), [index, setIndex] = useState(params.get('index') || 'NDVI'), [date, setDate] = useState(params.get('date') || ''), [gridId, setGridId] = useState('')
  const dates = useQuery({ queryKey: ['vegetation-dates', region], queryFn: ({ signal }) => api.vegetationAvailability(region, signal) })
  const options = dates.data?.data ?? []
  useEffect(() => { if (options.some(x => x.observation_date === date)) return; setDate(options.at(-1)?.observation_date ?? '') }, [options, date])
  useEffect(() => { const q = new URLSearchParams(params); q.set('region', region); q.set('index', index); if (date) q.set('date', date); setParams(q, { replace: true }) }, [region, index, date])
  const veg = useQuery({ queryKey: ['vegetation-map', region, date, index], queryFn: ({ signal }) => api.vegetationMap(region, date, index, signal), enabled: Boolean(date) })
  const geometry = useQuery({ queryKey: ['grid-geometry', region], queryFn: ({ signal }) => api.gridGeo(region, signal), staleTime: Infinity })
  const boundaries = useQuery({ queryKey: ['region-geometry'], queryFn: ({ signal }) => api.regionGeo(signal), staleTime: Infinity })
  const allSummary = useQuery({ queryKey: ['vegetation-summary', region], queryFn: ({ signal }) => api.vegetationSummary(region, signal) })
  const cells = veg.data?.data.cells ?? []
  const valueMap = useMemo(() => geometry.data ? joinValuesByGridId(geometry.data, cells.map(x => ({ grid_id: x.grid_id, value: x.value }))) : new Map<string, number | null>(), [cells, geometry.data])
  const numeric = cells.flatMap(x => typeof x.value === 'number' && Number.isFinite(x.value) ? [x.value] : [])
  const mean = numeric.length ? numeric.reduce((a, b) => a + b, 0) / numeric.length : null
  const sorted = [...numeric].sort((a, b) => a - b), median = sorted.length ? sorted[Math.floor(sorted.length / 2)] : null
  const activeMode = index.toLowerCase() as ScaleMode
  return <div className="page-stack">
    <PageHeader eyebrow="SATELLITE VEGETATION OBSERVATIONS" title="Vegetation Monitoring" subtitle="Explore quality-passing Sentinel-2 spectral indices across the permanent study grid." action={<DataBadge tone="green">Accepted observations</DataBadge>} />
    <SectionCard className="filter-card"><div className="filter-grid three"><SelectField label="Study region" value={region} onChange={v => { setRegion(v); setGridId('') }} options={regions} /><SelectField label="Observation date" value={date} onChange={v => { setDate(v); setGridId('') }} disabled={!options.length} options={options.map(x => ({ value: x.observation_date, label: `${x.observation_date} · ${x.accepted_grid_cells} cells` }))} /><SelectField label="Index" value={index} onChange={setIndex} options={indices} /></div><div className="filter-foot"><span><Leaf size={14} /> Dates are filtered to actual accepted regional observations.</span><span className="subtle-text">Available acquisitions: {count(options.length)}</span></div></SectionCard>
    {dates.isLoading && <LoadingState label="Loading accepted acquisition dates…" />}{dates.isError && <ErrorState error={dates.error} retry={() => dates.refetch()} />}{!dates.isLoading && !dates.isError && !options.length && <EmptyState>No accepted observations for this region.</EmptyState>}
    {date && <>
      {veg.isLoading ? <LoadingState label="Loading selected index values…" /> : veg.isError ? <ErrorState error={veg.error} retry={() => veg.refetch()} /> : veg.data && <>
        <div className="metric-grid vegetation-kpis"><MetricCard label={`Mean ${index}`} value={number(mean, 3)} caption="Selected available grid cells" icon={<Sprout size={17} />} /><MetricCard label="Observed range" value={`${number(numeric.length ? Math.min(...numeric) : null, 3)} to ${number(numeric.length ? Math.max(...numeric) : null, 3)}`} caption={`Median ${number(median, 3)} · unitless`} icon={<Leaf size={17} />} /><MetricCard label="Grid coverage" value={percent(veg.data.data.coverage.coverage_pct)} caption={`${count(cells.length)} available · ${count(veg.data.data.coverage.missing_grid_cells)} no-data`} icon={<GridIcon />} /><MetricCard label="Valid cells" value={`${count(cells.length)} / ${count(veg.data.data.coverage.expected_grid_cells)}`} caption={`${date} · quality passed`} icon={<DataIcon />} /></div>
        <div className="map-analysis-grid"><SectionCard title={`${index} spatial distribution`} subtitle={`${region.replaceAll('_', ' ')} · ${date} · join by grid_id`} className="map-card">{geometry.isLoading ? <LoadingState label="Loading permanent grid geometry…" /> : geometry.isError ? <ErrorState error={geometry.error} retry={() => geometry.refetch()} /> : geometry.data && <GridMap geometry={geometry.data} boundaries={boundaries.data} values={valueMap} mode={activeMode} selectedId={gridId} resetKey={slug(region)} onSelect={setGridId} ariaLabel={`${index} vegetation grid observations`} />}<div className="map-disclaimer"><span><i className="swatch no-data" /> No accepted observation</span><span>Missing cells remain no-data, not a zero index.</span></div></SectionCard><div className="vegetation-side"><SectionCard title="Selected-cell observation" subtitle={gridId ? gridId : 'Choose a grid cell on the map'} className="cell-observation"><div className="veg-selected-value">{gridId ? number(valueMap.get(gridId), 3) : '—'}<small>{index} · unitless</small></div><div className="detail-row"><span>Observation date</span><b>{date}</b></div><div className="detail-row"><span>Quality</span><b>{gridId && cells.find(x => x.grid_id === gridId)?.quality_pass ? 'Passed' : gridId ? 'Not available' : 'Select a cell'}</b></div><div className="detail-row"><span>Valid fraction</span><b>{gridId ? percent((cells.find(x => x.grid_id === gridId)?.valid_fraction ?? 0) * 100) : '—'}</b></div><button disabled={!cells.length} className="button button-secondary button-small" onClick={() => downloadCsv(`ugi_${index.toLowerCase()}_${date}.csv`, cells)}><Download size={14} /> Export selected observation</button></SectionCard><details className="progressive-detail"><summary>Index distribution</summary><SectionCard title="Index distribution" subtitle={`n = ${count(numeric.length)} grid observations`}><DistributionChart values={numeric} unit={index} /></SectionCard></details></div></div>
        <details className="progressive-detail"><summary>Index meaning and scientific notes</summary><SectionCard title="Index interpretation" className="interpretation-card"><p>{interpretations[index]}</p><InfoNote>{veg.data.data.index_interpretation}. Values are unitless spectral indices and should not be read as percentages or direct ground measurements.</InfoNote></SectionCard></details>
      </>}
    </>}
    {allSummary.data && <div className="subtle-meta"><span>Prepared acquisition records available for {region.replaceAll('_', ' ')}: {count(allSummary.data.data.length)}</span><span>Cutoff before 25 May 2026 UTC · locked test remains excluded</span></div>}
  </div>
}
function GridIcon() { return <MapPinIcon /> }
function MapPinIcon() { return <Leaf size={17} /> }
function DataIcon() { return <Sprout size={17} /> }
