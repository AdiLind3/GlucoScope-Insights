import { useState } from 'react'
import { CheckCircle2 } from 'lucide-react'
import InsightCard from './InsightCard'
import type { Pattern } from '@/types/metrics'

const DISMISS_KEY = 'gv-dismissed-insights'
const REMIND_KEY = 'gv-remind-insights'
const TTL_MS = 24 * 60 * 60 * 1000

function getStored(key: string): Record<string, number> {
  try { return JSON.parse(localStorage.getItem(key) ?? '{}') }
  catch { return {} }
}

function isExpired(ts: number) {
  return Date.now() - ts > TTL_MS
}

interface Props {
  patterns: Pattern[]
}

export default function InsightsFeed({ patterns }: Props) {
  const detected = patterns.filter((p) => p.detected)
  const [tick, setTick] = useState(0)

  function dismiss(patternType: string) {
    const stored = getStored(DISMISS_KEY)
    stored[patternType] = Date.now()
    localStorage.setItem(DISMISS_KEY, JSON.stringify(stored))
    setTick((t) => t + 1)
  }

  function remindLater(patternType: string) {
    const stored = getStored(REMIND_KEY)
    stored[patternType] = Date.now()
    localStorage.setItem(REMIND_KEY, JSON.stringify(stored))
    setTick((t) => t + 1)
  }

  const dismissed = getStored(DISMISS_KEY)
  const reminded = getStored(REMIND_KEY)
  const visible = detected.filter((p) => {
    if (dismissed[p.pattern_type] && !isExpired(dismissed[p.pattern_type])) return false
    if (reminded[p.pattern_type] && !isExpired(reminded[p.pattern_type])) return false
    return true
  })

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
    const count = Object.keys(dismissed).filter((k) => !isExpired(dismissed[k])).length
    return (
      <div className="flex flex-col items-center justify-center py-24 text-center px-6">
        <CheckCircle2 size={36} className="text-emerald-600 mb-4" strokeWidth={1.5} />
        <div className="text-sm font-semibold text-gray-300 mb-1">All insights reviewed</div>
        <div className="text-xs text-gray-600">
          {count} insight{count !== 1 ? 's' : ''} dismissed. Change time range to refresh.
        </div>
      </div>
    )
  }

  const stackCount = Math.min(visible.length, 4)

  // tick is read to trigger re-render on dismiss/remind
  void tick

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
            onRemindLater={() => remindLater(pattern.pattern_type)}
          />
        ))}
      </div>
    </div>
  )
}
