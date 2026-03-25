import { useMutation, useQueryClient } from '@tanstack/react-query'
import client from '@/api/client'

export function useSyncNightscout() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () =>
      client.post('/sync/nightscout').then((r) => {
        if (r.data.status === 'error') {
          throw new Error(r.data.error ?? 'Sync failed')
        }
        return r.data
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['glucose'] })
      qc.invalidateQueries({ queryKey: ['live'] })
      qc.invalidateQueries({ queryKey: ['metrics'] })
    },
  })
}
