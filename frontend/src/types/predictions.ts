export interface PredictionStep {
  minutes_ahead: number
  mg_dl: number
}

// One accuracy data point: what each model predicted for a given past time slot.
// Compare against the actual CGM reading at target_time to measure accuracy.
export interface PastPredictionPoint {
  target_time: string
  ensemble?: number
  ridge_rf?: number
  gluformer?: number
}

export interface NextHourPrediction {
  predicted_at: string
  p15_mg_dl: number
  p30_mg_dl: number
  p60_mg_dl: number
  p180_mg_dl: number
  lower_band_mg_dl: number
  upper_band_mg_dl: number
  steps_5min: PredictionStep[]
  ridge_rf_steps: PredictionStep[]
  gluformer_steps: PredictionStep[]
}
