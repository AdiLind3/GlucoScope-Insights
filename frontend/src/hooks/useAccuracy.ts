import { useQuery } from '@tanstack/react-query'
import client from '@/api/client'
import type { AccuracyResult } from '@/types/predictions'

export function useAccuracy(hours: number) {
  return useQuery<AccuracyResult>({
    queryKey: ['predictions:accuracy', hours],
    queryFn: () => client.get('/predictions/accuracy', { params: { hours } }).then((r) => r.data),
    staleTime: 300_000,
    refetchInterval: 300_000,
    retry: 1,
  })
}
