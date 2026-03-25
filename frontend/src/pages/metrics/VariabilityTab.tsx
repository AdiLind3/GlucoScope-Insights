import MetricCard from '@/features/metrics/MetricCard'
import SkeletonCard from '@/shared/SkeletonCard'
import { useMetricsSummary } from '@/hooks/useMetricsSummary'

export default function VariabilityTab() {
  const { data: s, isLoading, isError } = useMetricsSummary()

  if (isLoading) return (
    <div className="p-4 grid grid-cols-2 gap-3">
      {Array.from({ length: 4 }).map((_, i) => <SkeletonCard key={i} className="h-24" />)}
    </div>
  )
  if (isError) return (
    <div className="p-4 text-center text-sm text-red-400 py-16">Failed to load variability metrics.</div>
  )
  if (!s) return null

  return (
    <div className="p-4 space-y-4">
      <div className="text-[10px] font-bold tracking-widest text-gray-500 uppercase">
        Glycemic Variability
      </div>
      <div className="grid grid-cols-2 gap-3">
        <MetricCard
          label="MAGE"
          value={Math.round(s.mage)}
          unit="mg/dL"
          status={s.mage < 70 ? 'good' : s.mage < 100 ? 'borderline' : 'bad'}
          info={{
            description: 'Mean Amplitude of Glycemic Excursions — measures average peak-to-nadir glucose swing.',
            target: '< 70 mg/dL',
            citation: 'Service FJ, et al. Diabetes, 1970.',
          }}
        />
        <MetricCard
          label="CV"
          value={s.cv_pct.toFixed(0)}
          unit="%"
          status={s.cv_pct < 36 ? 'good' : s.cv_pct < 50 ? 'borderline' : 'bad'}
          info={{
            description: 'Coefficient of Variation — glycemic variability as a percentage of mean glucose.',
            formula: '(SD / mean) x 100',
            target: '< 36%',
            citation: 'Danne T, et al. Diabetes Care, 2017.',
          }}
        />
        <MetricCard
          label="Mean BG"
          value={Math.round(s.mean_glucose)}
          unit="mg/dL"
          status={s.mean_glucose >= 70 && s.mean_glucose <= 154 ? 'good' : s.mean_glucose <= 180 ? 'borderline' : 'bad'}
          info={{
            description: 'Average glucose over the selected period.',
            target: '70-154 mg/dL',
          }}
        />
        <MetricCard
          label="Sensor"
          value={s.sensor_usage_pct.toFixed(0)}
          unit="%"
          status={s.sensor_usage_pct >= 70 ? 'good' : s.sensor_usage_pct >= 50 ? 'borderline' : 'bad'}
          info={{
            description: 'Percentage of time the CGM sensor was actively recording.',
            target: '>= 70%',
            citation: 'Danne T, et al. Diabetes Care, 2017.',
          }}
        />
      </div>
    </div>
  )
}
