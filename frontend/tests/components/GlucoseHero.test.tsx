import { render, screen } from '@testing-library/react'
import GlucoseHero from '@/features/live/GlucoseHero'

test('displays glucose value', () => {
  render(<GlucoseHero glucose={142} trend="stable" roc={0.5} ageMin={3} />)
  expect(screen.getByText('142')).toBeInTheDocument()
})

test('displays trend direction text', () => {
  render(<GlucoseHero glucose={142} trend="rising" roc={1.2} ageMin={3} />)
  expect(screen.getByText(/rising/i)).toBeInTheDocument()
})

test('displays age in minutes', () => {
  render(<GlucoseHero glucose={142} trend="stable" roc={0.5} ageMin={4} />)
  expect(screen.getByText(/4 min ago/i)).toBeInTheDocument()
})

// Stale indicator tests.
// ageMin > 10 is stale: red dot present (no animate-live-dot class).
// ageMin <= 10 is live: green dot with animate-live-dot class present.

test('ageMin=11 shows stale red dot', () => {
  const { container } = render(<GlucoseHero glucose={142} trend="stable" roc={0.5} ageMin={11} />)
  expect(container.querySelector('.bg-red-500')).toBeInTheDocument()
})

test('ageMin=10 shows live green dot', () => {
  const { container } = render(<GlucoseHero glucose={142} trend="stable" roc={0.5} ageMin={10} />)
  expect(container.querySelector('.animate-live-dot')).toBeInTheDocument()
})

// Zone label boundary tests — one assert each.

test('glucose=53 renders zone label Severe Low', () => {
  render(<GlucoseHero glucose={53} trend="stable" roc={0} ageMin={3} />)
  expect(screen.getByText('Severe Low')).toBeInTheDocument()
})

test('glucose=54 renders zone label Low not Severe Low', () => {
  render(<GlucoseHero glucose={54} trend="stable" roc={0} ageMin={3} />)
  expect(screen.queryByText('Severe Low')).not.toBeInTheDocument()
})

test('glucose=70 renders zone label In Range', () => {
  render(<GlucoseHero glucose={70} trend="stable" roc={0} ageMin={3} />)
  expect(screen.getByText('In Range')).toBeInTheDocument()
})

test('glucose=181 renders zone label High', () => {
  render(<GlucoseHero glucose={181} trend="stable" roc={0} ageMin={3} />)
  expect(screen.getByText('High')).toBeInTheDocument()
})

test('glucose=251 renders zone label Very High', () => {
  render(<GlucoseHero glucose={251} trend="stable" roc={0} ageMin={3} />)
  expect(screen.getByText('Very High')).toBeInTheDocument()
})
