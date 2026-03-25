import { useQuery } from '@tanstack/react-query'
import client from '@/api/client'
import type { CurrentGlucose } from '@/types/glucose'

export function useCurrentGlucose() {
  return useQuery<CurrentGlucose>({
    queryKey: ['glucose', 'current'],
    queryFn: () => client.get('/glucose/current').then((r) => r.data),
    staleTime: 5_000,
    refetchInterval: 5_000,
  })
}
