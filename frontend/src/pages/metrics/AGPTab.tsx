import AGPChart from '@/features/metrics/AGPChart'
import SkeletonCard from '@/shared/SkeletonCard'
import { useAGP } from '@/hooks/useAGP'

interface LegendItemProps {
  color: string
  opacity: number
  label: string
  line?: boolean
}

function LegendItem({ color, opacity, label, line = false }: LegendItemProps) {
  return (
    <div className="flex items-center gap-1.5">
      {line
        ? <div className="w-5 h-0.5 rounded-full" style={{ background: color, opacity }} />
        : <div className="w-3 h-3 rounded-sm" style={{ background: color, opacity }} />}
      <span className="text-[10px] text-gray-500">{label}</span>
    </div>
  )
}

export default function AGPTab() {
  const { data: slots = [], isLoading, isError } = useAGP()
  if (isLoading) return <div className="p-4"><SkeletonCard className="h-72" /></div>
  if (isError) return (
    <div className="p-4 text-sm text-red-400 text-center">Could not load AGP — check connection</div>
  )
  return (
    <div className="p-4">
      <div className="text-[10px] font-bold tracking-widest text-gray-500 uppercase mb-3">
        Ambulatory Glucose Profile
      </div>
      <div className="bg-surface-card rounded-2xl border border-surface-border p-3">
        <AGPChart slots={slots} height={280} />
      </div>
      <div className="mt-3 flex gap-4 justify-center">
        <LegendItem color="#374151" opacity={0.6} label="25th - 75th pct" />
        <LegendItem color="#374151" opacity={0.3} label="10th - 90th pct" />
        <LegendItem color="#F9FAFB" opacity={1} label="Median" line />
      </div>
    </div>
  )
}
