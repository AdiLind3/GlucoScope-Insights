import { motion } from 'framer-motion'
import type { TrendDirection } from '@/types/live'

const trendArrow: Record<TrendDirection, string> = {
  stable:  '\u2192',
  rising:  '\u2197',
  falling: '\u2198',
}

const trendAnimation: Record<TrendDirection, string> = {
  stable:  '',
  rising:  'animate-pulse-up',
  falling: 'animate-pulse-down',
}

const trendLabel: Record<TrendDirection, string> = {
  stable:  'Stable',
  rising:  'Rising',
  falling: 'Falling',
}

interface ZoneStyle {
  text: string
  glow: string
  label: string
}

function getZoneStyle(glucose: number): ZoneStyle {
  if (glucose < 54)  return { text: 'text-red-600',    glow: '220,38,38',   label: 'Severe Low'  }
  if (glucose < 70)  return { text: 'text-red-400',    glow: '248,113,113', label: 'Low'         }
  if (glucose <= 180) return { text: 'text-emerald-400', glow: '52,211,153',  label: 'In Range'    }
  if (glucose <= 250) return { text: 'text-amber-400',  glow: '251,191,36',  label: 'High'        }
  return               { text: 'text-orange-500',  glow: '249,115,22',  label: 'Very High'   }
}

interface Props {
  glucose: number
  trend: TrendDirection
  roc: number
  ageMin: number
}

export default function GlucoseHero({ glucose, trend, roc, ageMin }: Props) {
  const zone = getZoneStyle(glucose)
  const isStale = ageMin > 10

  return (
    <div className="px-5 pt-6 pb-4">
      {/* Big number */}
      <div className="flex items-end gap-3">
        <motion.div
          key={glucose}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4, ease: 'easeOut' }}
          className={`font-display text-[96px] leading-none tracking-tight ${zone.text}`}
          style={{
            textShadow: `0 0 40px rgba(${zone.glow}, 0.5), 0 0 80px rgba(${zone.glow}, 0.2)`,
          }}
        >
          {glucose}
        </motion.div>

        <div className="flex flex-col gap-1 mb-3">
          <span className="text-xs text-gray-600 font-medium uppercase tracking-widest">mg/dL</span>
          <span className={`text-xs font-semibold px-2 py-0.5 rounded-full border ${
            zone.text === 'text-emerald-400'
              ? 'border-emerald-800 text-emerald-500 bg-emerald-950/40'
              : zone.text === 'text-amber-400'
              ? 'border-amber-800 text-amber-500 bg-amber-950/40'
              : zone.text === 'text-orange-500'
              ? 'border-orange-800 text-orange-500 bg-orange-950/40'
              : 'border-red-800 text-red-400 bg-red-950/40'
          }`}>
            {zone.label}
          </span>
        </div>
      </div>

      {/* Trend row */}
      <div className="flex items-center gap-3 mt-1">
        <span
          className={`text-2xl font-bold ${zone.text} ${trendAnimation[trend]}`}
          aria-label={trendLabel[trend]}
        >
          {trendArrow[trend]}
        </span>
        <span className="text-sm text-gray-400 font-medium">{trendLabel[trend]}</span>
        <span className="text-sm text-gray-500">
          {roc > 0 ? '+' : ''}{roc.toFixed(1)} mg/dL/min
        </span>
        <div className={`ml-auto flex items-center gap-1.5 text-xs font-medium ${isStale ? 'text-red-400' : 'text-gray-500'}`}>
          {!isStale && (
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-live-dot inline-block" />
          )}
          {isStale && (
            <span className="w-1.5 h-1.5 rounded-full bg-red-500 inline-block" />
          )}
          {Math.round(ageMin)} min ago
        </div>
      </div>
    </div>
  )
}
