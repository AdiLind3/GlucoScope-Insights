import { useMutation, useQueryClient } from '@tanstack/react-query'
import client from '@/api/client'

export function useSyncNightscout() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => client.post('/sync/nightscout').then((r) => r.data),
    onSuccess: () => qc.invalidateQueries(),
  })
}
