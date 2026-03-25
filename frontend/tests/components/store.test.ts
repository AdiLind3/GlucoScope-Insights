import { useAppStore } from '@/store'
import { act } from '@testing-library/react'

it('initialises scrubberPosition as null', () => {
  expect(useAppStore.getState().scrubberPosition).toBeNull()
})

it('setScrubberPosition updates the value', () => {
  const d = new Date('2026-03-01T10:00:00')
  act(() => useAppStore.getState().setScrubberPosition(d))
  expect(useAppStore.getState().scrubberPosition).toEqual(d)
})
