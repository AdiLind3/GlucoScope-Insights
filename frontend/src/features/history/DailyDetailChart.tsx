import { format, parseISO, eachHourOfInterval, startOfDay, endOfDay } from 'date-fns'
import {
  LineChart, BarChart, ComposedChart,
  Line, Bar, Area,
  XAxis, YAxis, ReferenceLine, ReferenceArea,
  Tooltip, ResponsiveContainer, CartesianGrid,
} from 'recharts'
import type { DayDetail } from '@/types/glucose'
import type { IOBPoint } from '@/types/glucose'

const SYNC = 'daily'

function zoneColor(mg: number): string {
  if (mg < 54)   return '#991B1B'
  if (mg < 70)   return '#EF4444'
  if (mg <= 180) return '#16A34A'
  if (mg <= 250) return '#F97316'
  return '#C2410C'
}

function fmtTime(ts: string) { return format(parseISO(ts), 'HH:mm') }

const ttStyle = { background: '#111827', border: '1px solid #1F2937', borderRadius: 10, fontSize: 11 }

interface DotProps {
  cx?: number
  cy?: number
  payload?: { glucose_mg_dl?: number }
}

function ColoredDot({ cx, cy, payload }: DotProps) {
  if (cx == null || cy == null || !payload?.glucose_mg_dl) return null
  return <circle cx={cx} cy={cy} r={2.5} fill={zoneColor(payload.glucose_mg_dl)} stroke="none" />
}

function GlucosePanel({ data, onScrub, scrubTimestamp }: {
  data: DayDetail
  onScrub?: (ts: string) => void
  scrubTimestamp?: string
}) {
  const dayDate = parseISO(data.date)
  const ticks = eachHourOfInterval({ start: startOfDay(dayDate), end: endOfDay(dayDate) })
    .filter((_, i) => i % 2 === 0)
    .map((d) => format(d, "yyyy-MM-dd'T'HH:mm:ss"))
  return (
    <div style={{ height: 170 }}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data.cgm_readings} syncId={SYNC}
          margin={{ top: 6, right: 8, left: -22, bottom: 0 }}
          onMouseMove={(chartData) => {
            if (chartData.activeLabel) onScrub?.(chartData.activeLabel as string)
          }}
          onMouseLeave={() => onScrub?.('')}
        >
          <ReferenceArea y1={0}   y2={54}  fill="#991B1B" fillOpacity={0.12} />
          <ReferenceArea y1={54}  y2={70}  fill="#EF4444" fillOpacity={0.08} />
          <ReferenceArea y1={70}  y2={180} fill="#16A34A" fillOpacity={0.05} />
          <ReferenceArea y1={180} y2={250} fill="#F97316" fillOpacity={0.08} />
          <ReferenceArea y1={250} y2={400} fill="#C2410C" fillOpacity={0.10} />
          <ReferenceLine y={70}  stroke="#EF4444" strokeDasharray="3 3" strokeOpacity={0.3} />
          <ReferenceLine y={180} stroke="#F97316" strokeDasharray="3 3" strokeOpacity={0.3} />
          {scrubTimestamp && (
            <ReferenceLine x={scrubTimestamp} stroke="#6EE7B7" strokeWidth={1.5} strokeOpacity={0.8} />
          )}
          {data.bolus_events.map((b) => (
            <ReferenceLine key={`${b.timestamp}-${b.bolus_type ?? 'bolus'}`} x={b.timestamp} stroke="#60A5FA"
              strokeOpacity={0.5} strokeWidth={1.5} strokeDasharray="2 3"
              label={{ value: b.insulin_total ? `${b.insulin_total.toFixed(1)}u` : '',
                position: 'insideTopRight', fontSize: 8, fill: '#93C5FD' }} />
          ))}
          <CartesianGrid stroke="#1F2937" strokeOpacity={0.3} vertical={false} />
          <XAxis dataKey="timestamp" ticks={ticks} tickFormatter={fmtTime}
            tick={{ fill: '#4B5563', fontSize: 9 }} axisLine={false} tickLine={false} />
          <YAxis domain={[40, 350]} ticks={[70, 140, 180, 250]}
            tick={{ fill: '#4B5563', fontSize: 9 }} axisLine={false} tickLine={false} />
          <Tooltip formatter={(v: number) => [`${v} mg/dL`]}
            labelFormatter={fmtTime}
            contentStyle={ttStyle} />
          <Line type="monotone" dataKey="glucose_mg_dl" strokeWidth={0}
            dot={<ColoredDot />} activeDot={{ r: 4, fill: '#10B981' }} connectNulls={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

function CarbsPanel({ data }: { data: DayDetail }) {
  const carbData = data.bolus_events.filter((b) => (b.carbs_g ?? 0) > 0)
    .map((b) => ({ timestamp: b.timestamp, carbs_g: b.carbs_g ?? 0 }))
  if (!carbData.length) return null
  return (
    <div style={{ height: 65 }}>
      <div className="text-[9px] text-gray-600 px-3 mb-1">Carbs (g)</div>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={carbData} syncId={SYNC} margin={{ top: 0, right: 8, left: -22, bottom: 0 }}>
          <XAxis dataKey="timestamp" tickFormatter={fmtTime}
            tick={{ fill: '#4B5563', fontSize: 9 }} axisLine={false} tickLine={false} />
          <YAxis tick={{ fill: '#4B5563', fontSize: 9 }} axisLine={false} tickLine={false} />
          <Tooltip formatter={(v: number) => [`${v}g`, 'Carbs']}
            labelFormatter={fmtTime}
            contentStyle={ttStyle} />
          <Bar dataKey="carbs_g" fill="#F59E0B" radius={[3, 3, 0, 0]} maxBarSize={20} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

function BasalPanel({ data }: { data: DayDetail }) {
  if (!data.basal_events.length) return null
  return (
    <div style={{ height: 75 }}>
      <div className="text-[9px] text-gray-600 px-3 mb-1">Basal (U/hr)</div>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data.basal_events} syncId={SYNC}
          margin={{ top: 0, right: 8, left: -22, bottom: 0 }}>
          <XAxis dataKey="timestamp" tickFormatter={fmtTime}
            tick={{ fill: '#4B5563', fontSize: 9 }} axisLine={false} tickLine={false} />
          <YAxis tick={{ fill: '#4B5563', fontSize: 9 }} axisLine={false} tickLine={false} />
          <Tooltip formatter={(v: number) => [`${v.toFixed(2)} U/hr`]}
            labelFormatter={fmtTime}
            contentStyle={ttStyle} />
          <Area type="stepAfter" dataKey="basal_rate" stroke="#818CF8" fill="#818CF8"
            fillOpacity={0.15} strokeWidth={1.5} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  )
}

function IOBPanel({ iobCurve }: { iobCurve: IOBPoint[] }) {
  if (!iobCurve.length) return null
  return (
    <div style={{ height: 75 }}>
      <div className="text-[9px] text-gray-600 px-3 mb-1">IOB (units)</div>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={iobCurve} syncId={SYNC}
          margin={{ top: 0, right: 8, left: -22, bottom: 4 }}>
          <XAxis dataKey="timestamp" tickFormatter={fmtTime}
            tick={{ fill: '#4B5563', fontSize: 9 }} axisLine={false} tickLine={false} />
          <YAxis tick={{ fill: '#4B5563', fontSize: 9 }} axisLine={false} tickLine={false} />
          <Tooltip formatter={(v: number) => [`${v.toFixed(2)}u`, 'IOB']}
            labelFormatter={fmtTime}
            contentStyle={ttStyle} />
          <Area type="monotone" dataKey="iob_units" stroke="#A78BFA" fill="#A78BFA"
            fillOpacity={0.2} strokeWidth={1.5} dot={false} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  )
}

interface Props { data: DayDetail; iobCurve: IOBPoint[]; onScrub?: (ts: string) => void; scrubTimestamp?: string }

export default function DailyDetailChart({ data, iobCurve, onScrub, scrubTimestamp }: Props) {
  return (
    <div className="bg-surface-card rounded-2xl border border-surface-border py-3 mx-4">
      <GlucosePanel data={data} onScrub={onScrub} scrubTimestamp={scrubTimestamp} />
      <CarbsPanel data={data} />
      <BasalPanel data={data} />
      <IOBPanel iobCurve={iobCurve} />
    </div>
  )
}
