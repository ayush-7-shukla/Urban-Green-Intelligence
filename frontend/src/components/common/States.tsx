import { AlertTriangle, LoaderCircle, RefreshCw, Satellite } from 'lucide-react'
import type { ReactNode } from 'react'

export function LoadingPage() { return <div className="loading-page"><div className="spinner" /><span>Loading research workspace…</span></div> }
export function LoadingState({ label = 'Loading verified data…' }: { label?: string }) { return <div className="state-box"><LoaderCircle className="spin" size={20} /><span>{label}</span></div> }
export function ErrorState({ error, retry }: { error?: unknown; retry?: () => void }) {
  const message = error instanceof Error ? error.message : 'The request could not be completed.'
  return <div className="state-box state-error"><AlertTriangle size={20} /><div><strong>Data unavailable</strong><p>{message}</p>{retry && <button className="button button-secondary button-small" onClick={retry}><RefreshCw size={14} /> Retry</button>}</div></div>
}
export function EmptyState({ title = 'No observations available', children }: { title?: string; children?: ReactNode }) { return <div className="state-box state-empty"><Satellite size={21} /><div><strong>{title}</strong>{children && <p>{children}</p>}</div></div> }
export function Skeleton({ className = '' }: { className?: string }) { return <div className={`skeleton ${className}`} aria-label="Loading" /> }
