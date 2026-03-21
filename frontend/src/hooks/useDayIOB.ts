import { useQuery } from '@tanstack/react-query'
import client from '@/api/client'

export interface IOBPoint { timestamp: string; iob_units: number }

export function useDayIOB(date: string) {
  return useQuery<IOBPoint[]>({
    queryKey: ['glucose', 'day', date, 'iob'],
    queryFn: () => client.get(`/glucose/day/${date}/iob`).then((r) => r.data),
    staleTime: 24 * 60 * 60 * 1000,
    enabled: Boolean(date),
    retry: false,
  })
}
