export interface PredictionStep {
  minutes_ahead: number
  mg_dl: number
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
}
