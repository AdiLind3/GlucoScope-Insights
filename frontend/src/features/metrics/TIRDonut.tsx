import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer } from 'recharts'
import type { MetricsSummary } from '@/types/metrics'

const ZONES = [
  { key: 'very_low_pct',  label: 'Very Low',  color: '#991B1B' },
  { key: 'low_pct',       label: 'Low',        color: '#EF4444' },
  { key: 'tir_pct',       label: 'In Range',   color: '#16A34A' },
  { key: 'high_pct',      label: 'High',       color: '#F97316' },
  { key: 'very_high_pct', label: 'Very High',  color: '#C2410C' },
] as const

interface Props { summary: MetricsSummary }

function CenterLabel({ cx, cy, tir }: { cx: number; cy: number; tir: number }) {
  return (
    <g>
      <text x={cx} y={cy - 8} textAnchor="middle" fill="#10B981"
        fontFamily="Manrope" fontSize={28} fontWeight={700}>
        {tir.toFixed(0)}%
      </text>
      <text x={cx} y={cy + 14} textAnchor="middle" fill="#6B7280"
        fontFamily="Manrope" fontSize={9} fontWeight={700} letterSpacing={2}>
        TIR
      </text>
    </g>
  )
}

export default function TIRDonut({ summary }: Props) {
  const slices = ZONES.map((z) => ({ ...z, value: Math.max(0, summary[z.key] as number) }))
  return (
    <div className="bg-surface-card rounded-2xl p-4 border border-surface-border">
      <div className="text-[10px] font-bold tracking-widest text-gray-500 uppercase mb-3">
        Time in Zone
      </div>
      <div className="flex items-center gap-4">
        <div style={{ width: 140, height: 140, flexShrink: 0 }}>
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie data={slices} cx="50%" cy="50%"
                innerRadius={44} outerRadius={64} dataKey="value" strokeWidth={0} nameKey="label">
                {slices.map((s) => <Cell key={s.key} fill={s.color} />)}
              </Pie>
              {/* cx/cy match the 140x140 fixed container — update both together if size changes */}
              <CenterLabel cx={70} cy={70} tir={summary.tir_pct} />
              <Tooltip
                formatter={(val: number, name: string) => [`${val.toFixed(1)}%`, name]}
                contentStyle={{ background: '#111827', border: '1px solid #1F2937', borderRadius: 12, fontSize: 11 }}
              />
            </PieChart>
          </ResponsiveContainer>
        </div>
        <div className="flex flex-col gap-1.5 flex-1">
          {ZONES.map(({ key, label, color }) => (
            <div key={key} className="flex items-center justify-between">
              <div className="flex items-center gap-1.5">
                <div className="w-2 h-2 rounded-sm flex-shrink-0" style={{ background: color }} />
                <span className="text-[10px] text-gray-500">{label}</span>
              </div>
              <span className="text-[10px] font-semibold text-gray-300 tabular-nums">
                {(summary[key] as number).toFixed(1)}%
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
