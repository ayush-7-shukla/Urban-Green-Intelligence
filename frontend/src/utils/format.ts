export const number = (v: unknown, digits = 2) => typeof v === 'number' && Number.isFinite(v) ? v.toLocaleString('en-IN', { maximumFractionDigits: digits, minimumFractionDigits: digits }) : '—'
export const count = (v: unknown) => typeof v === 'number' && Number.isFinite(v) ? Math.round(v).toLocaleString('en-IN') : '—'
export const celsius = (v: unknown, digits = 2) => typeof v === 'number' && Number.isFinite(v) ? `${number(v, digits)} °C` : '—'
export const percent = (v: unknown, digits = 1) => typeof v === 'number' && Number.isFinite(v) ? `${number(v, digits)}%` : '—'
export const localTime = (v?: string) => v ? new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' }).format(new Date(v)) : '—'
export const dateLabel = (v?: string) => v ? new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeZone: 'UTC' }).format(new Date(`${v.slice(0, 10)}T00:00:00Z`)) : '—'
export const slug = (name: string) => name.toLowerCase().replaceAll(' ', '_')
export function downloadCsv(name: string, rows: Array<Record<string, unknown>>) {
  if (!rows.length) return
  const keys = [...new Set(rows.flatMap(Object.keys))]
  const cell = (v: unknown) => `"${String(v ?? '').replaceAll('"', '""')}"`
  const csv = [keys.map(cell).join(','), ...rows.map(r => keys.map(k => cell(r[k])).join(','))].join('\r\n')
  const link = document.createElement('a'); link.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' })); link.download = name; link.click(); URL.revokeObjectURL(link.href)
}
