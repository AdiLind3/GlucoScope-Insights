import { useState } from 'react'
import { Info } from 'lucide-react'
import BottomSheet from '@/shared/BottomSheet'

const STATUS_COLORS = {
  good:       { border: '#10B981', glow: '16,185,129'  },
  borderline: { border: '#F59E0B', glow: '245,158,11'  },
  bad:        { border: '#EF4444', glow: '239,68,68'   },
  neutral:    { border: '#374151', glow: '55,65,81'    },
} as const

export type MetricStatus = keyof typeof STATUS_COLORS

export interface MetricInfo {
  description: string
  formula?: string
  target: string
  citation?: string
}

interface Props {
  label: string
  value: number | string
  unit?: string
  status: MetricStatus
  trend?: { direction: 'up' | 'down' | 'neutral'; delta?: string }
  info?: MetricInfo
  className?: string
}

export default function MetricCard({ label, value, unit, status, trend, info, className = '' }: Props) {
  const [infoOpen, setInfoOpen] = useState(false)
  const { border, glow } = STATUS_COLORS[status]

  const trendIcon = trend?.direction === 'up' ? '\u2191' : trend?.direction === 'down' ? '\u2193' : '\u2192'
  const trendColor =
    trend?.direction === 'up' ? 'text-emerald-400' :
    trend?.direction === 'down' ? 'text-red-400' :
    'text-gray-500'

  return (
    <>
      <div
        className={`bg-surface-card rounded-2xl p-3 border border-surface-border relative overflow-hidden ${className}`}
        style={{
          borderTopColor: border,
          borderTopWidth: 2,
          boxShadow: `0 0 24px rgba(${glow}, 0.07)`,
        }}
      >
        <div className="flex items-center justify-between mb-1">
          <span className="text-[10px] font-bold tracking-widest text-gray-500 uppercase">
            {label}
          </span>
          {info && (
            <button
              onClick={() => setInfoOpen(true)}
              className="text-gray-700 hover:text-gray-400 transition-colors"
              aria-label={`Info about ${label}`}
            >
              <Info size={13} />
            </button>
          )}
        </div>

        <div className="flex items-end gap-1">
          <span
            className="font-display leading-none"
            style={{
              fontSize: 40,
              color: border,
              textShadow: `0 0 18px rgba(${glow}, 0.4)`,
            }}
          >
            {value}
          </span>
          {unit && (
            <span className="text-xs text-gray-500 font-medium mb-1">{unit}</span>
          )}
        </div>

        {trend && (
          <div className={`flex items-center gap-1 mt-1 text-xs font-semibold ${trendColor}`}>
            <span>{trendIcon}</span>
            {trend.delta && <span>{trend.delta}</span>}
          </div>
        )}
      </div>

      {info && (
        <BottomSheet open={infoOpen} onClose={() => setInfoOpen(false)}>
          <div className="pb-2">
            <div className="flex items-center gap-2 mb-4">
              <div className="w-1 h-6 rounded-full flex-shrink-0" style={{ background: border }} />
              <h3 className="text-base font-bold text-white">{label}</h3>
            </div>
            <p className="text-sm text-gray-300 leading-relaxed mb-4">{info.description}</p>
            {info.formula && (
              <div className="bg-surface-base rounded-xl p-3 mb-4 border border-surface-border">
                <div className="text-[10px] text-gray-600 uppercase tracking-widest mb-1.5">
                  Formula
                </div>
                <code className="text-xs font-mono" style={{ color: border }}>
                  {info.formula}
                </code>
              </div>
            )}
            <div className="flex items-center gap-2 text-sm">
              <span className="text-gray-500">Target:</span>
              <span className="font-semibold text-white">{info.target}</span>
            </div>
            {info.citation && (
              <div className="mt-3 text-[10px] text-gray-600 leading-relaxed">
                {info.citation}
              </div>
            )}
          </div>
        </BottomSheet>
      )}
    </>
  )
}
