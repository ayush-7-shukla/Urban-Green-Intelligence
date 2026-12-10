import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { BarChart3, BookOpen, Cpu, ThermometerSun } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api/endpoints'
import { DataBadge, PageHeader, SectionCard, SelectField } from '../components/common/UI'
import { ErrorState, LoadingState } from '../components/common/States'
import { number } from '../utils/format'
import ModelAnalyticsPage from './ModelAnalyticsPage'
import PredictionLabPage from './PredictionLabPage'
import ForecastPage from './ForecastPage'

type ResearchTab = 'regression' | 'heat-risk' | 'ai-lab' | 'forecast-details'
const tabs: Array<{ id: ResearchTab; label: string; icon: typeof BarChart3 }> = [
  { id: 'regression', label: 'Regression Evaluation', icon: BarChart3 },
  { id: 'heat-risk', label: 'Heat Risk Evaluation', icon: ThermometerSun },
  { id: 'ai-lab', label: 'AI Prediction Lab', icon: Cpu },
  { id: 'forecast-details', label: 'Archived LST Details', icon: BookOpen },
]
const models = ['historical_climatology', 'persistence', 'linear_regression', 'ridge_regression', 'random_forest', 'xgboost']
const names: Record<string, string> = { historical_climatology: 'Historical Climatology', persistence: 'Persistence', linear_regression: 'Linear Regression', ridge_regression: 'Ridge Regression', random_forest: 'Random Forest', xgboost: 'XGBoost' }
const metric = (value: unknown) => typeof value === 'number' && Number.isFinite(value) ? number(value, 3) : 'Unavailable'

function HeatRiskEvaluation() {
  const [model, setModel] = useState('xgboost')
  const thresholds = useQuery({ queryKey: ['heat-risk-thresholds'], queryFn: ({ signal }) => api.heatRiskThresholds(signal), staleTime: Infinity })
  const metrics = useQuery({ queryKey: ['heat-risk-metrics', 'overall'], queryFn: ({ signal }) => api.heatRiskMetrics({ scope: 'overall' }, signal) })
  const acquisitionBalanced = useQuery({ queryKey: ['heat-risk-metrics', 'acquisition-balanced'], queryFn: ({ signal }) => api.heatRiskMetrics({ scope: 'acquisition_balanced' }, signal) })
  const confusion = useQuery({ queryKey: ['heat-risk-confusion', model], queryFn: ({ signal }) => api.heatRiskConfusion({ scope: 'overall', model }, signal) })
  if (thresholds.isLoading || metrics.isLoading || acquisitionBalanced.isLoading) return <LoadingState label="Loading frozen heat-risk evaluation…" />
  if (thresholds.isError || metrics.isError || acquisitionBalanced.isError) return <ErrorState error={thresholds.error || metrics.error || acquisitionBalanced.error} retry={() => { thresholds.refetch(); metrics.refetch(); acquisitionBalanced.refetch() }} />
  const seasons = thresholds.data?.data.seasons ?? []
  const overall = (metrics.data?.data as { metrics?: Array<Record<string, unknown>> } | undefined)?.metrics ?? []
  const balanced = (acquisitionBalanced.data?.data as { metrics?: Array<Record<string, unknown>> } | undefined)?.metrics ?? []
  const rows = confusion.data?.data.confusion_matrix_cells as Array<Record<string, unknown>> | undefined
  const matrix = ['low', 'moderate', 'high'].map(actual => ({ actual, counts: ['low', 'moderate', 'high'].map(predicted => Number(rows?.find(row => row.observed_category === actual && row.predicted_category === predicted)?.count ?? 0)) }))
  return <div className="research-tab-content">
    <div className="heat-research-note"><strong>Frozen reference</strong><span>Cutoff {thresholds.data?.data.reference_cutoff_utc} · shared seasonal thresholds · validation only · 7 independent target acquisitions</span></div>
    <SectionCard title="Seasonal historical thresholds" subtitle="Thresholds were frozen before validation classifications; summer support is insufficient."><div className="table-scroll"><table className="data-table"><thead><tr><th>Season</th><th>Reference support</th><th>P50</th><th>P90</th><th>Status</th></tr></thead><tbody>{seasons.map(row => { const support = row.support as Record<string, unknown>; return <tr key={String(row.season)}><td><strong>{String(row.season)}</strong></td><td>{String(support.distinct_acquisitions)} acquisitions · {String(support.distinct_grid_cells)} grids · {number(Number(support.accepted_grid_acquisition_observations), 0)} observations</td><td>{typeof row.p50_celsius === 'number' ? `${number(row.p50_celsius, 2)} °C` : 'Unavailable'}</td><td>{typeof row.p90_celsius === 'number' ? `${number(row.p90_celsius, 2)} °C` : 'Unavailable'}</td><td>{String(row.threshold_status).replaceAll('_', ' ')}</td></tr> })}</tbody></table></div></SectionCard>
    <SectionCard title="Validation metrics by forecasting method" subtitle="All six methods use the same frozen thresholds; class metrics with undefined denominators are unavailable."><div className="table-scroll"><table className="data-table"><thead><tr><th>Method</th><th>Accuracy</th><th>Balanced accuracy</th><th>Macro F1</th><th>Weighted F1</th><th>High precision</th><th>High recall</th><th>Acquisitions</th></tr></thead><tbody>{overall.map(row => <tr key={String(row.model_name)}><td><strong>{names[String(row.model_name)] ?? String(row.model_name)}</strong></td><td>{metric(row.accuracy)}</td><td>{metric(row.balanced_accuracy)}</td><td>{metric(row.macro_f1)}</td><td>{metric(row.weighted_f1)}</td><td>{metric(row.high_category_precision)}</td><td>{metric(row.high_category_recall)}</td><td>{String(row.unique_target_acquisitions)}</td></tr>)}</tbody></table></div></SectionCard>
    <div className="two-col-grid"><SectionCard title="Acquisition-balanced metrics" subtitle="Each target acquisition contributes one metric row before averaging."><div className="table-scroll"><table className="data-table"><thead><tr><th>Method</th><th>Accuracy</th><th>Balanced accuracy</th><th>Macro F1</th><th>High recall</th></tr></thead><tbody>{balanced.map(row => <tr key={String(row.model_name)}><td>{names[String(row.model_name)] ?? String(row.model_name)}</td><td>{metric(row.accuracy)}</td><td>{metric(row.balanced_accuracy)}</td><td>{metric(row.macro_f1)}</td><td>{metric(row.high_category_recall)}</td></tr>)}</tbody></table></div></SectionCard>
      <SectionCard title="Confusion matrix" subtitle="Rows are observed categories; columns are predicted categories."><SelectField label="Forecasting method" value={model} onChange={setModel} options={models.map(value => ({ value, label: names[value] }))} />{confusion.isLoading ? <LoadingState label="Loading confusion counts…" /> : confusion.isError ? <ErrorState error={confusion.error} retry={() => confusion.refetch()} /> : <><table className="data-table confusion-view"><thead><tr><th>Observed ↓ / Predicted →</th><th>Low</th><th>Moderate</th><th>High</th></tr></thead><tbody>{matrix.map(row => <tr key={row.actual}><th>{row.actual}</th>{row.counts.map((value, index) => <td key={index}>{value.toLocaleString()}</td>)}</tr>)}</tbody></table><details className="progressive-detail"><summary>Compare confusion matrices for all six methods</summary><img className="confusion-figure" src="/heat_risk_confusion_matrix.png" alt="Observed versus predicted relative surface heat categories for all six archived validation methods" /></details></>}</SectionCard></div>
    <details className="research-limitations"><summary>Interpretation and limitations</summary><p>Categories refer to predicted clear-sky daytime Landsat surface temperature, not air temperature or human health outcomes. High-category recall varies substantially by method; Ridge has high precision but misses many observed high-category cells. Validation repeats grid cells across horizons and includes only seven target acquisitions, so this is preliminary descriptive evidence, not final test performance.</p></details>
  </div>
}

export default function ResearchAnalyticsPage() {
  const [search, setSearch] = useSearchParams()
  const requested = search.get('tab') as ResearchTab | null
  const [active, setActive] = useState<ResearchTab>(tabs.some(tab => tab.id === requested) ? requested! : 'regression')
  useEffect(() => {
    if (requested && tabs.some(tab => tab.id === requested)) setActive(requested)
  }, [requested])
  const selectTab = (tab: ResearchTab) => {
    setActive(tab)
    const next = new URLSearchParams(search)
    next.set('tab', tab)
    setSearch(next, { replace: true })
  }
  return <div className="page-stack research-hub">
    <PageHeader eyebrow="ADVANCED TOOLS · OPTIONAL DETAIL" title="Research & Analytics" subtitle="Regression evaluation, heat-risk validation, archived forecasts, and saved-model replay." action={<DataBadge tone="neutral">Validation archive</DataBadge>} />
    <div className="research-tabs" role="tablist" aria-label="Research and analytics sections">{tabs.map(tab => <button key={tab.id} role="tab" aria-selected={active === tab.id} className={active === tab.id ? 'active' : ''} onClick={() => selectTab(tab.id)}><tab.icon size={16} />{tab.label}</button>)}</div>
    {active === 'regression' && <ModelAnalyticsPage />}
    {active === 'heat-risk' && <HeatRiskEvaluation />}
    {active === 'ai-lab' && <PredictionLabPage />}
    {active === 'forecast-details' && <ForecastPage />}
  </div>
}
