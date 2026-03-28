import {
  LineChart, Line, ReferenceLine, ReferenceArea,
  XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid,
} from 'recharts'
import type { GlucoseReading } from '@/types/glucose'
import type { IOBPoint } from '@/types/live'
import type { PastPredictionPoint } from '@/types/predictions'
import { format, parseISO } from 'date-fns'

// Internal chart point — merges actual readings + future predictions onto one timeline.
// actual is null for all prediction points; prediction fields are null for history points.
// pastEnsemble/pastRidgeRF/pastGluformer hold stored past predictions (accuracy view).
interface ChartPoint {
  timestamp: string
  actual: number | null
  predicted: number | null      // future ensemble
  ridgeRF: number | null        // future ridge+rf
  gluformer: number | null      // future gluformer
  pastEnsemble: number | null   // accuracy: what ensemble predicted for this past time
  pastRidgeRF: number | null
  pastGluformer: number | null
  iob: number | null
  cob: number | null
}

interface Props {
  data: GlucoseReading[]
  predictionData?: GlucoseReading[]        // ensemble future
  ridgeRFData?: GlucoseReading[]           // ridge_rf future
  gluformerData?: GlucoseReading[]         // gluformer future
  pastPredictions?: PastPredictionPoint[]  // accuracy history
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
  ridgeRFData: GlucoseReading[],
  gluformerData: GlucoseReading[],
  pastPredictions: PastPredictionPoint[],
  iobCurve: IOBPoint[],
  cobGrams: number,
): ChartPoint[] {
  const iobMap = new Map<string, number>()
  const cobMap = new Map<string, number>()
  const refTime = iobCurve.length ? parseISO(iobCurve[0].timestamp).getTime() : 0

  iobCurve.forEach((pt) => {
    const elapsedMin = (parseISO(pt.timestamp).getTime() - refTime) / 60_000
    iobMap.set(pt.timestamp, pt.iob_units)
    cobMap.set(pt.timestamp, Math.max(0, cobGrams * (1 - elapsedMin / 180)))
  })

  const predictionTimes = new Set([
    ...predictionData.map((p) => p.timestamp),
    ...ridgeRFData.map((p) => p.timestamp),
    ...gluformerData.map((p) => p.timestamp),
  ])

  // Numeric sort handles mixed formats (Z-suffixed UTC + any drift) correctly.
  const allTimestamps = [
    ...data.map((r) => r.timestamp),
    ...predictionData.map((r) => r.timestamp),
    ...ridgeRFData.map((r) => r.timestamp),
    ...gluformerData.map((r) => r.timestamp),
  ]
    .filter((ts, i, arr) => arr.indexOf(ts) === i)
    .sort((a, b) => new Date(a).getTime() - new Date(b).getTime())

  const actualMap = new Map(data.map((r) => [r.timestamp, r.glucose_mg_dl]))
  const predictedMap = new Map(predictionData.map((r) => [r.timestamp, r.glucose_mg_dl]))
  const ridgeRFMap = new Map(ridgeRFData.map((r) => [r.timestamp, r.glucose_mg_dl]))
  const gluformerMap = new Map(gluformerData.map((r) => [r.timestamp, r.glucose_mg_dl]))

  // Past predictions are keyed by target_time — snap to nearest history timestamp (±2.5 min).
  const pastEnsembleMap = new Map<string, number>()
  const pastRidgeRFMap = new Map<string, number>()
  const pastGluformerMap = new Map<string, number>()
  const historyTsMs = new Map(data.map((r) => [new Date(r.timestamp).getTime(), r.timestamp]))

  for (const pt of pastPredictions) {
    const targetMs = new Date(pt.target_time).getTime()
    // Find closest history timestamp within 2.5 min
    let bestTs: string | undefined
    let bestDiff = Infinity
    for (const [tsMs, ts] of historyTsMs) {
      const diff = Math.abs(tsMs - targetMs)
      if (diff < bestDiff && diff <= 150_000) { bestTs = ts; bestDiff = diff }
    }
    if (!bestTs) continue
    if (pt.ensemble != null) pastEnsembleMap.set(bestTs, pt.ensemble)
    if (pt.ridge_rf != null) pastRidgeRFMap.set(bestTs, pt.ridge_rf)
    if (pt.gluformer != null) pastGluformerMap.set(bestTs, pt.gluformer)
  }

  return allTimestamps.map((ts) => ({
    timestamp:     ts,
    actual:        actualMap.get(ts)        ?? null,
    predicted:     predictedMap.get(ts)     ?? null,
    ridgeRF:       ridgeRFMap.get(ts)       ?? null,
    gluformer:     gluformerMap.get(ts)     ?? null,
    pastEnsemble:  pastEnsembleMap.get(ts)  ?? null,
    pastRidgeRF:   pastRidgeRFMap.get(ts)   ?? null,
    pastGluformer: pastGluformerMap.get(ts) ?? null,
    iob:           predictionTimes.has(ts) ? (iobMap.get(ts) ?? null) : null,
    cob:           predictionTimes.has(ts) ? (cobMap.get(ts) ?? null) : null,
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
  const mg = pt.actual ?? pt.predicted ?? pt.ridgeRF ?? pt.gluformer
  if (mg == null) return null

  const color = zoneColor(mg)
  const isPrediction = pt.actual == null

  return (
    <div className="bg-surface-card border border-surface-border rounded-xl px-3 py-2.5 text-xs shadow-xl min-w-[120px]">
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

      {/* Future prediction breakdown */}
      {isPrediction && (pt.ridgeRF != null || pt.gluformer != null) && (
        <div className="border-t border-surface-hover pt-1.5 mt-1 flex gap-3">
          {pt.predicted != null && (
            <div>
              <div className="text-[9px] text-gray-600 uppercase tracking-wide">Ensemble</div>
              <div className="font-semibold" style={{ color: '#8B5CF6' }}>{Math.round(pt.predicted)}</div>
            </div>
          )}
          {pt.ridgeRF != null && (
            <div>
              <div className="text-[9px] text-gray-600 uppercase tracking-wide">Ridge+RF</div>
              <div className="font-semibold" style={{ color: '#3B82F6' }}>{Math.round(pt.ridgeRF)}</div>
            </div>
          )}
          {pt.gluformer != null && (
            <div>
              <div className="text-[9px] text-gray-600 uppercase tracking-wide">Gluformer</div>
              <div className="font-semibold" style={{ color: '#F59E0B' }}>{Math.round(pt.gluformer)}</div>
            </div>
          )}
        </div>
      )}

      {/* Past accuracy breakdown — shown for history points that have stored predictions */}
      {!isPrediction && (pt.pastEnsemble != null || pt.pastRidgeRF != null || pt.pastGluformer != null) && (
        <div className="border-t border-surface-hover pt-1.5 mt-1">
          <div className="text-[9px] text-gray-600 uppercase tracking-wide mb-1">Predicted</div>
          <div className="flex gap-3">
            {pt.pastEnsemble != null && (
              <div>
                <div className="text-[9px] text-gray-600">Ensemble</div>
                <div className="font-semibold" style={{ color: '#8B5CF6' }}>{Math.round(pt.pastEnsemble)}</div>
              </div>
            )}
            {pt.pastRidgeRF != null && (
              <div>
                <div className="text-[9px] text-gray-600">Ridge+RF</div>
                <div className="font-semibold" style={{ color: '#3B82F6' }}>{Math.round(pt.pastRidgeRF)}</div>
              </div>
            )}
            {pt.pastGluformer != null && (
              <div>
                <div className="text-[9px] text-gray-600">Gluformer</div>
                <div className="font-semibold" style={{ color: '#F59E0B' }}>{Math.round(pt.pastGluformer)}</div>
              </div>
            )}
          </div>
        </div>
      )}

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
  ridgeRFData = [],
  gluformerData = [],
  pastPredictions = [],
  iobCurve = [],
  cobGrams = 0,
  height = 160,
}: Props) {
  const chartData = buildChartData(data, predictionData, ridgeRFData, gluformerData, pastPredictions, iobCurve, cobGrams)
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

          {/* Target threshold lines — kept faint so prediction lines dominate visually */}
          <ReferenceLine y={180} stroke="#F59E0B" strokeOpacity={0.15} strokeDasharray="3 6" />
          <ReferenceLine y={70}  stroke="#DC2626" strokeOpacity={0.15} strokeDasharray="3 6" />

          {/* "Now" divider — separates history from predictions */}
          {(predictionData.length > 0 || ridgeRFData.length > 0 || gluformerData.length > 0) && chartData[lastActualIndex] && (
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

          {/* Ensemble prediction — dashed violet */}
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

          {/* Ridge+RF prediction — dashed blue */}
          <Line
            type="monotone"
            dataKey="ridgeRF"
            stroke="#3B82F6"
            strokeWidth={2}
            strokeDasharray="5 3"
            strokeOpacity={0.75}
            dot={false}
            activeDot={{ r: 4, fill: '#3B82F6', stroke: '#0A0A0F', strokeWidth: 2 }}
            connectNulls={false}
          />

          {/* Gluformer prediction — dashed amber */}
          <Line
            type="monotone"
            dataKey="gluformer"
            stroke="#F59E0B"
            strokeWidth={2}
            strokeDasharray="5 3"
            strokeOpacity={0.75}
            dot={false}
            activeDot={{ r: 4, fill: '#F59E0B', stroke: '#0A0A0F', strokeWidth: 2 }}
            connectNulls={false}
          />

          {/* Past accuracy lines — history portion only */}
          <Line
            type="monotone"
            dataKey="pastEnsemble"
            stroke="#8B5CF6"
            strokeWidth={1.5}
            strokeDasharray="6 2"
            strokeOpacity={0.35}
            dot={false}
            activeDot={false}
            connectNulls={false}
          />
          <Line
            type="monotone"
            dataKey="pastRidgeRF"
            stroke="#3B82F6"
            strokeWidth={1.5}
            strokeDasharray="6 2"
            strokeOpacity={0.35}
            dot={false}
            activeDot={false}
            connectNulls={false}
          />
          <Line
            type="monotone"
            dataKey="pastGluformer"
            stroke="#F59E0B"
            strokeWidth={1.5}
            strokeDasharray="6 2"
            strokeOpacity={0.35}
            dot={false}
            activeDot={false}
            connectNulls={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
