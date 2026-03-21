import { useQuery } from '@tanstack/react-query'
import client from '@/api/client'
import type { IOBPoint } from '@/types/glucose'

export type { IOBPoint }

export function useDayIOB(date: string) {
  return useQuery<IOBPoint[]>({
    queryKey: ['glucose', 'day', date, 'iob'],
    queryFn: () => client.get(`/glucose/day/${date}/iob`).then((r) => r.data),
    staleTime: 24 * 60 * 60 * 1000,
    enabled: Boolean(date),
    retry: false,
  })
}
