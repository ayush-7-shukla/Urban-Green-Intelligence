import { afterEach, describe, expect, it, vi } from 'vitest'
import { qs, request } from './client'
afterEach(() => vi.unstubAllGlobals())
describe('API client', () => {
  it('encodes exact timezone-aware timestamps without date truncation', () => {
    const target = '2026-05-17T05:17:34.218000+00:00'
    const query = qs({ target_acquisition_time_utc: target })
    expect(new URLSearchParams(query).get('target_acquisition_time_utc')).toBe(target)
  })
  it('parses a successful API response', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: 'success', data: { ready: true } }), { status: 200 })))
    await expect(request<{ status: string; data: { ready: boolean } }>('/ready')).resolves.toMatchObject({ data: { ready: true } })
  })
  it('normalizes structured API errors', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: 'error', error: { code: 'FORECAST_NOT_AVAILABLE', message: 'No matching selection.' } }), { status: 404 })))
    await expect(request('/forecasts/map')).rejects.toMatchObject({ code: 'FORECAST_NOT_AVAILABLE', status: 404 })
  })
})
