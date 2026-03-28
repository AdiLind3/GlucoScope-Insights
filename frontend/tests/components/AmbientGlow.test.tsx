import { render } from '@testing-library/react'
import { useAppStore } from '@/store'
import AmbientGlow from '@/features/live/AmbientGlow'

// 'very-low' uses rgb(153, 27, 27); 'in-range' uses rgb(5, 150, 105).
// JSDOM normalizes CSS color functions to include spaces after commas.
// Each test renders one zone and asserts the background style contains the
// zone-specific rgb value — this would fail if the zone mapping were removed.

test('very-low zone renders background with its specific rgb color', () => {
  useAppStore.setState({ glowZone: 'very-low' })
  const { container } = render(<AmbientGlow />)
  const divWithStyle = container.querySelector('[style*="153, 27, 27"]')
  expect(divWithStyle).not.toBeNull()
})

test('in-range zone renders background with its specific rgb color', () => {
  useAppStore.setState({ glowZone: 'in-range' })
  const { container } = render(<AmbientGlow />)
  const divWithStyle = container.querySelector('[style*="5, 150, 105"]')
  expect(divWithStyle).not.toBeNull()
})

test('very-low zone does not render the in-range rgb color', () => {
  useAppStore.setState({ glowZone: 'very-low' })
  const { container } = render(<AmbientGlow />)
  const wrongColor = container.querySelector('[style*="5, 150, 105"]')
  expect(wrongColor).toBeNull()
})

test('in-range zone does not render the very-low rgb color', () => {
  useAppStore.setState({ glowZone: 'in-range' })
  const { container } = render(<AmbientGlow />)
  const wrongColor = container.querySelector('[style*="153, 27, 27"]')
  expect(wrongColor).toBeNull()
})
