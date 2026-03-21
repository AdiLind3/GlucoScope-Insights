import { useAppStore } from '@/store'

const OPTIONS: Array<7 | 14 | 30 | 90> = [7, 14, 30, 90]

export default function TimeRangePicker() {
  const selectedDays = useAppStore((s) => s.selectedDays)
  const setSelectedDays = useAppStore((s) => s.setSelectedDays)

  return (
    <div className="flex gap-1 p-1 bg-surface-card rounded-xl border border-surface-border">
      {OPTIONS.map((days) => (
        <button
          key={days}
          onClick={() => setSelectedDays(days)}
          className={`flex-1 py-1.5 text-xs font-semibold rounded-lg transition-all duration-200 ${
            selectedDays === days
              ? 'bg-emerald-600/90 text-white shadow-sm shadow-emerald-900/50'
              : 'text-gray-500 hover:text-gray-300'
          }`}
        >
          {days}d
        </button>
      ))}
    </div>
  )
}
