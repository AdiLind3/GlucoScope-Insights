import { useState } from 'react'
import { format } from 'date-fns'
import { motion } from 'framer-motion'
import { useDayDetail } from '@/hooks/useDayDetail'
import { useDayIOB } from '@/hooks/useDayIOB'
import { useGlucoseHistory } from '@/hooks/useGlucoseHistory'
import { useAppStore } from '@/store'
import DailyDetailChart from '@/features/history/DailyDetailChart'
import ScrubberOverlay from '@/features/history/ScrubberOverlay'
import DateNavigator from '@/features/history/DateNavigator'
import HistoryChart from '@/features/history/HistoryChart'
import TimeRangePicker from '@/shared/TimeRangePicker'
import SkeletonCard from '@/shared/SkeletonCard'

const DAYS_TO_HOURS: Record<number, number> = { 7: 168, 14: 336, 30: 720, 90: 2160 }
const TABS = ['Day View', 'Trends'] as const
type Tab = typeof TABS[number]

export default function HistoryPage() {
  const [activeTab, setActiveTab] = useState<Tab>('Day View')
  const [selectedDate, setSelectedDate] = useState<string>(() => format(new Date(), 'yyyy-MM-dd'))
  const [scrubTimestamp, setScrubTimestamp] = useState('')

  const selectedDays = useAppStore((s) => s.selectedDays)
  const hours = DAYS_TO_HOURS[selectedDays] ?? 336

  const { data: dayDetail, isLoading: dayLoading, isError: dayError } = useDayDetail(selectedDate)
  const { data: iobCurve = [] } = useDayIOB(selectedDate)
  const { data: history = [], isLoading: trendLoading } = useGlucoseHistory(hours, {
    enabled: activeTab === 'Trends',
  })

  return (
    <div className="min-h-screen">
      <div className="px-5 pt-4 pb-3">
        <h1 className="text-xs font-bold tracking-widest text-gray-500 uppercase mb-3">History</h1>
        <div className="flex gap-1 mb-3 p-1 bg-surface-card rounded-xl border border-surface-border">
          {TABS.map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => setActiveTab(tab)}
              className={`flex-1 py-1.5 text-xs font-semibold rounded-lg transition-all duration-200 ${
                activeTab === tab ? 'bg-emerald-600/90 text-white' : 'text-gray-500 hover:text-gray-300'}`}>
              {tab}
            </button>
          ))}
        </div>
        {activeTab === 'Trends' && <TimeRangePicker />}
      </div>

      <motion.div key={activeTab} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.18, ease: 'easeOut' }}>
        {activeTab === 'Day View' ? (
          <>
            <DateNavigator date={selectedDate} onChange={setSelectedDate} />
            {dayLoading ? (
              <SkeletonCard className="mx-4 h-64" />
            ) : dayError ? (
              <div className="mx-4 py-16 text-center text-sm text-red-400">Failed to load data — try again</div>
            ) : dayDetail ? (
              <>
                <DailyDetailChart
                  data={dayDetail}
                  iobCurve={iobCurve}
                  onScrub={setScrubTimestamp}
                  scrubTimestamp={scrubTimestamp}
                />
                {scrubTimestamp && <ScrubberOverlay timestamp={scrubTimestamp} data={dayDetail} />}
              </>
            ) : (
              <div className="mx-4 py-16 text-center text-sm text-gray-600">No data for this date</div>
            )}
          </>
        ) : (
          <div className="mx-4 mb-4 bg-surface-card rounded-2xl border border-surface-border py-3">
            {trendLoading
              ? <SkeletonCard className="mx-3 h-48" />
              : <HistoryChart data={history} height={240} />}
          </div>
        )}
      </motion.div>
    </div>
  )
}
