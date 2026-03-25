import { useAppStore } from '@/store'
import { act } from '@testing-library/react'

it('initialises selectedDays as 14', () => {
  expect(useAppStore.getState().selectedDays).toBe(14)
})

it('setSelectedDays updates the value', () => {
  act(() => useAppStore.getState().setSelectedDays(30))
  expect(useAppStore.getState().selectedDays).toBe(30)
})

it('initialises isOffline as false', () => {
  expect(useAppStore.getState().isOffline).toBe(false)
})

it('setIsOffline updates the value', () => {
  act(() => useAppStore.getState().setIsOffline(true))
  expect(useAppStore.getState().isOffline).toBe(true)
})
