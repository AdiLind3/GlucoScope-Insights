import { useQuery } from '@tanstack/react-query'
import client from '@/api/client'
import type { DayDetail } from '@/types/glucose'

export function useDayDetail(date: string) {
  return useQuery<DayDetail>({
    queryKey: ['glucose', 'day', date],
    queryFn: () => client.get(`/glucose/day/${date}`).then((r) => r.data),
    staleTime: 24 * 60 * 60 * 1000,
    enabled: Boolean(date),
    retry: false,
  })
}
