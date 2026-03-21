import { useQuery } from '@tanstack/react-query'
import { useAppStore } from '@/store'
import client from '@/api/client'
import type { Pattern } from '@/types/metrics'

type PatternsResponse = Record<string, Omit<Pattern, 'pattern_type'>>

export function usePatterns() {
  const selectedDays = useAppStore((s) => s.selectedDays)
  return useQuery<Pattern[]>({
    queryKey: ['metrics', 'patterns', selectedDays],
    queryFn: () =>
      client
        .get<PatternsResponse>('/metrics/patterns', { params: { days: selectedDays } })
        .then((r) =>
          Object.entries(r.data).map(([pattern_type, data]) => ({
            pattern_type,
            ...data,
          }))
        ),
    staleTime: 24 * 60 * 60 * 1000,
  })
}
