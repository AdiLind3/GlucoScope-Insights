import {
  LineChart, Line, ReferenceLine, ReferenceArea,
  XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid,
} from 'recharts'
import type { GlucoseReading } from '@/types/glucose'
import type { IOBPoint } from '@/types/live'
import { format, parseISO } from 'date-fns'

// Internal chart point — merges actual readings + future predictions onto one timeline.
// predicted is null for all history points; actual is null for all prediction points.
// When prediction feature lands, populate predictionData and the dashed line appears
// automatically — no chart restructuring needed.
interface ChartPoint {
  timestamp: string
  actual: number | null
  predicted: number | null
  iob: number | null
  cob: number | null
}

interface Props {
  data: GlucoseReading[]
  predictionData?: GlucoseReading[]
  iobCurve?: IOBPoint[]
  cobGrams?: number
  height?: number
}

function zoneColor(mg: number): string {
  if (mg < 54)   return '#991B1B'
  if (mg < 70)   return '#f87171'
  if (mg <= 180) return '#10b981'
  if (mg <= 250) return '#fbbf24'
  return '#f97316'
}

function buildChartData(
  data: GlucoseReading[],
  predictionData: GlucoseReading[],
  iobCurve: IOBPoint[],
  cobGrams: number,
): ChartPoint[] {
  // Build IOB/COB lookup by timestamp for prediction points
  const iobMap = new Map<string, number>()
  const cobMap = new Map<string, number>()
  const refTime = iobCurve.length ? parseISO(iobCurve[0].timestamp).getTime() : 0

  iobCurve.forEach((pt) => {
    const elapsedMin = (parseISO(pt.timestamp).getTime() - refTime) / 60_000
    iobMap.set(pt.timestamp, pt.iob_units)
    cobMap.set(pt.timestamp, Math.max(0, cobGrams * (1 - elapsedMin / 180)))
  })

  const predictionTimes = new Set(predictionData.map((p) => p.timestamp))

  // Merge and sort all timestamps numerically.
  // Both history (Z-suffixed UTC) and prediction (Z-suffixed UTC) strings are sortable this
  // way; numeric comparison is also robust if the format ever drifts.
  const allTimestamps = [
    ...data.map((r) => r.timestamp),
    ...predictionData.map((r) => r.timestamp),
  ].sort((a, b) => new Date(a).getTime() - new Date(b).getTime())

  const actualMap = new Map(data.map((r) => [r.timestamp, r.glucose_mg_dl]))
  const predictedMap = new Map(predictionData.map((r) => [r.timestamp, r.glucose_mg_dl]))

  return allTimestamps.map((ts) => ({
    timestamp: ts,
    actual:    actualMap.get(ts)    ?? null,
    predicted: predictedMap.get(ts) ?? null,
    iob:       predictionTimes.has(ts) ? (iobMap.get(ts) ?? null) : null,
    cob:       predictionTimes.has(ts) ? (cobMap.get(ts) ?? null) : null,
  }))
}

function CustomDot(props: any) {
  const { cx, cy, index, chartData } = props
  if (index !== chartData.length - 1) return null
  const pt: ChartPoint = chartData[index]
  const mg = pt.actual ?? pt.predicted ?? 120
  const color = zoneColor(mg)
  return (
    <g>
      <circle cx={cx} cy={cy} r={6} fill={color} fillOpacity={0.25} />
      <circle cx={cx} cy={cy} r={3} fill={color} />
    </g>
  )
}

function CustomTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null

  const pt: ChartPoint = payload[0]?.payload
  const mg = pt.actual ?? pt.predicted
  if (mg == null) return null

  const color = zoneColor(mg)
  const isPrediction = pt.actual == null

  return (
    <div className="bg-surface-card border border-surface-border rounded-xl px-3 py-2.5 text-xs shadow-xl min-w-[110px]">
      {/* Glucose value */}
      <div className="flex items-baseline gap-1.5 mb-1">
        <span className="font-display text-xl leading-none" style={{ color }}>{mg}</span>
        <span className="text-gray-600 font-medium">mg/dL</span>
        {isPrediction && (
          <span className="ml-auto text-[9px] text-violet-400 font-semibold uppercase tracking-wide">predicted</span>
        )}
      </div>

      <div className="text-gray-500 font-medium mb-1.5">
        {label ? format(parseISO(label), 'HH:mm') : ''}
      </div>

      {/* IOB/COB — shown for prediction points; extendable to historical reconstruction */}
      {(pt.iob != null || pt.cob != null) && (
        <div className="border-t border-surface-hover pt-1.5 mt-1 flex gap-3">
          {pt.iob != null && (
            <div>
              <div className="text-[9px] text-gray-600 uppercase tracking-wide">IOB</div>
              <div className="text-blue-400 font-semibold">{pt.iob.toFixed(1)} u</div>
            </div>
          )}
          {pt.cob != null && (
            <div>
              <div className="text-[9px] text-gray-600 uppercase tracking-wide">COB</div>
              <div className="text-amber-400 font-semibold">{Math.round(pt.cob)} g</div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export default function GlucoseTrace({
  data,
  predictionData = [],
  iobCurve = [],
  cobGrams = 0,
  height = 160,
}: Props) {
  const chartData = buildChartData(data, predictionData, iobCurve, cobGrams)
  const lastActualIndex = chartData.findLastIndex((pt) => pt.actual != null)

  return (
    <div className="px-2" style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={chartData} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
          {/* Zone bands */}
          <ReferenceArea y1={250}          fill="#EA580C" fillOpacity={0.07} />
          <ReferenceArea y1={180} y2={250} fill="#F59E0B" fillOpacity={0.07} />
          <ReferenceArea y1={70}  y2={180} fill="#059669" fillOpacity={0.05} />
          <ReferenceArea y1={54}  y2={70}  fill="#DC2626" fillOpacity={0.07} />
          <ReferenceArea          y2={54}  fill="#991B1B" fillOpacity={0.11} />

          {/* Target threshold lines */}
          <ReferenceLine y={180} stroke="#F59E0B" strokeOpacity={0.25} strokeDasharray="4 4" />
          <ReferenceLine y={70}  stroke="#DC2626" strokeOpacity={0.25} strokeDasharray="4 4" />

          {/* "Now" divider — separates history from predictions */}
          {predictionData.length > 0 && chartData[lastActualIndex] && (
            <ReferenceLine
              x={chartData[lastActualIndex].timestamp}
              stroke="#4B5563"
              strokeOpacity={0.5}
              strokeDasharray="2 4"
            />
          )}

          <CartesianGrid stroke="#1F2937" strokeOpacity={0.4} vertical={false} />
          <XAxis
            dataKey="timestamp"
            tickFormatter={(v) => format(parseISO(v), 'HH:mm')}
            tick={{ fill: '#4B5563', fontSize: 10, fontFamily: 'Manrope' }}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            domain={[40, 300]}
            tick={{ fill: '#4B5563', fontSize: 10, fontFamily: 'Manrope' }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip content={<CustomTooltip />} />

          {/* Actual readings — solid green line */}
          <Line
            type="monotone"
            dataKey="actual"
            stroke="#10b981"
            strokeWidth={2}
            dot={<CustomDot chartData={chartData} />}
            activeDot={{ r: 5, fill: '#10b981', stroke: '#0A0A0F', strokeWidth: 2 }}
            connectNulls={false}
          />

          {/* Prediction line — dashed violet, only renders when predictionData is populated */}
          <Line
            type="monotone"
            dataKey="predicted"
            stroke="#8B5CF6"
            strokeWidth={2}
            strokeDasharray="6 3"
            strokeOpacity={0.75}
            dot={false}
            activeDot={{ r: 4, fill: '#8B5CF6', stroke: '#0A0A0F', strokeWidth: 2 }}
            connectNulls={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
