import type { MetricsSummary } from '@/types/metrics'

const ZONES = [
  { key: 'very_low_pct', label: 'Very Low', color: '#7F1D1D', textColor: '#FCA5A5' },
  { key: 'low_pct',      label: 'Low',      color: '#B91C1C', textColor: '#FCA5A5' },
  { key: 'tir_pct',      label: 'In Range', color: '#047857', textColor: '#6EE7B7' },
  { key: 'high_pct',     label: 'High',     color: '#B45309', textColor: '#FDE68A' },
  { key: 'very_high_pct',label: 'Very High',color: '#C2410C', textColor: '#FDBA74' },
] as const

interface Props {
  summary: MetricsSummary
}

export default function TIRStackBar({ summary }: Props) {
  return (
    <div className="bg-surface-card rounded-2xl p-4 border border-surface-border">
      <div className="text-[10px] font-bold tracking-widest text-gray-500 uppercase mb-3">
        Time in Zone
      </div>

      {/* Stacked bar */}
      <div className="flex rounded-xl overflow-hidden h-9 gap-px bg-surface-base">
        {ZONES.map(({ key, color, textColor }) => {
          const pct = summary[key] as number
          if (pct < 0.3) return null
          return (
            <div
              key={key}
              style={{ width: `${pct}%`, background: color }}
              className="flex items-center justify-center flex-shrink-0"
            >
              {pct >= 6 && (
                <span
                  className="text-[9px] font-bold tabular-nums"
                  style={{ color: textColor }}
                >
                  {pct.toFixed(0)}%
                </span>
              )}
            </div>
          )
        })}
      </div>

      {/* Legend */}
      <div className="flex flex-wrap gap-x-3 gap-y-1.5 mt-3">
        {ZONES.map(({ key, label, color }) => {
          const pct = summary[key] as number
          return (
            <div key={key} className="flex items-center gap-1.5">
              <div className="w-2 h-2 rounded-sm flex-shrink-0" style={{ background: color }} />
              <span className="text-[10px] text-gray-500">{label}</span>
              <span className="text-[10px] font-semibold text-gray-300 tabular-nums">
                {pct.toFixed(1)}%
              </span>
            </div>
          )
        })}
      </div>
    </div>
  )
}
