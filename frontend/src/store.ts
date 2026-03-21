import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { GlowZone } from '@/types/live'

interface AppStore {
  selectedDays: 7 | 14 | 30 | 90
  glowZone: GlowZone
  isOffline: boolean
  setSelectedDays: (days: 7 | 14 | 30 | 90) => void
  setGlowZone: (zone: GlowZone) => void
  setIsOffline: (offline: boolean) => void
}

export const useAppStore = create<AppStore>()(
  persist(
    (set) => ({
      selectedDays: 14,
      glowZone: 'in-range',
      isOffline: false,
      setSelectedDays: (days) => set({ selectedDays: days }),
      setGlowZone: (zone) => set({ glowZone: zone }),
      setIsOffline: (offline) => set({ isOffline: offline }),
    }),
    {
      name: 'glucovision-app',
      partialize: (state) => ({ selectedDays: state.selectedDays }),
    }
  )
)
