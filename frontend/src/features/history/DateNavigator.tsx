import { format, parseISO, addDays, subDays } from 'date-fns'
import { ChevronLeft, ChevronRight } from 'lucide-react'

interface Props { date: string; onChange: (d: string) => void }

export default function DateNavigator({ date, onChange }: Props) {
  const current = parseISO(date)
  const todayStr = format(new Date(), 'yyyy-MM-dd')
  const isToday = date === todayStr

  return (
    <div className="flex items-center justify-between px-4 py-2">
      <button
        type="button"
        onClick={() => onChange(format(subDays(current, 1), 'yyyy-MM-dd'))}
        aria-label="Previous day"
        className="p-1.5 rounded-xl text-gray-500 hover:text-gray-300 hover:bg-surface-card transition-colors">
        <ChevronLeft size={18} />
      </button>
      <div className="text-center">
        <div className="text-sm font-semibold text-gray-200">{format(current, 'EEEE')}</div>
        <div className="text-xs text-gray-500">{format(current, 'MMM d, yyyy')}</div>
      </div>
      <button
        type="button"
        onClick={() => onChange(format(addDays(current, 1), 'yyyy-MM-dd'))}
        disabled={isToday}
        aria-label="Next day"
        className={`p-1.5 rounded-xl transition-colors ${isToday ? 'text-gray-700 cursor-default' : 'text-gray-500 hover:text-gray-300 hover:bg-surface-card'}`}>
        <ChevronRight size={18} />
      </button>
    </div>
  )
}
