import { useQuery } from '@tanstack/react-query'
import client from '@/api/client'
import type { SyncStatus } from '@/types/sync'

export function useSyncStatus() {
  return useQuery<SyncStatus>({
    queryKey: ['sync', 'status'],
    queryFn: () => client.get('/sync/status').then((r) => r.data),
    staleTime: 60_000,
  })
}
