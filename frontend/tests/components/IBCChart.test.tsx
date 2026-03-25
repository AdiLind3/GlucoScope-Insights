import { render, screen } from '@testing-library/react'
import IBCChart from '@/features/live/IBCChart'

const mockCurve = [
  { timestamp: '2026-03-21T10:00:00', iob_units: 2.3 },
  { timestamp: '2026-03-21T11:00:00', iob_units: 1.1 },
  { timestamp: '2026-03-21T12:00:00', iob_units: 0.2 },
]

test('renders IOB stat chip', () => {
  render(<IBCChart iob={2.3} cob={15} basalRate={1.2} isTempBasal={false} iobCurve={mockCurve} />)
  expect(screen.getByText(/2\.3/)).toBeInTheDocument()
})

test('renders COB stat chip', () => {
  render(<IBCChart iob={2.3} cob={15} basalRate={1.2} isTempBasal={false} iobCurve={mockCurve} />)
  expect(screen.getByText(/15/)).toBeInTheDocument()
})

test('shows temp basal label when is_temp_basal is true', () => {
  render(<IBCChart iob={2.3} cob={15} basalRate={0.8} isTempBasal={true} iobCurve={mockCurve} />)
  expect(screen.getByText(/temp/i)).toBeInTheDocument()
})
