import MetricCard from '@/features/metrics/MetricCard'
import RiskGauge from '@/features/metrics/RiskGauge'
import SkeletonCard from '@/shared/SkeletonCard'
import { useMetricsSummary } from '@/hooks/useMetricsSummary'

export default function RiskTab() {
  const { data: s, isLoading, isError } = useMetricsSummary()

  if (isLoading) return <div className="p-4"><SkeletonCard className="h-40" /></div>
  if (isError) return (
    <div className="p-4 text-center text-sm text-red-400 py-16">Failed to load risk metrics.</div>
  )
  if (!s) return null

  return (
    <div className="p-4 space-y-4">
      <div className="text-[10px] font-bold tracking-widest text-gray-500 uppercase">
        Hypoglycemia + Hyperglycemia Risk
      </div>
      <RiskGauge gri={s.gri} />
      <div className="grid grid-cols-2 gap-3">
        <MetricCard
          label="GRI"
          value={s.gri.toFixed(0)}
          status={s.gri < 20 ? 'good' : s.gri < 40 ? 'borderline' : 'bad'}
          info={{
            description: 'Glucose Risk Index — composite hypo and hyper burden.',
            formula: '3.0xVLow + 2.4xLow + 1.6xVHigh + 0.8xHigh',
            target: '< 20',
            citation: 'Klonoff DC, et al. Diabetes Care, 2023.',
          }}
        />
        <MetricCard
          label="TAR"
          value={s.tar_pct.toFixed(1)}
          unit="%"
          status={s.tar_pct < 25 ? 'good' : s.tar_pct < 36 ? 'borderline' : 'bad'}
          info={{
            description: 'Time Above Range — percentage of readings over 180 mg/dL.',
            target: '< 25%',
            citation: 'Battelino T, et al. Diabetes Care, 2019.',
          }}
        />
        <MetricCard
          label="Very Low"
          value={s.very_low_pct.toFixed(1)}
          unit="%"
          status={s.very_low_pct < 1 ? 'good' : s.very_low_pct < 2 ? 'borderline' : 'bad'}
          info={{
            description: 'Time Below 54 mg/dL — severe hypoglycemia zone.',
            target: '< 1%',
            citation: 'Battelino T, et al. Diabetes Care, 2019.',
          }}
        />
        <MetricCard
          label="Very High"
          value={s.very_high_pct.toFixed(1)}
          unit="%"
          status={s.very_high_pct < 5 ? 'good' : s.very_high_pct < 10 ? 'borderline' : 'bad'}
          info={{
            description: 'Time Above 250 mg/dL — severe hyperglycemia zone.',
            target: '< 5%',
            citation: 'Battelino T, et al. Diabetes Care, 2019.',
          }}
        />
      </div>
    </div>
  )
}
