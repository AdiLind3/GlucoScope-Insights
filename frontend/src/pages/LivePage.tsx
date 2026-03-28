import { useState } from 'react'
import { useGlucoseHistory } from '@/hooks/useGlucoseHistory'
import { useLiveStatus } from '@/hooks/useLiveStatus'
import { useIOBCurve } from '@/hooks/useIOBCurve'
import { useCurrentGlucose } from '@/hooks/useCurrentGlucose'
import { usePredictions } from '@/hooks/usePredictions'
import { usePastPredictions } from '@/hooks/usePastPredictions'
import { useSyncStatus } from '@/hooks/useSyncStatus'
import AmbientGlow from '@/features/live/AmbientGlow'
import GlucoseHero from '@/features/live/GlucoseHero'
import GlucoseTrace from '@/features/live/GlucoseTrace'
import IBCChart from '@/features/live/IBCChart'
import ModelToggle, { type ModelView } from '@/features/live/ModelToggle'
import SyncButton from '@/features/live/SyncButton'
import TracePicker from '@/features/live/TracePicker'
import SkeletonCard from '@/shared/SkeletonCard'

function stepsToReadings(
  predictedAt: string,
  steps: { minutes_ahead: number; mg_dl: number }[] | undefined,
) {
  if (!steps?.length) return []
  const anchorMs = new Date(predictedAt).getTime()
  return steps.map((step) => ({
    timestamp: new Date(anchorMs + step.minutes_ahead * 60_000).toISOString(),
    glucose_mg_dl: step.mg_dl,
  }))
}

export default function LivePage() {
  const [traceHours, setTraceHours] = useState<3 | 6 | 12 | 24>(3)
  const [modelView, setModelView] = useState<ModelView>('ensemble')
  const { data: live, isLoading: liveLoading, isError: liveError } = useLiveStatus()
  const { data: current, isError: currentError } = useCurrentGlucose()
  const { data: iobCurve = [] } = useIOBCurve()
  const { data: syncStatus } = useSyncStatus()
  const { data: history = [] } = useGlucoseHistory(traceHours, { staleTime: 5_000, refetchInterval: 30_000 })
  const { data: predictions } = usePredictions()
  const { data: pastPredictions = [] } = usePastPredictions(traceHours)

  const ensembleData = stepsToReadings(predictions?.predicted_at ?? '', predictions?.steps_5min)
  const ridgeRFData = stepsToReadings(predictions?.predicted_at ?? '', predictions?.ridge_rf_steps)
  const gluformerData = stepsToReadings(predictions?.predicted_at ?? '', predictions?.gluformer_steps)
  const hasGluformer = gluformerData.length > 0

  const predictionData   = modelView === 'ridge_rf'  ? [] : modelView === 'gluformer' ? [] : ensembleData
  const ridgeRFVisible   = modelView === 'ridge_rf'  || modelView === 'compare' ? ridgeRFData   : []
  const gluformerVisible = modelView === 'gluformer' || modelView === 'compare' ? gluformerData : []

  // Past accuracy lines respect the same model selection as future predictions.
  const filteredPast = pastPredictions.map((pt) => ({
    target_time: pt.target_time,
    ensemble:   modelView === 'ensemble' || modelView === 'compare' ? pt.ensemble   : undefined,
    ridge_rf:   modelView === 'ridge_rf' || modelView === 'compare' ? pt.ridge_rf   : undefined,
    gluformer:  modelView === 'gluformer'|| modelView === 'compare' ? pt.gluformer  : undefined,
  }))

  return (
    <div className="relative min-h-screen">
      <AmbientGlow />

      {/* Header */}
      <div className="relative z-10 flex items-center justify-between px-5 pt-4 pb-1">
        <div className="flex items-center gap-2">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-live-dot" />
          <h1 className="text-xs font-bold tracking-widest text-gray-500 uppercase">Live</h1>
        </div>
        <SyncButton lastSync={syncStatus?.nightscout?.last_sync ?? null} />
      </div>

      {/* Glucose hero */}
      <div className="relative z-10">
        {liveLoading ? (
          <SkeletonCard className="mx-4 mt-3" />
        ) : liveError || currentError ? (
          <div className="mx-4 mt-3 bg-red-950/40 border border-red-900/40 rounded-2xl px-4 py-4 text-sm text-red-300">
            Glucose data unavailable — check connection
          </div>
        ) : live ? (
          <GlucoseHero
            glucose={live.glucose_mg_dl}
            trend={live.trend}
            roc={live.roc_mg_dl_per_min}
            ageMin={current?.age_min ?? 0}
          />
        ) : null}
      </div>

      {/* Glucose trace */}
      <div className="relative z-10 mx-4 mb-4 bg-surface-card/70 backdrop-blur-sm rounded-2xl border border-surface-border py-3">
        <TracePicker value={traceHours} onChange={setTraceHours} />
        {predictions && (
          <ModelToggle value={modelView} onChange={setModelView} hasGluformer={hasGluformer} />
        )}
        <GlucoseTrace
          data={history}
          predictionData={predictionData}
          ridgeRFData={ridgeRFVisible}
          gluformerData={gluformerVisible}
          pastPredictions={filteredPast}
          iobCurve={iobCurve}
          cobGrams={live?.cob_grams ?? 0}
          height={160}
        />
      </div>

      {/* IOB/COB/Basal chart */}
      <div className="relative z-10 mx-4 mb-6">
        {live ? (
          <IBCChart
            iob={live.iob_units}
            cob={live.cob_grams}
            basalRate={live.basal_rate_u_hr}
            isTempBasal={live.is_temp_basal}
            iobCurve={iobCurve}
          />
        ) : (
          <SkeletonCard />
        )}
      </div>
    </div>
  )
}
