import { format } from 'date-fns'
import {
  LineChart, Line, XAxis, YAxis, ReferenceArea,
  CartesianGrid, Tooltip, ResponsiveContainer,
} from 'recharts'
import { useAGP } from '@/hooks/useAGP'
import SkeletonCard from '@/shared/SkeletonCard'

const ttStyle = { background: '#111827', border: '1px solid #1F2937', borderRadius: 10, fontSize: 11 }

function fmtHour(minutes: number): string {
  return format(new Date(0, 0, 0, Math.floor(minutes / 60), minutes % 60), 'HH:mm')
}

export default function TrendsTab() {
  const { data: slots = [], isLoading } = useAGP()

  if (isLoading) return <div className="p-4"><SkeletonCard className="h-72" /></div>

  if (!slots.length) return (
    <div className="p-4 text-center text-sm text-gray-600 py-16">No trend data available</div>
  )

  const buckets: Record<number, number[]> = {}
  for (const slot of slots) {
    const bucket = Math.floor(slot.time_of_day_min / 30) * 30
    ;(buckets[bucket] ??= []).push(slot.median)
  }
  const chartData = Object.entries(buckets)
    .sort(([a], [b]) => Number(a) - Number(b))
    .map(([min, vals]) => ({
      time: Number(min),
      median: Math.round(vals.reduce((s, v) => s + v, 0) / vals.length),
    }))

  return (
    <div className="p-4 space-y-4">
      <div className="text-[10px] font-bold tracking-widest text-gray-500 uppercase">
        Time of Day
      </div>
      <div className="bg-surface-card rounded-2xl border border-surface-border py-4">
        <div style={{ height: 240 }}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData} margin={{ top: 6, right: 12, left: -22, bottom: 0 }}>
              <ReferenceArea y1={70} y2={180} fill="#16A34A" fillOpacity={0.06} />
              <CartesianGrid stroke="#1F2937" strokeOpacity={0.3} vertical={false} />
              <XAxis dataKey="time" tickFormatter={fmtHour}
                ticks={[0, 360, 720, 1080, 1440]}
                tick={{ fill: '#4B5563', fontSize: 9 }} axisLine={false} tickLine={false} />
              <YAxis domain={[40, 350]} ticks={[70, 140, 180, 250]}
                tick={{ fill: '#4B5563', fontSize: 9 }} axisLine={false} tickLine={false} />
              <Tooltip
                formatter={(v: number) => [`${v} mg/dL`, 'Median']}
                labelFormatter={(m: number) => fmtHour(Number(m))}
                contentStyle={ttStyle}
              />
              <Line type="monotone" dataKey="median" stroke="#10B981" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
        <div className="px-4 pt-2 text-[10px] text-gray-600">
          Median glucose across all days in selected range, by 30-minute window
        </div>
      </div>
    </div>
  )
}
