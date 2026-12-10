import type { ApiErrorBody } from '../types/api'

const configured = import.meta.env.VITE_API_BASE_URL?.trim()
export const API_BASE = (configured || '/api/v1').replace(/\/$/, '')

export class ApiError extends Error {
  status: number
  code: string
  constructor(message: string, status: number, code = 'API_ERROR') { super(message); this.name = 'ApiError'; this.status = status; this.code = code }
}

export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const timeout = AbortSignal.timeout(20_000)
  const signal = options.signal ? AbortSignal.any([options.signal, timeout]) : timeout
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, { ...options, signal, headers: { Accept: 'application/json', ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...options.headers } })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'TimeoutError') throw new ApiError('The local API request timed out. Try again.', 0, 'TIMEOUT')
    throw new ApiError('Backend is unavailable. Start the configured local FastAPI service and retry.', 0, 'BACKEND_UNAVAILABLE')
  }
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    const err = body as ApiErrorBody | null
    throw new ApiError(err?.error?.message || `Request failed (${response.status}).`, response.status, err?.error?.code)
  }
  return body as T
}

export const qs = (params: Record<string, string | number | undefined | null>) => {
  const q = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') q.set(k, String(v)) })
  return q.toString()
}
