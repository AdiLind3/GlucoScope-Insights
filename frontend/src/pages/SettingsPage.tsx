import { RefreshCw, WifiOff, Database, Server } from 'lucide-react'
import { format, parseISO } from 'date-fns'
import { useAppStore } from '@/store'
import { useSyncStatus } from '@/hooks/useSyncStatus'
import { useSyncNightscout } from '@/hooks/useSyncNightscout'
import { useMetricsSummary } from '@/hooks/useMetricsSummary'

function formatSync(ts: string | null): string {
  if (!ts) return 'Never'
  return format(parseISO(ts), 'MMM d, HH:mm')
}

function SyncRow({
  label,
  lastSync,
  rowsSync,
  icon: Icon,
}: {
  label: string
  lastSync: string | null
  rowsSync: number | null
  icon: React.ComponentType<{ size: number; className?: string; strokeWidth?: number }>
}) {
  const connected = lastSync !== null
  return (
    <div className="flex items-center gap-3 py-3 border-b border-surface-border last:border-0">
      <div
        className="w-8 h-8 rounded-xl flex items-center justify-center flex-shrink-0"
        style={{
          background: connected ? 'rgba(5,150,105,0.15)' : 'rgba(55,65,81,0.4)',
        }}
      >
        <Icon
          size={15}
          strokeWidth={1.5}
          className={connected ? 'text-emerald-400' : 'text-gray-600'}
        />
      </div>
      <div className="flex-1 min-w-0">
        <div className="text-sm font-semibold text-white">{label}</div>
        <div className="text-xs text-gray-500 mt-0.5">
          {formatSync(lastSync)}
          {rowsSync !== null && (
            <span className="ml-2 text-gray-600">{rowsSync.toLocaleString()} rows</span>
          )}
        </div>
      </div>
      <div
        className="w-1.5 h-1.5 rounded-full flex-shrink-0"
        style={{ background: connected ? '#10B981' : '#374151' }}
      />
    </div>
  )
}

export default function SettingsPage() {
  const { data: syncStatus } = useSyncStatus()
  const { mutate: syncNow, isPending, isError: syncFailed } = useSyncNightscout()
  const isOffline = useAppStore((s) => s.isOffline)
  const { data: summary } = useMetricsSummary()

  return (
    <div className="min-h-screen">
      <div className="px-5 pt-4 pb-2">
        <h1 className="text-xs font-bold tracking-widest text-gray-500 uppercase">Settings</h1>
      </div>

      {isOffline && (
        <div className="mx-4 mt-3 flex items-center gap-2 bg-amber-950/40 border border-amber-900/40 rounded-2xl px-4 py-3">
          <WifiOff size={14} className="text-amber-400 flex-shrink-0" strokeWidth={1.5} />
          <span className="text-xs text-amber-300">Offline — showing last cached data</span>
        </div>
      )}

      {syncFailed && (
        <div className="mx-4 mt-3 flex items-center gap-2 bg-red-950/40 border border-red-900/40 rounded-2xl px-4 py-3">
          <span className="text-xs text-red-300">Sync failed — check connection and try again</span>
        </div>
      )}

      {/* Data Sync card */}
      <div className="mx-4 mt-4 bg-surface-card rounded-2xl border border-surface-border overflow-hidden">
        <div className="flex items-center justify-between px-4 pt-4 pb-2">
          <div className="text-[10px] font-bold tracking-widest text-gray-500 uppercase">
            Data Sync
          </div>
          <button
            onClick={() => syncNow(undefined, { onError: () => {} })}
            disabled={isPending || isOffline}
            className="flex items-center gap-1.5 text-xs font-semibold text-emerald-400 hover:text-emerald-300 disabled:text-gray-600 disabled:cursor-not-allowed transition-colors"
          >
            <RefreshCw
              size={12}
              strokeWidth={2}
              className={isPending ? 'animate-spin' : ''}
            />
            {isPending ? 'Syncing...' : 'Sync Now'}
          </button>
        </div>
        <div className="px-4 pb-2">
          {syncStatus ? (
            <>
              <SyncRow
                label="Nightscout"
                lastSync={syncStatus.nightscout.last_sync}
                rowsSync={syncStatus.nightscout.rows_synced}
                icon={Server}
              />
              <SyncRow
                label="Tandem Pump"
                lastSync={syncStatus.tandem.last_sync}
                rowsSync={syncStatus.tandem.rows_synced}
                icon={Database}
              />
            </>
          ) : (
            <div className="text-xs text-gray-600 py-3">Loading sync status...</div>
          )}
        </div>
      </div>

      {/* Data Coverage card */}
      {summary && (
        <div className="mx-4 mt-4 bg-surface-card rounded-2xl border border-surface-border px-4 py-4">
          <div className="text-[10px] font-bold tracking-widest text-gray-500 uppercase mb-4">
            Data Coverage
          </div>
          {[
            ['Sensor Active', `${summary.sensor_usage_pct.toFixed(0)}%`],
            ['Period', `${summary.period_days} days`],
            ['Total Readings', summary.reading_count.toLocaleString()],
          ].map(([key, val]) => (
            <div key={key} className="flex items-center justify-between py-2 border-b border-surface-border last:border-0">
              <span className="text-xs text-gray-500">{key}</span>
              <span className="text-xs font-medium text-gray-300">{val}</span>
            </div>
          ))}
        </div>
      )}

      {/* About card */}
      <div className="mx-4 mt-4 bg-surface-card rounded-2xl border border-surface-border px-4 py-4">
        <div className="text-[10px] font-bold tracking-widest text-gray-500 uppercase mb-4">
          About
        </div>
        {[
          ['Application', 'GlucoVision'],
          ['Version', 'v2.0'],
          ['Backend', 'FastAPI + Python 3.13'],
          ['Database', 'SQLite (local-first)'],
          ['ML Engine', 'Ridge + RF + LSTM'],
        ].map(([key, val]) => (
          <div key={key} className="flex items-center justify-between py-2 border-b border-surface-border last:border-0">
            <span className="text-xs text-gray-500">{key}</span>
            <span className="text-xs font-medium text-gray-300">{val}</span>
          </div>
        ))}
      </div>
    </div>
  )
}
