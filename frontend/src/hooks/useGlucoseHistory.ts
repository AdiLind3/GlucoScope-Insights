import { useQuery } from '@tanstack/react-query'
import client from '@/api/client'
import type { GlucoseReading } from '@/types/glucose'

export interface HistoryOptions {
  staleTime?: number
  refetchInterval?: number
  enabled?: boolean
}

export function useGlucoseHistory(hours: number = 3, options: HistoryOptions = {}) {
  return useQuery<GlucoseReading[]>({
    queryKey: ['glucose', 'history', hours],
    queryFn: () => client.get('/glucose/history', { params: { hours } }).then((r) => r.data),
    staleTime: options.staleTime ?? 3_600_000,
    refetchInterval: options.refetchInterval,
    enabled: options.enabled ?? true,
  })
}
