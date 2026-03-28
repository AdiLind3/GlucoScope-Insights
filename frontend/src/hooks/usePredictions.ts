import { useQuery } from '@tanstack/react-query'
import client from '@/api/client'
import type { NextHourPrediction } from '@/types/predictions'

export function usePredictions() {
  return useQuery<NextHourPrediction>({
    queryKey: ['predictions:next-hour'],
    queryFn: () => client.get('/predictions/next-hour').then((r) => r.data),
    staleTime: 30_000,
    refetchInterval: 30_000,
    retry: 1,
  })
}
