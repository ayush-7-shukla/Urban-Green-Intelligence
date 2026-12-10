import { useMemo } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from 'recharts'
import type { ModelMetric } from '../../types/api'
import { number } from '../../utils/format'

const green = '#15803d', grid = '#e8eeea'
export function ModelComparisonChart({ rows, metric = 'MAE_Celsius' }: { rows: ModelMetric[]; metric?: string }) {
  const data = rows.map(x => ({ name: x.model_name.replaceAll('_', ' '), value: Number(x[metric]), model: x.model_name })).filter(x => Number.isFinite(x.value))
  return <div className="chart-wrap chart-medium"><ResponsiveContainer width="100%" height="100%"><BarChart data={data} layout="vertical" margin={{ left: 16, right: 22, top: 5, bottom: 5 }}><CartesianGrid stroke={grid} horizontal={false} /><XAxis type="number" tick={{ fontSize: 11, fill: '#64748b' }} axisLine={false} tickLine={false} /><YAxis type="category" dataKey="name" width={142} tick={{ fontSize: 11, fill: '#475569' }} axisLine={false} tickLine={false} /><Tooltip formatter={(v) => [number(Number(v), 3), metric.replaceAll('_', ' ')]} contentStyle={{ borderRadius: 10, borderColor: grid }} /><Bar dataKey="value" radius={[0, 5, 5, 0]}>{data.map((d, i) => <Cell key={d.model} fill={d.model === 'historical_climatology' ? '#0f5132' : d.model === 'xgboost' ? '#15803d' : '#83b7a0'} opacity={i > 3 ? 0.82 : 1} />)}</Bar></BarChart></ResponsiveContainer></div>
}
export function PhaseComparisonChart({ rows }: { rows: Array<Record<string, unknown>> }) {
  const data = rows.filter(r => r.phase1_MAE_Celsius != null).map(r => ({ name: String(r.model_name).replaceAll('_', ' '), phase1: Number(r.phase1_MAE_Celsius), phase2: Number(r.phase2_MAE_Celsius) }))
  return <div className="chart-wrap chart-medium"><ResponsiveContainer width="100%" height="100%"><BarChart data={data} margin={{ left: 0, right: 12, top: 15, bottom: 5 }}><CartesianGrid strokeDasharray="3 3" stroke={grid} /><XAxis dataKey="name" tick={{ fontSize: 10 }} interval={0} angle={-12} textAnchor="end" height={55} /><YAxis tick={{ fontSize: 11 }} unit="°C" /><Tooltip formatter={(v) => [`${number(Number(v), 3)} °C`, 'Validation MAE']} /><Bar dataKey="phase1" name="Phase 1" fill="#94a3b8" radius={[4, 4, 0, 0]} /><Bar dataKey="phase2" name="Phase 2" fill={green} radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></div>
}
export function DistributionChart({ values, unit = '°C' }: { values: number[]; unit?: string }) {
  const data = useMemo(() => {
    if (!values.length) return []
    const lo = Math.min(...values), hi = Math.max(...values), bins = 12, width = (hi - lo) / bins || 1
    const out = Array.from({ length: bins }, (_, i) => ({ bin: `${number(lo + i * width, 1)}–${number(i === bins - 1 ? hi : lo + (i + 1) * width, 1)}`, min: lo + i * width, count: 0 }))
    values.forEach(v => { out[Math.min(bins - 1, Math.floor((v - lo) / width))].count++ })
    return out
  }, [values])
  return <div className="chart-wrap chart-short"><ResponsiveContainer width="100%" height="100%"><BarChart data={data} margin={{ left: -20, right: 5, top: 10, bottom: 12 }}><CartesianGrid strokeDasharray="3 3" stroke={grid} /><XAxis dataKey="bin" tick={{ fontSize: 9 }} angle={-25} textAnchor="end" height={43} /><YAxis tick={{ fontSize: 10 }} /><Tooltip formatter={(v) => [v, 'Grid cells']} labelFormatter={x => `${x} ${unit}`} /><Bar dataKey="count" fill="#22a05b" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></div>
}
export function TimeSeriesChart({ rows, valueKey, unit }: { rows: Array<Record<string, unknown>>; valueKey: string; unit: string }) {
  const data = rows.map(r => ({ ...r, chartDate: String(r.observation_date ?? (r.year != null ? r.year : r.acquisition_time_utc ?? '')), chartValue: typeof r[valueKey] === 'number' ? r[valueKey] : null })).filter(r => r.chartValue != null)
  return <div className="chart-wrap chart-large"><ResponsiveContainer width="100%" height="100%"><LineChart data={data} margin={{ left: 0, right: 20, top: 14, bottom: 4 }}><CartesianGrid strokeDasharray="3 3" stroke={grid} /><XAxis dataKey="chartDate" tick={{ fontSize: 10 }} minTickGap={28} /><YAxis tick={{ fontSize: 10 }} width={54} /><Tooltip formatter={v => [`${number(Number(v), 3)} ${unit}`, 'Acquisition-balanced mean']} /><Line type="linear" dataKey="chartValue" stroke={green} strokeWidth={2.4} dot={{ r: 2.5, fill: green }} activeDot={{ r: 5 }} connectNulls={false} /></LineChart></ResponsiveContainer></div>
}
export function ScatterActualPredicted({ rows }: { rows: Array<{ actual_LST_Celsius: number; predicted_LST_Celsius: number }> }) {
  const pts = rows.map(r => ({ x: r.actual_LST_Celsius, y: r.predicted_LST_Celsius })).filter(p => Number.isFinite(p.x) && Number.isFinite(p.y))
  const lo = Math.min(0, ...pts.map(p => Math.min(p.x, p.y))), hi = Math.max(...pts.map(p => Math.max(p.x, p.y)))
  return <div className="chart-wrap chart-medium"><ResponsiveContainer width="100%" height="100%"><ScatterChart margin={{ left: 8, right: 18, top: 14, bottom: 7 }}><CartesianGrid stroke={grid} /><XAxis type="number" dataKey="x" name="Observed LST" unit="°C" tick={{ fontSize: 10 }} label={{ value: 'Observed LST (°C)', position: 'insideBottom', offset: -3, fontSize: 11 }} /><YAxis type="number" dataKey="y" name="Predicted LST" unit="°C" tick={{ fontSize: 10 }} /><Tooltip formatter={(v) => [`${number(Number(v))} °C`]} /><ReferenceLine segment={[{ x: lo, y: lo }, { x: hi, y: hi }]} stroke="#64748b" strokeDasharray="5 4" /><Scatter data={pts} fill={green} fillOpacity={0.52} name="Sampled validation rows" /></ScatterChart></ResponsiveContainer></div>
}
export function FeatureChart({ rows }: { rows: Array<{ feature: string; importance: number }> }) {
  const data = rows.slice(0, 13).map(x => ({ ...x, label: x.feature.replaceAll('_', ' ') })).reverse()
  return <div className="chart-wrap chart-feature"><ResponsiveContainer width="100%" height="100%"><BarChart data={data} layout="vertical" margin={{ left: 12, right: 20, top: 4, bottom: 4 }}><CartesianGrid stroke={grid} horizontal={false} /><XAxis type="number" tick={{ fontSize: 10 }} /><YAxis type="category" dataKey="label" width={158} tick={{ fontSize: 10 }} /><Tooltip formatter={v => [number(Number(v), 4), 'Saved importance']} /><Bar dataKey="importance" fill="#15803d" radius={[0, 4, 4, 0]} /></BarChart></ResponsiveContainer></div>
}
export function MetricsByGroupChart({ rows, groupKey, metricKey }: { rows: Array<Record<string, unknown>>; groupKey: string; metricKey: string }) {
  const data = rows.map(r => ({ group: String(r[groupKey] ?? ''), value: Number(r[metricKey]), model: String(r.model_name ?? '') })).filter(r => Number.isFinite(r.value))
  const names = [...new Set(data.map(d => d.model))]
  const grouped = [...new Set(data.map(d => d.group))].map(group => Object.fromEntries([['group', group], ...names.map(name => [name, data.find(x => x.group === group && x.model === name)?.value])]))
  const palette = ['#0f5132', '#15803d', '#65a30d', '#0e7490', '#7c3aed', '#d97706']
  return <div className="chart-wrap chart-medium"><ResponsiveContainer width="100%" height="100%"><BarChart data={grouped} margin={{ left: 5, right: 10, top: 10, bottom: 8 }}><CartesianGrid strokeDasharray="3 3" stroke={grid} /><XAxis dataKey="group" tick={{ fontSize: 10 }} interval={0} angle={-12} textAnchor="end" height={54} /><YAxis tick={{ fontSize: 10 }} /><Tooltip formatter={v => [`${number(Number(v), 3)} °C`, 'MAE']} />{names.map((name, index) => <Bar key={name} dataKey={name} name={name.replaceAll('_', ' ')} fill={palette[index % palette.length]} />)}</BarChart></ResponsiveContainer></div>
}
