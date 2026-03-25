import { AreaChart, Area, XAxis, YAxis, ResponsiveContainer, ReferenceLine, Tooltip } from 'recharts'
import type { IOBPoint } from '@/types/live'
import { format, parseISO } from 'date-fns'

interface Props {
  iob: number
  cob: number
  basalRate: number
  isTempBasal: boolean
  iobCurve: IOBPoint[]
}

function buildChartData(iobCurve: IOBPoint[], cobGrams: number) {
  return iobCurve.map((pt, i) => {
    const elapsed = i * 5
    const cobRemaining = Math.max(0, cobGrams * (1 - elapsed / 180))
    return { time: pt.timestamp, iob: pt.iob_units, cob: cobRemaining }
  })
}

function StatChip({
  label, value, unit, color, glow, extra,
}: {
  label: string
  value: string
  unit: string
  color: string
  glow: string
  extra?: React.ReactNode
}) {
  return (
    <div
      className="flex-1 bg-surface-base rounded-xl p-3 border-l-2"
      style={{ borderColor: color, boxShadow: `inset 0 0 20px rgba(${glow}, 0.06)` }}
    >
      <div className="text-[9px] text-gray-600 uppercase tracking-widest font-semibold">{label}</div>
      <div className="font-display text-2xl mt-0.5 leading-none" style={{ color, textShadow: `0 0 12px rgba(${glow}, 0.4)` }}>
        {value}
        <span className="text-xs font-sans font-medium text-gray-500 ml-1">{unit}</span>
      </div>
      {extra}
    </div>
  )
}

export default function IBCChart({ iob, cob, basalRate, isTempBasal, iobCurve }: Props) {
  const data = buildChartData(iobCurve, cob)

  return (
    <div className="bg-surface-card rounded-2xl border border-surface-border p-4">
      {/* Stat chips */}
      <div className="flex gap-2 mb-4">
        <StatChip
          label="IOB"
          value={iob.toFixed(1)}
          unit="u"
          color="#60A5FA"
          glow="96,165,250"
        />
        <StatChip
          label="COB"
          value={String(cob)}
          unit="g"
          color="#FBBF24"
          glow="251,191,36"
        />
        <StatChip
          label="Basal"
          value={String(+basalRate.toFixed(2))}
          unit="u/h"
          color={isTempBasal ? '#FB923C' : '#A78BFA'}
          glow={isTempBasal ? '251,146,60' : '167,139,250'}
          extra={isTempBasal ? (
            <div className="text-[9px] text-orange-400 font-semibold mt-0.5 uppercase tracking-wide">temp</div>
          ) : undefined}
        />
      </div>

      {/* Stacked area chart */}
      <div style={{ height: 80 }}>
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data} margin={{ top: 4, right: 0, left: -30, bottom: 0 }}>
            <defs>
              <linearGradient id="cobGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%"  stopColor="#FBBF24" stopOpacity={0.45} />
                <stop offset="95%" stopColor="#FBBF24" stopOpacity={0.03} />
              </linearGradient>
              <linearGradient id="iobGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%"  stopColor="#60A5FA" stopOpacity={0.45} />
                <stop offset="95%" stopColor="#60A5FA" stopOpacity={0.03} />
              </linearGradient>
            </defs>
            <XAxis
              dataKey="time"
              tickFormatter={(v) => format(parseISO(v), 'HH:mm')}
              tick={{ fill: '#374151', fontSize: 9, fontFamily: 'Manrope' }}
              axisLine={false}
              tickLine={false}
            />
            <YAxis tick={false} axisLine={false} />
            <ReferenceLine
              y={basalRate * 0.5}
              stroke="#A78BFA"
              strokeDasharray="4 3"
              strokeOpacity={0.5}
            />
            <Area type="monotone" dataKey="cob" stroke="#FBBF24" strokeWidth={1.5} fill="url(#cobGrad)" />
            <Area type="monotone" dataKey="iob" stroke="#60A5FA" strokeWidth={1.5} fill="url(#iobGrad)" />
          </AreaChart>
        </ResponsiveContainer>
      </div>

      {/* Legend */}
      <div className="flex gap-4 mt-2">
        <div className="flex items-center gap-1.5 text-[10px] text-gray-500 font-medium">
          <div className="w-3 h-1 rounded bg-blue-400" />
          IOB decay
        </div>
        <div className="flex items-center gap-1.5 text-[10px] text-gray-500 font-medium">
          <div className="w-3 h-1 rounded bg-amber-400" />
          COB absorption
        </div>
        <div className="flex items-center gap-1.5 text-[10px] text-gray-500 font-medium">
          <div className="w-3 h-0.5 border-t border-dashed border-purple-400" />
          Basal {+basalRate.toFixed(2)} u/h
        </div>
      </div>
    </div>
  )
}
