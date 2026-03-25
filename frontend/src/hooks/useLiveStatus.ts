import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import client from '@/api/client'
import type { LiveStatus } from '@/types/live'
import { glucoseToGlowZone } from '@/types/live'
import { useAppStore } from '@/store'

export function useLiveStatus() {
  const setGlowZone = useAppStore((s) => s.setGlowZone)

  const query = useQuery<LiveStatus>({
    queryKey: ['live', 'status'],
    queryFn: () => client.get('/live/status').then((r) => r.data),
    staleTime: 5_000,
    refetchInterval: 5_000,
  })

  useEffect(() => {
    if (query.data) {
      setGlowZone(glucoseToGlowZone(query.data.glucose_mg_dl))
    } else if (query.isError) {
      setGlowZone('in-range')
    }
  }, [query.data, query.isError, setGlowZone])

  return query
}
