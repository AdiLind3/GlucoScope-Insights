import { render } from '@testing-library/react'
import { useAppStore } from '@/store'
import AmbientGlow from '@/features/live/AmbientGlow'

test('renders glow layer for in-range zone', () => {
  useAppStore.setState({ glowZone: 'in-range' })
  render(<AmbientGlow />)
  expect(document.querySelector('.fixed.inset-0')).not.toBeNull()
})

test('renders glow layer for low zone', () => {
  useAppStore.setState({ glowZone: 'low' })
  render(<AmbientGlow />)
  expect(document.querySelector('.fixed.inset-0')).not.toBeNull()
})
