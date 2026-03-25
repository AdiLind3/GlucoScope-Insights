import { render, screen } from '@testing-library/react'
import InsightsFeed from '@/features/insights/InsightsFeed'
import type { Pattern } from '@/types/metrics'

const DISMISS_KEY = 'gv-dismissed-insights'
const REMIND_KEY = 'gv-remind-insights'

const pattern: Pattern = {
  pattern_type: 'dawn_phenomenon',
  detected: true,
  confidence: 0.9,
  severity: 'medium',
  evidence: {},
}

beforeEach(() => {
  localStorage.clear()
})

it('renders insight card when pattern is detected and not dismissed', () => {
  render(<InsightsFeed patterns={[pattern]} />)
  expect(screen.getByText(/1 insight/i)).toBeInTheDocument()
})

it('hides insight when dismissed within 24h TTL', () => {
  const stored: Record<string, number> = { dawn_phenomenon: Date.now() }
  localStorage.setItem(DISMISS_KEY, JSON.stringify(stored))
  render(<InsightsFeed patterns={[pattern]} />)
  expect(screen.getByText(/all insights reviewed/i)).toBeInTheDocument()
})

it('hides insight when remind-later set within 24h TTL', () => {
  const stored: Record<string, number> = { dawn_phenomenon: Date.now() }
  localStorage.setItem(REMIND_KEY, JSON.stringify(stored))
  render(<InsightsFeed patterns={[pattern]} />)
  expect(screen.getByText(/all insights reviewed/i)).toBeInTheDocument()
})

it('shows insight again when dismiss TTL has expired', () => {
  const expired = Date.now() - 25 * 60 * 60 * 1000
  const stored: Record<string, number> = { dawn_phenomenon: expired }
  localStorage.setItem(DISMISS_KEY, JSON.stringify(stored))
  render(<InsightsFeed patterns={[pattern]} />)
  expect(screen.getByText(/1 insight/i)).toBeInTheDocument()
})

it('shows empty state when no patterns are detected', () => {
  render(<InsightsFeed patterns={[{ ...pattern, detected: false }]} />)
  expect(screen.getByText(/no patterns detected/i)).toBeInTheDocument()
})
