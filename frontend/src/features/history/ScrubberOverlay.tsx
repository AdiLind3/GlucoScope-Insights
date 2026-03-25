import { format, parseISO } from 'date-fns'
import type { DayDetail } from '@/types/glucose'
import { reconstructIOB, reconstructCOB } from '@/utils/iobCobReconstruct'

interface Props {
  timestamp: string
  data: DayDetail
}

export default function ScrubberOverlay({ timestamp, data }: Props) {
  if (!timestamp) return null

  const atTime = parseISO(timestamp)
  if (isNaN(atTime.getTime())) return null
  const glucose = data.cgm_readings.find(
    (r) => Math.abs(parseISO(r.timestamp).getTime() - atTime.getTime()) < 5 * 60 * 1000
  )
  const iob = reconstructIOB(data.bolus_events, atTime)
  const cob = reconstructCOB(data.bolus_events, atTime)
  const basal = [...data.basal_events]
    .reverse()
    .find((b) => parseISO(b.timestamp) <= atTime)
  const nearbyBolus = data.bolus_events.filter(
    (b) => Math.abs(parseISO(b.timestamp).getTime() - atTime.getTime()) <= 10 * 60 * 1000
  )

  return (
    <div className="mx-4 mt-2 bg-surface-card border border-surface-border rounded-2xl px-4 py-3">
      <div className="text-[10px] text-gray-500 uppercase tracking-widest mb-2">
        {format(atTime, 'HH:mm')}
      </div>
      <div className="grid grid-cols-2 gap-x-6 gap-y-1.5">
        <Row label="Glucose" value={glucose ? `${glucose.glucose_mg_dl} mg/dL` : '—'} />
        <Row label="IOB" value={`${iob.toFixed(2)}u`} />
        <Row label="COB" value={`${cob.toFixed(0)}g`} />
        <Row label="Basal" value={basal ? `${basal.basal_rate.toFixed(2)} U/hr` : '—'} />
      </div>
      {nearbyBolus.length > 0 && (
        <div className="mt-2 pt-2 border-t border-surface-border">
          <div className="text-[9px] text-gray-600 mb-1">Nearby events</div>
          {nearbyBolus.map((b) => (
            <div key={b.timestamp} className="text-[10px] text-blue-300">
              {format(parseISO(b.timestamp), 'HH:mm')} — {b.insulin_total?.toFixed(1)}u
              {b.carbs_g ? ` / ${b.carbs_g}g` : ''}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-[10px] text-gray-600">{label}</span>
      <span className="text-[10px] font-semibold text-gray-300 tabular-nums">{value}</span>
    </div>
  )
}
