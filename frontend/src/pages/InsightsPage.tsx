import InsightsFeed from '@/features/insights/InsightsFeed'
import SkeletonCard from '@/shared/SkeletonCard'
import TimeRangePicker from '@/shared/TimeRangePicker'
import { usePatterns } from '@/hooks/usePatterns'

export default function InsightsPage() {
  const { data: patterns = [], isLoading, isError } = usePatterns()

  return (
    <div className="min-h-screen">
      <div className="px-5 pt-4 pb-3">
        <h1 className="text-xs font-bold tracking-widest text-gray-500 uppercase mb-3">
          Insights
        </h1>
        <TimeRangePicker />
      </div>

      {isLoading ? (
        <div className="p-4 space-y-3">
          <SkeletonCard className="h-40" />
          <SkeletonCard className="h-40" />
        </div>
      ) : isError ? (
        <div className="mx-4 py-16 text-center text-sm text-red-400">
          Could not load insights — check connection
        </div>
      ) : (
        <InsightsFeed patterns={patterns} />
      )}
    </div>
  )
}
