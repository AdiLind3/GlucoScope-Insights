import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { GlowZone } from '@/types/live'

interface AppStore {
  selectedDays: 7 | 14 | 30 | 90
  glowZone: GlowZone
  isOffline: boolean
  scrubberPosition: Date | null
  setSelectedDays: (days: 7 | 14 | 30 | 90) => void
  setGlowZone: (zone: GlowZone) => void
  setIsOffline: (offline: boolean) => void
  setScrubberPosition: (pos: Date | null) => void
}

export const useAppStore = create<AppStore>()(
  persist(
    (set) => ({
      selectedDays: 14,
      glowZone: 'in-range',
      isOffline: false,
      scrubberPosition: null,
      setSelectedDays: (days) => set({ selectedDays: days }),
      setGlowZone: (zone) => set({ glowZone: zone }),
      setIsOffline: (offline) => set({ isOffline: offline }),
      setScrubberPosition: (pos) => set({ scrubberPosition: pos }),
    }),
    {
      name: 'glucovision-app',
      partialize: (state) => ({ selectedDays: state.selectedDays }),
    }
  )
)
