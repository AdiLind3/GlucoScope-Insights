import MetricCard from '@/features/metrics/MetricCard'
import TIRDonut from '@/features/metrics/TIRDonut'
import SkeletonCard from '@/shared/SkeletonCard'
import { useMetricsSummary } from '@/hooks/useMetricsSummary'
import type { MetricStatus } from '@/features/metrics/MetricCard'

function tirStatus(pct: number): MetricStatus {
  if (pct >= 70) return 'good'
  if (pct >= 50) return 'borderline'
  return 'bad'
}

function tbrStatus(pct: number): MetricStatus {
  if (pct < 4) return 'good'
  if (pct < 8) return 'borderline'
  return 'bad'
}

function cvStatus(pct: number): MetricStatus {
  if (pct < 36) return 'good'
  if (pct < 50) return 'borderline'
  return 'bad'
}

function gmiStatus(pct: number): MetricStatus {
  if (pct < 7) return 'good'
  if (pct < 8) return 'borderline'
  return 'bad'
}

function griStatus(gri: number): MetricStatus {
  if (gri < 20) return 'good'
  if (gri < 40) return 'borderline'
  return 'bad'
}

function meanStatus(mean: number): MetricStatus {
  if (mean >= 70 && mean <= 154) return 'good'
  if (mean <= 180) return 'borderline'
  return 'bad'
}

export default function SummaryTab() {
  const { data: summary, isLoading, isError } = useMetricsSummary()

  if (isLoading) {
    return (
      <div className="p-4 space-y-3">
        <SkeletonCard className="h-24" />
        <div className="grid grid-cols-2 gap-3">
          {Array.from({ length: 8 }).map((_, i) => (
            <SkeletonCard key={i} className="h-24" />
          ))}
        </div>
      </div>
    )
  }

  if (isError) return (
    <div className="p-4 text-sm text-red-400 text-center">Could not load metrics — check connection</div>
  )

  if (!summary) return null

  return (
    <div className="p-4 space-y-4">
      <TIRDonut summary={summary} />

      <div className="grid grid-cols-2 gap-3">
        <MetricCard
          label="TIR"
          value={summary.tir_pct.toFixed(1)}
          unit="%"
          status={tirStatus(summary.tir_pct)}
          info={{
            description:
              'Percentage of readings within the target range of 70–180 mg/dL. ' +
              'The primary endpoint for CGM-based glucose management.',
            target: '\u2265 70%',
            citation: 'Battelino T, et al. Diabetes Care, 2019.',
          }}
        />
        <MetricCard
          label="GMI"
          value={summary.gmi_pct.toFixed(1)}
          unit="%"
          status={gmiStatus(summary.gmi_pct)}
          info={{
            description:
              'Glucose Management Indicator — estimates HbA1c from 14+ days of CGM data.',
            formula: '3.31 + 0.02392 \u00d7 mean_glucose',
            target: '< 7.0%',
            citation: 'Bergenstal RM, et al. Diabetes Care, 2018.',
          }}
        />
        <MetricCard
          label="CV"
          value={summary.cv_pct.toFixed(0)}
          unit="%"
          status={cvStatus(summary.cv_pct)}
          info={{
            description:
              'Coefficient of Variation — glycemic variability as a percentage of mean glucose. ' +
              'High CV indicates unstable patterns regardless of average level.',
            formula: '(SD \u00f7 mean) \u00d7 100',
            target: '< 36%',
            citation: 'Danne T, et al. Diabetes Care, 2017.',
          }}
        />
        <MetricCard
          label="GRI"
          value={summary.gri.toFixed(0)}
          status={griStatus(summary.gri)}
          info={{
            description:
              'Glucose Risk Index — composite hypoglycemia and hyperglycemia burden score.',
            formula: '3.0\u00d7VLow + 2.4\u00d7Low + 1.6\u00d7VHigh + 0.8\u00d7High',
            target: '< 20',
            citation: 'Klonoff DC, et al. Diabetes Care, 2023.',
          }}
        />
        <MetricCard
          label="TBR"
          value={summary.tbr_pct.toFixed(1)}
          unit="%"
          status={tbrStatus(summary.tbr_pct)}
          info={{
            description: 'Time Below Range — percentage of readings under 70 mg/dL.',
            target: '< 4%',
            citation: 'Battelino T, et al. Diabetes Care, 2019.',
          }}
        />
        <MetricCard
          label="Mean BG"
          value={Math.round(summary.mean_glucose)}
          unit="mg/dL"
          status={meanStatus(summary.mean_glucose)}
          info={{
            description: 'Average glucose across all CGM readings in the selected period.',
            target: '70–154 mg/dL',
          }}
        />
        <MetricCard
          label="MAGE"
          value={Math.round(summary.mage)}
          unit="mg/dL"
          status={summary.mage < 70 ? 'good' : summary.mage < 100 ? 'borderline' : 'bad'}
          info={{
            description:
              'Mean Amplitude of Glycemic Excursions — measures the average peak-to-nadir glucose swing.',
            target: '< 70 mg/dL',
            citation: 'Service FJ, et al. Diabetes, 1970.',
          }}
        />
        <MetricCard
          label="Sensor"
          value={summary.sensor_usage_pct.toFixed(0)}
          unit="%"
          status={summary.sensor_usage_pct >= 70 ? 'good' : summary.sensor_usage_pct >= 50 ? 'borderline' : 'bad'}
          info={{
            description:
              'Percentage of time the CGM sensor was actively recording. ' +
              'Lower coverage reduces reliability of all other metrics.',
            target: '\u2265 70%',
            citation: 'Danne T, et al. Diabetes Care, 2017.',
          }}
        />
      </div>

      <div className="text-center text-xs text-gray-700 pb-2">
        {summary.reading_count.toLocaleString()} readings over {summary.period_days} days
      </div>
    </div>
  )
}
