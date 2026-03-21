import { useAppStore } from '@/store'
import { useGlucoseHistory } from '@/hooks/useGlucoseHistory'
import HistoryChart from '@/features/history/HistoryChart'
import TimeRangePicker from '@/shared/TimeRangePicker'
import SkeletonCard from '@/shared/SkeletonCard'

const DAYS_TO_HOURS: Record<number, number> = {
  7:  168,
  14: 336,
  30: 720,
  90: 2160,
}

export default function HistoryPage() {
  const selectedDays = useAppStore((s) => s.selectedDays)
  const hours = DAYS_TO_HOURS[selectedDays] ?? 336
  const { data: history = [], isLoading } = useGlucoseHistory(hours)

  const mean = history.length
    ? Math.round(history.reduce((sum, r) => sum + r.glucose_mg_dl, 0) / history.length)
    : null

  const inRange = history.length
    ? Math.round(
        (history.filter((r) => r.glucose_mg_dl >= 70 && r.glucose_mg_dl <= 180).length /
          history.length) *
          100
      )
    : null

  return (
    <div className="min-h-screen">
      <div className="px-5 pt-4 pb-3">
        <h1 className="text-xs font-bold tracking-widest text-gray-500 uppercase mb-3">
          History
        </h1>
        <TimeRangePicker />
      </div>

      <div className="mx-4 mb-4 bg-surface-card rounded-2xl border border-surface-border py-3">
        {isLoading ? (
          <SkeletonCard className="mx-3 h-48" />
        ) : (
          <HistoryChart data={history} height={240} />
        )}
      </div>

      {!isLoading && history.length > 0 && (
        <div className="mx-4 flex gap-3 mb-6">
          <div className="flex-1 bg-surface-card rounded-2xl border border-surface-border p-3">
            <div className="text-[10px] font-bold tracking-widest text-gray-500 uppercase mb-1">
              Mean BG
            </div>
            <div className="font-display text-3xl text-emerald-400 leading-none">
              {mean}
              <span className="text-xs text-gray-500 font-sans ml-1">mg/dL</span>
            </div>
          </div>
          <div className="flex-1 bg-surface-card rounded-2xl border border-surface-border p-3">
            <div className="text-[10px] font-bold tracking-widest text-gray-500 uppercase mb-1">
              TIR
            </div>
            <div
              className="font-display text-3xl leading-none"
              style={{
                color:
                  (inRange ?? 0) >= 70 ? '#10B981' :
                  (inRange ?? 0) >= 50 ? '#F59E0B' :
                  '#EF4444',
              }}
            >
              {inRange}
              <span className="text-xs text-gray-500 font-sans ml-1">%</span>
            </div>
          </div>
          <div className="flex-1 bg-surface-card rounded-2xl border border-surface-border p-3">
            <div className="text-[10px] font-bold tracking-widest text-gray-500 uppercase mb-1">
              Readings
            </div>
            <div className="font-display text-3xl text-gray-300 leading-none">
              {history.length.toLocaleString()}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
