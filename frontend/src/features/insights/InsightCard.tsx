import { motion, useMotionValue, useTransform } from 'framer-motion'
import type { Pattern } from '@/types/metrics'

const SEVERITY_STYLES = {
  low:    { border: '#059669', bg: 'rgba(5,150,105,0.12)',  text: '#6EE7B7', label: 'Low Risk'    },
  medium: { border: '#F59E0B', bg: 'rgba(245,158,11,0.12)', text: '#FDE68A', label: 'Medium Risk' },
  high:   { border: '#EF4444', bg: 'rgba(239,68,68,0.12)',  text: '#FCA5A5', label: 'High Risk'   },
} as const

const PATTERN_LABELS: Record<string, string> = {
  dawn_phenomenon:  'Dawn Phenomenon',
  post_meal_spike:  'Post-Meal Spike',
  nocturnal_hypo:   'Nocturnal Hypoglycemia',
  site_degradation: 'Insulin Site Degradation',
  unannounced_meal: 'Unannounced Meal Pattern',
}

const PATTERN_DESCRIPTIONS: Record<string, string> = {
  dawn_phenomenon:  'Glucose rises consistently in the early morning hours before waking.',
  post_meal_spike:  'Blood sugar spikes exceed target range after meals.',
  nocturnal_hypo:   'Hypoglycemia episodes detected during overnight hours.',
  site_degradation: 'Insulin absorption declining — possible site buildup.',
  unannounced_meal: 'Unlogged carbohydrate intake detected from glucose pattern.',
}

const PATTERN_SUGGESTIONS: Record<string, string> = {
  dawn_phenomenon:  'Adjust basal rate between 4–7am, or add a small correction bolus on waking.',
  post_meal_spike:  'Pre-bolus by 10–15 min or adjust your insulin-to-carb ratio.',
  nocturnal_hypo:   'Reduce overnight basal rate or add a bedtime snack if COB is low.',
  site_degradation: 'Rotate injection sites and consider a fresh set.',
  unannounced_meal: 'Log meals consistently to improve COB tracking accuracy.',
}

interface Props {
  pattern: Pattern
  index: number
  onDismiss: () => void
  onRemindLater: () => void
}

export default function InsightCard({ pattern, index, onDismiss, onRemindLater }: Props) {
  const style = SEVERITY_STYLES[pattern.severity] ?? SEVERITY_STYLES.medium
  const label = PATTERN_LABELS[pattern.pattern_type] ?? pattern.pattern_type
  const description = PATTERN_DESCRIPTIONS[pattern.pattern_type]
  const suggestion = PATTERN_SUGGESTIONS[pattern.pattern_type]

  const x = useMotionValue(0)
  const rotate = useTransform(x, [-200, 200], [-10, 10])
  const opacity = useTransform(x, [-180, -80, 0, 80, 180], [0, 1, 1, 1, 0])

  const isTop = index === 0

  function handleDragEnd(_: unknown, info: { offset: { x: number } }) {
    if (info.offset.x > 90) onDismiss()
    else if (info.offset.x < -90) onRemindLater()
  }

  return (
    <motion.div
      style={{
        x: isTop ? x : 0,
        rotate: isTop ? rotate : 0,
        opacity: isTop ? opacity : 1 - index * 0.15,
        scale: 1 - index * 0.04,
        y: index * 12,
        zIndex: 10 - index,
      }}
      drag={isTop ? 'x' : false}
      dragConstraints={{ left: -280, right: 280 }}
      dragElastic={0.15}
      onDragEnd={isTop ? handleDragEnd : undefined}
      className="absolute inset-x-0"
    >
      <div
        className={`bg-surface-card rounded-2xl border border-surface-border overflow-hidden ${
          isTop ? 'cursor-grab active:cursor-grabbing' : 'cursor-default'
        }`}
        style={{ borderLeftColor: style.border, borderLeftWidth: 3 }}
      >
        <div className="px-4 pt-4 pb-3">
          <div className="flex items-center justify-between mb-3">
            <span
              className="text-[9px] font-bold uppercase tracking-widest px-2 py-0.5 rounded-full"
              style={{ background: style.bg, color: style.text }}
            >
              {style.label}
            </span>
            <span className="text-[10px] text-gray-600 tabular-nums">
              {Math.round(pattern.confidence * 100)}% confidence
            </span>
          </div>

          <h3 className="text-sm font-bold text-white mb-1.5">{label}</h3>

          {description && (
            <p className="text-xs text-gray-400 leading-relaxed mb-2">{description}</p>
          )}

          {suggestion && (
            <div
              className="rounded-xl px-3 py-2 text-xs text-gray-300 leading-relaxed border"
              style={{
                background: `rgba(${style.border.slice(1).match(/../g)!.map((h) => parseInt(h, 16)).join(',')}, 0.06)`,
                borderColor: `rgba(${style.border.slice(1).match(/../g)!.map((h) => parseInt(h, 16)).join(',')}, 0.2)`,
              }}
            >
              {suggestion}
            </div>
          )}
        </div>

        {isTop && (
          <div className="px-4 pb-3 flex justify-between text-[10px] text-gray-700 select-none">
            <span>\u2190 remind later</span>
            <span>dismiss \u2192</span>
          </div>
        )}
      </div>
    </motion.div>
  )
}
