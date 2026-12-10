import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { EmptyState, ErrorState, LoadingState } from './States'

describe('API states', () => {
  it('renders an actionable backend error', () => {
    render(<ErrorState error={new Error('Backend is unavailable. Start FastAPI.')} />)
    expect(screen.getByText('Data unavailable')).toBeInTheDocument()
    expect(screen.getByText('Backend is unavailable. Start FastAPI.')).toBeInTheDocument()
  })
  it('renders no-data messaging without numeric substitution', () => {
    render(<EmptyState title="No observation for this date">Choose an available acquisition.</EmptyState>)
    expect(screen.getByText('No observation for this date')).toBeInTheDocument()
    expect(screen.queryByText('0')).not.toBeInTheDocument()
  })
  it('renders a visible loading message', () => {
    render(<LoadingState label="Loading observed grid cells…" />)
    expect(screen.getByText('Loading observed grid cells…')).toBeInTheDocument()
  })
})
