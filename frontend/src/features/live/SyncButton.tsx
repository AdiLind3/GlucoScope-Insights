import { useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { useSyncNightscout } from '@/hooks/useSyncNightscout'
import { formatDistanceToNow, parseISO } from 'date-fns'
import Toast from '@/shared/Toast'

interface Props {
  lastSync: string | null
}

export default function SyncButton({ lastSync }: Props) {
  const { mutate, isPending } = useSyncNightscout()
  const [toast, setToast] = useState<{ message: string; type: 'success' | 'error' } | null>(null)

  const handleSync = () => {
    mutate(undefined, {
      onSuccess: () => setToast({ message: 'Synced successfully', type: 'success' }),
      onError:   () => setToast({ message: 'Sync failed — check connection', type: 'error' }),
    })
  }

  const lastSyncLabel = lastSync
    ? formatDistanceToNow(parseISO(lastSync), { addSuffix: true })
    : 'never'

  return (
    <div className="flex items-center gap-2">
      <span className="text-xs text-gray-600 font-medium">{lastSyncLabel}</span>
      <button
        onClick={handleSync}
        disabled={isPending}
        className="p-1.5 rounded-lg hover:bg-surface-hover transition-colors disabled:opacity-50"
        title="Sync Now"
      >
        <RefreshCw
          size={15}
          className={`text-gray-500 ${isPending ? 'animate-spin' : 'hover:text-gray-300 transition-colors'}`}
        />
      </button>
      {toast && <Toast {...toast} onClose={() => setToast(null)} />}
    </div>
  )
}
