import { useState } from 'react'
import { CheckCircle2 } from 'lucide-react'
import InsightCard from './InsightCard'
import type { Pattern } from '@/types/metrics'

interface Props {
  patterns: Pattern[]
}

export default function InsightsFeed({ patterns }: Props) {
  const detected = patterns.filter((p) => p.detected)
  const [dismissed, setDismissed] = useState<Set<string>>(new Set())

  const visible = detected.filter((p) => !dismissed.has(p.pattern_type))

  function dismiss(patternType: string) {
    setDismissed((prev) => new Set([...prev, patternType]))
  }

  if (detected.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-24 text-center px-6">
        <CheckCircle2 size={36} className="text-emerald-600 mb-4" strokeWidth={1.5} />
        <div className="text-sm font-semibold text-gray-300 mb-1">No patterns detected</div>
        <div className="text-xs text-gray-600">
          GlucoVision will surface insights as your glucose data accumulates.
        </div>
      </div>
    )
  }

  if (visible.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-24 text-center px-6">
        <CheckCircle2 size={36} className="text-emerald-600 mb-4" strokeWidth={1.5} />
        <div className="text-sm font-semibold text-gray-300 mb-1">All insights reviewed</div>
        <div className="text-xs text-gray-600">
          {dismissed.size} insight{dismissed.size !== 1 ? 's' : ''} dismissed.
          Change time range to refresh.
        </div>
      </div>
    )
  }

  const stackCount = Math.min(visible.length, 4)

  return (
    <div className="px-4">
      <div className="text-xs text-gray-600 mb-4 text-center">
        {visible.length} insight{visible.length !== 1 ? 's' : ''} — swipe to dismiss
      </div>
      <div className="relative" style={{ height: 200 + stackCount * 12 }}>
        {visible.slice(0, 4).map((pattern, i) => (
          <InsightCard
            key={pattern.pattern_type}
            pattern={pattern}
            index={i}
            onDismiss={() => dismiss(pattern.pattern_type)}
          />
        ))}
      </div>
    </div>
  )
}
