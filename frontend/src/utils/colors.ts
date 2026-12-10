export type ScaleMode = 'lst' | 'error' | 'ndvi' | 'ndbi' | 'ndwi'
const stops: Record<ScaleMode, [string, string, string]> = {
  lst: ['#fef3a3', '#f97316', '#991b1b'], error: ['#2563eb', '#f8fafc', '#dc2626'],
  ndvi: ['#a16207', '#d9f99d', '#15803d'], ndbi: ['#2563eb', '#f8fafc', '#b45309'], ndwi: ['#92400e', '#f8fafc', '#0284c7'],
}
const hexRgb = (h: string) => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16))
const rgbHex = (a: number[]) => `#${a.map(x => Math.round(x).toString(16).padStart(2, '0')).join('')}`
export function range(values: Array<number | null | undefined>, mode: ScaleMode): [number, number] {
  const valid = values.filter((v): v is number => typeof v === 'number' && Number.isFinite(v))
  if (!valid.length) return mode === 'error' ? [-1, 1] : [0, 1]
  if (mode === 'error') { const m = Math.max(...valid.map(Math.abs)); return m === 0 ? [-1, 1] : [-m, m] }
  const lo = Math.min(...valid), hi = Math.max(...valid)
  if (lo === hi) { const pad = Math.max(Math.abs(lo) * 0.05, 0.01); return [lo - pad, hi + pad] }
  return [lo, hi]
}
export function colorFor(value: number | null | undefined, mode: ScaleMode, bounds = range([value], mode)) {
  if (value == null || !Number.isFinite(value)) return '#cbd5e1'
  const t = Math.max(0, Math.min(1, (value - bounds[0]) / (bounds[1] - bounds[0] || 1)))
  const colors = stops[mode], segment = t <= 0.5 ? 0 : 1, local = t <= 0.5 ? t * 2 : (t - 0.5) * 2
  const a = hexRgb(colors[segment]), b = hexRgb(colors[segment + 1])
  return rgbHex(a.map((x, i) => x + (b[i] - x) * local))
}
export const scaleLabel: Record<ScaleMode, string> = { lst: 'Land surface temperature (°C)', error: 'Prediction − actual (°C)', ndvi: 'NDVI (unitless)', ndbi: 'NDBI (unitless)', ndwi: 'NDWI (unitless)' }
