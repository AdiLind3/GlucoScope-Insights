import { useState } from 'react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend,
  ScatterChart, Scatter, ReferenceLine, ResponsiveContainer,
} from 'recharts'
import { useAccuracy } from '@/hooks/useAccuracy'
import SkeletonCard from '@/shared/SkeletonCard'
import type { ModelAccuracy, HorizonMetrics } from '@/types/predictions'

const HOURS_OPTIONS = [
  { label: '24h', value: 24 },
  { label: '7d',  value: 168 },
  { label: '30d', value: 720 },
]

const MODEL_LABELS: Record<string, string> = {
  ensemble: 'Ensemble',
  ridge_rf: 'Ridge+RF',
  gluformer: 'Gluformer',
}

const HORIZON_LABELS = ['h15', 'h30', 'h60'] as const
const HORIZON_DISPLAY: Record<string, string> = { h15: '15 min', h30: '30 min', h60: '60 min' }

function mardColor(mard: number): string {
  if (mard < 10) return '#059669'
  if (mard < 15) return '#F59E0B'
  return '#EF4444'
}

interface MardGaugeProps {
  label: string
  base?: number
  finetuned?: number
}

function MardGauge({ label, base, finetuned }: MardGaugeProps) {
  return (
    <div className="flex items-center gap-3 py-2 border-b border-surface-border last:border-0">
      <div className="w-20 text-xs text-gray-400 font-semibold">{MODEL_LABELS[label] ?? label}</div>
      <div className="flex gap-4 flex-1">
        {base !== undefined && (
          <div className="flex flex-col items-center">
            <span className="text-[10px] text-gray-600">Base</span>
            <span className="font-display text-lg tracking-wider" style={{ color: mardColor(base) }}>
              {base.toFixed(1)}%
            </span>
          </div>
        )}
        {finetuned !== undefined && (
          <div className="flex flex-col items-center">
            <span className="text-[10px] text-blue-400">Fine-tuned</span>
            <span className="font-display text-lg tracking-wider" style={{ color: mardColor(finetuned) }}>
              {finetuned.toFixed(1)}%
            </span>
          </div>
        )}
        {base !== undefined && finetuned !== undefined && (
          <div className="flex flex-col items-center justify-center">
            <span className="text-[10px] text-gray-600">Delta</span>
            <span
              className="text-sm font-bold"
              style={{ color: finetuned < base ? '#059669' : '#EF4444' }}
            >
              {finetuned < base ? '-' : '+'}{Math.abs(finetuned - base).toFixed(1)}%
            </span>
          </div>
        )}
      </div>
    </div>
  )
}

function buildRmseBarData(
  base: Record<string, ModelAccuracy>,
  finetuned: Record<string, ModelAccuracy>,
) {
  return HORIZON_LABELS.map((h) => {
    const row: Record<string, number | string> = { horizon: HORIZON_DISPLAY[h] }
    for (const model of Object.keys(MODEL_LABELS)) {
      const bVal = base[model]?.[h]?.rmse
      const fVal = finetuned[model]?.[h]?.rmse
      if (bVal !== undefined) row[`${model}_base`] = bVal
      if (fVal !== undefined) row[`${model}_ft`] = fVal
    }
    return row
  })
}

function buildClarkeScatter(accuracy: Record<string, ModelAccuracy>) {
  const points: { x: number; y: number }[] = []
  for (const model of Object.values(accuracy)) {
    for (const h of HORIZON_LABELS) {
      const m = model[h]
      if (!m) continue
      const total = Object.values(m.clarke).reduce((s, v) => s + v, 0)
      if (total === 0) continue
      // Approximate scatter: project zone counts as synthetic "center" points
      // Zone A center: (120, 120), B: (80, 100), C: (300, 240), D: (250, 100), E: (50, 250)
      const zoneCenters: Record<string, [number, number]> = {
        A: [120, 120], B: [80, 100], C: [300, 240], D: [250, 100], E: [50, 250],
      }
      for (const [zone, count] of Object.entries(m.clarke)) {
        if (count > 0 && zoneCenters[zone]) {
          points.push({ x: zoneCenters[zone][0], y: zoneCenters[zone][1] })
        }
      }
    }
  }
  return points
}

function SummaryBanner({
  base,
  finetuned,
}: {
  base: Record<string, ModelAccuracy>
  finetuned: Record<string, ModelAccuracy>
}) {
  const hasFinetuned = Object.keys(finetuned).length > 0

  if (!hasFinetuned) {
    return (
      <div className="rounded-lg bg-surface-card border border-surface-border px-4 py-3 text-xs text-gray-500">
        Fine-tuned model not yet deployed. Run the Colab notebook and set{' '}
        <code className="text-emerald-400">GLUFORMER_LOCAL_PATH</code> in{' '}
        <code className="text-emerald-400">.env</code> to see the before/after comparison.
      </div>
    )
  }

  const ensBase = base['ensemble']?.h30?.rmse
  const ensFt   = finetuned['ensemble']?.h30?.rmse

  if (ensBase !== undefined && ensFt !== undefined) {
    const diff = ((ensBase - ensFt) / ensBase) * 100
    const improved = ensFt < ensBase
    return (
      <div
        className={`rounded-lg px-4 py-3 text-xs font-semibold border ${
          improved
            ? 'bg-emerald-900/30 border-emerald-700 text-emerald-300'
            : 'bg-red-900/30 border-red-700 text-red-300'
        }`}
      >
        {improved
          ? `Ensemble RMSE improved ${diff.toFixed(1)}% at 30-min horizon after fine-tuning (${ensBase.toFixed(1)} -> ${ensFt.toFixed(1)} mg/dL)`
          : `Fine-tuned model shows higher error at 30-min horizon (${ensFt.toFixed(1)} vs ${ensBase.toFixed(1)} mg/dL) — consider reverting`
        }
      </div>
    )
  }

  return null
}

export default function AccuracyTab() {
  const [hours, setHours] = useState(168)
  const { data, isLoading, error } = useAccuracy(hours)

  if (isLoading) {
    return (
      <div className="p-4 space-y-3">
        <SkeletonCard className="h-10" />
        <SkeletonCard className="h-48" />
        <SkeletonCard className="h-32" />
      </div>
    )
  }

  if (error || !data) {
    return (
      <div className="p-4 text-xs text-gray-500 text-center py-12">
        Could not load accuracy data.
      </div>
    )
  }

  const base      = data.by_version?.['base']      ?? {}
  const finetuned = data.by_version?.['finetuned-v1'] ?? {}
  const rmseData  = buildRmseBarData(base, finetuned)

  return (
    <div className="p-4 space-y-5">
      {/* Hours selector */}
      <div className="flex gap-2">
        {HOURS_OPTIONS.map((opt) => (
          <button
            key={opt.value}
            type="button"
            onClick={() => setHours(opt.value)}
            className={`px-3 py-1 text-xs rounded-full font-semibold transition-colors ${
              hours === opt.value
                ? 'bg-emerald-600 text-white'
                : 'bg-surface-card text-gray-500 hover:text-gray-300'
            }`}
          >
            {opt.label}
          </button>
        ))}
      </div>

      {/* Summary banner */}
      <SummaryBanner base={base} finetuned={finetuned} />

      {/* RMSE grouped bar chart */}
      <div className="rounded-xl bg-surface-card border border-surface-border p-4">
        <h2 className="text-xs font-bold tracking-widest text-gray-500 uppercase mb-3">
          RMSE by Horizon (mg/dL) — Base vs Fine-tuned
        </h2>
        <ResponsiveContainer width="100%" height={220}>
          <BarChart data={rmseData} barCategoryGap="20%" barGap={2}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1F2937" />
            <XAxis dataKey="horizon" tick={{ fontSize: 11, fill: '#6B7280' }} />
            <YAxis tick={{ fontSize: 10, fill: '#6B7280' }} unit=" mg/dL" width={52} />
            <Tooltip
              contentStyle={{ background: '#111827', border: '1px solid #374151', fontSize: 12 }}
              formatter={(v: number) => [`${v.toFixed(1)} mg/dL`]}
            />
            <Legend wrapperStyle={{ fontSize: 10 }} />
            {Object.keys(MODEL_LABELS).map((model) => (
              [
                <Bar key={`${model}_base`}    dataKey={`${model}_base`}    name={`${MODEL_LABELS[model]} base`}       fill="#6B7280" radius={[3,3,0,0]} />,
                <Bar key={`${model}_ft`}      dataKey={`${model}_ft`}      name={`${MODEL_LABELS[model]} fine-tuned`} fill={model === 'ensemble' ? '#059669' : model === 'gluformer' ? '#3B82F6' : '#8B5CF6'} radius={[3,3,0,0]} />,
              ]
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* MARD gauges */}
      <div className="rounded-xl bg-surface-card border border-surface-border p-4">
        <h2 className="text-xs font-bold tracking-widest text-gray-500 uppercase mb-3">
          MARD at 30 min — target &lt;10%
        </h2>
        <div className="text-[9px] text-gray-600 mb-2">Green &lt;10% | Yellow 10-15% | Red &gt;15%</div>
        {Object.keys(MODEL_LABELS).map((model) => (
          <MardGauge
            key={model}
            label={model}
            base={base[model]?.h30?.mard}
            finetuned={finetuned[model]?.h30?.mard}
          />
        ))}
      </div>

      {/* Clarke Error Grid — zone distribution */}
      <div className="rounded-xl bg-surface-card border border-surface-border p-4">
        <h2 className="text-xs font-bold tracking-widest text-gray-500 uppercase mb-3">
          Clarke Error Grid — Zone Distribution (ensemble, 30 min)
        </h2>
        {(['base', 'finetuned-v1'] as const).map((version) => {
          const vData = data.by_version?.[version]
          const m = vData?.['ensemble']?.h30
          if (!m) return null
          const total = Object.values(m.clarke).reduce((s, v) => s + v, 0)
          if (total === 0) return null
          return (
            <div key={version} className="mb-3">
              <div className="text-[10px] font-semibold mb-1" style={{ color: version === 'base' ? '#9CA3AF' : '#3B82F6' }}>
                {version === 'base' ? 'Base model' : 'Fine-tuned v1'}
              </div>
              <div className="flex gap-1">
                {(['A', 'B', 'C', 'D', 'E'] as const).map((zone) => {
                  const pct = total > 0 ? (m.clarke[zone] / total) * 100 : 0
                  const zoneColor: Record<string, string> = {
                    A: '#059669', B: '#10B981', C: '#F59E0B', D: '#EF4444', E: '#7F1D1D',
                  }
                  return (
                    <div
                      key={zone}
                      className="flex flex-col items-center rounded"
                      style={{ width: `${Math.max(pct, 8)}%`, minWidth: 28 }}
                    >
                      <div
                        className="w-full rounded-sm text-[9px] text-center font-bold text-white py-0.5"
                        style={{ background: zoneColor[zone] }}
                      >
                        {zone}
                      </div>
                      <div className="text-[9px] text-gray-500 mt-0.5">{pct.toFixed(0)}%</div>
                    </div>
                  )
                })}
              </div>
            </div>
          )
        })}
        <div className="text-[9px] text-gray-600 mt-2">
          Zone A = clinically safe | B = benign | C-E = dangerous
        </div>
      </div>
    </div>
  )
}
