import { useQuery } from '@tanstack/react-query'
import client from '@/api/client'
import type { GlucoseReading } from '@/types/glucose'

export function useGlucoseHistory(hours: number = 3) {
  return useQuery<GlucoseReading[]>({
    queryKey: ['glucose', 'history', hours],
    queryFn: () => client.get('/glucose/history', { params: { hours } }).then((r) => r.data),
    staleTime: 3_600_000,
  })
}
