import {
  ComposedChart,
  Area,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ReferenceLine,
  ResponsiveContainer,
  CartesianGrid,
} from 'recharts'
import type { AGPSlot } from '@/types/metrics'

interface Point {
  minuteOfDay: number
  p10: number
  innerBand: number
  outerBandTop: number
  median: number
}

function buildPoints(slots: AGPSlot[]): Point[] {
  return slots.map((s) => ({
    minuteOfDay: s.time_of_day_min,
    p10: s.p10,
    innerBand: Math.max(0, s.p75 - s.p10),
    outerBandTop: Math.max(0, s.p90 - s.p75),
    median: s.median,
  }))
}

function fmtHour(min: number): string {
  const h = Math.floor(min / 60)
  return h === 0 ? '12a' : h < 12 ? `${h}a` : h === 12 ? '12p' : `${h - 12}p`
}

const ttStyle = {
  background: '#111827',
  border: '1px solid #1F2937',
  borderRadius: 10,
  fontSize: 11,
}

interface Props {
  slots: AGPSlot[]
  height?: number
}

export default function AGPChart({ slots, height = 300 }: Props) {
  if (!slots.length) return (
    <div className="flex items-center justify-center text-xs text-gray-600" style={{ height }}>
      No AGP data available
    </div>
  )
  const points = buildPoints(slots)
  const xTicks = [0, 180, 360, 540, 720, 900, 1080, 1260, 1435]

  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={points} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
          <CartesianGrid stroke="#1F2937" strokeOpacity={0.3} vertical={false} />
          <XAxis
            dataKey="minuteOfDay"
            type="number"
            domain={[0, 1435]}
            ticks={xTicks}
            tickFormatter={fmtHour}
            tick={{ fill: '#4B5563', fontSize: 9 }}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            domain={[40, 350]}
            ticks={[54, 70, 140, 180, 250]}
            tick={{ fill: '#4B5563', fontSize: 9 }}
            axisLine={false}
            tickLine={false}
          />
          <ReferenceLine y={70} stroke="#EF4444" strokeDasharray="4 4" strokeOpacity={0.4} />
          <ReferenceLine y={180} stroke="#F97316" strokeDasharray="4 4" strokeOpacity={0.4} />
          <Tooltip
            formatter={(v: number, name: string) => [`${Math.round(v)} mg/dL`, name]}
            labelFormatter={(min: number) => fmtHour(min)}
            contentStyle={ttStyle}
          />
          {/* Stack: p10 base (invisible) -> inner band -> outer band cap */}
          <Area type="monotone" dataKey="p10" stroke="none" fill="none" stackId="agp" hide={true} />
          <Area
            type="monotone"
            dataKey="innerBand"
            stroke="none"
            fill="#374151"
            fillOpacity={0.6}
            stackId="agp"
            name="25-75th pct"
            hide={true}
          />
          <Area
            type="monotone"
            dataKey="outerBandTop"
            stroke="none"
            fill="#374151"
            fillOpacity={0.3}
            stackId="agp"
            name="10-90th pct"
            hide={true}
          />
          {/* Median line on top (not stacked) */}
          <Line
            type="monotone"
            dataKey="median"
            stroke="#F9FAFB"
            strokeWidth={2}
            dot={false}
            activeDot={{ r: 4, fill: '#F9FAFB' }}
            name="Median"
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  )
}
