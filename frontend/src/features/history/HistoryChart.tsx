import {
  LineChart, Line, XAxis, YAxis,
  ReferenceLine, ReferenceArea,
  ResponsiveContainer, Tooltip,
} from 'recharts'
import { format, parseISO } from 'date-fns'
import type { GlucoseReading } from '@/types/glucose'

interface Props {
  data: GlucoseReading[]
  height?: number
}

function zoneColor(glucose: number): string {
  if (glucose < 54)  return '#991B1B'
  if (glucose < 70)  return '#B91C1C'
  if (glucose <= 180) return '#059669'
  if (glucose <= 250) return '#B45309'
  return '#C2410C'
}

interface TooltipPayload {
  payload: { timestamp: string; glucose_mg_dl: number }
}

function GlucoseTooltip({
  active,
  payload,
}: {
  active?: boolean
  payload?: TooltipPayload[]
}) {
  if (!active || !payload?.length) return null
  const pt = payload[0].payload
  return (
    <div className="bg-surface-card border border-surface-border rounded-xl px-3 py-2 shadow-lg text-xs">
      <div
        className="font-display text-2xl leading-none"
        style={{ color: zoneColor(pt.glucose_mg_dl) }}
      >
        {pt.glucose_mg_dl}
        <span className="text-[10px] text-gray-500 font-sans ml-1">mg/dL</span>
      </div>
      <div className="text-gray-500 mt-0.5">
        {format(parseISO(pt.timestamp), 'MMM d, HH:mm')}
      </div>
    </div>
  )
}

export default function HistoryChart({ data, height = 240 }: Props) {
  if (!data.length) return null

  const step = Math.max(1, Math.floor(data.length / 4))
  const ticks = [0, step, step * 2, step * 3, data.length - 1]
    .map((i) => data[Math.min(i, data.length - 1)]?.timestamp)
    .filter(Boolean) as string[]

  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart
          data={data}
          margin={{ top: 8, right: 8, left: -22, bottom: 0 }}
        >
          {/* Zone reference bands */}
          <ReferenceArea y1={0}   y2={54}  fill="#991B1B" fillOpacity={0.14} />
          <ReferenceArea y1={54}  y2={70}  fill="#B91C1C" fillOpacity={0.10} />
          <ReferenceArea y1={70}  y2={180} fill="#047857" fillOpacity={0.06} />
          <ReferenceArea y1={180} y2={250} fill="#B45309" fillOpacity={0.10} />
          <ReferenceArea y1={250} y2={400} fill="#C2410C" fillOpacity={0.12} />

          {/* Zone boundary lines */}
          <ReferenceLine y={70}  stroke="#B91C1C" strokeDasharray="3 3" strokeOpacity={0.35} />
          <ReferenceLine y={180} stroke="#B45309" strokeDasharray="3 3" strokeOpacity={0.35} />

          <XAxis
            dataKey="timestamp"
            ticks={ticks}
            tickFormatter={(v) => format(parseISO(v), 'MMM d')}
            tick={{ fill: '#374151', fontSize: 9, fontFamily: 'Manrope' }}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            domain={[40, 350]}
            ticks={[70, 180, 250]}
            tick={{ fill: '#374151', fontSize: 9, fontFamily: 'Manrope' }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip content={<GlucoseTooltip />} />
          <Line
            type="monotone"
            dataKey="glucose_mg_dl"
            stroke="#059669"
            strokeWidth={1.5}
            dot={false}
            activeDot={{ r: 4, fill: '#059669', strokeWidth: 0 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
