import { useQuery } from '@tanstack/react-query'
import client from '@/api/client'
import type { PastPredictionPoint } from '@/types/predictions'

export function usePastPredictions(hours: number) {
  return useQuery<PastPredictionPoint[]>({
    queryKey: ['predictions:past', hours],
    queryFn: () => client.get('/predictions/past', { params: { hours } }).then((r) => r.data),
    staleTime: 30_000,
    refetchInterval: 30_000,
    retry: 1,
  })
}
