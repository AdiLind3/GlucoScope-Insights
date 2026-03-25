import { useQuery } from '@tanstack/react-query'
import { useAppStore } from '@/store'
import client from '@/api/client'
import type { AGPSlot } from '@/types/metrics'

export function useAGP(days?: number) {
  const selectedDays = useAppStore((s) => s.selectedDays)
  const effectiveDays = days ?? selectedDays
  return useQuery<AGPSlot[]>({
    queryKey: ['metrics', 'agp', effectiveDays],
    queryFn: () => client.get('/metrics/agp', { params: { days: effectiveDays } }).then((r) => r.data),
    staleTime: 60 * 60 * 1000,
  })
}
