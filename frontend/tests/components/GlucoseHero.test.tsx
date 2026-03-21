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
