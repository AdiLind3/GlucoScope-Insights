import { useQuery } from '@tanstack/react-query'
import { useAppStore } from '@/store'
import client from '@/api/client'
import type { MetricsSummary } from '@/types/metrics'

export function useMetricsSummary() {
  const selectedDays = useAppStore((s) => s.selectedDays)
  return useQuery<MetricsSummary>({
    queryKey: ['metrics', 'summary', selectedDays],
    queryFn: () =>
      client.get('/metrics/summary', { params: { days: selectedDays } }).then((r) => r.data),
    staleTime: 60 * 60 * 1000,
  })
}
