import { useQuery } from '@tanstack/react-query'
import client from '@/api/client'
import type { IOBPoint } from '@/types/live'

export function useIOBCurve() {
  return useQuery<IOBPoint[]>({
    queryKey: ['live', 'iob-curve'],
    queryFn: () => client.get('/live/iob-curve').then((r) => r.data),
    staleTime: 5_000,
    refetchInterval: 5_000,
  })
}
