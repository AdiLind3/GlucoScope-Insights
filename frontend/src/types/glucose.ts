export interface GlucoseReading {
  timestamp: string
  glucose_mg_dl: number
}

export interface CurrentGlucose {
  glucose_mg_dl: number
  trend: string
  roc_mg_dl_per_min: number | null
  age_min: number
}

export interface DailyStats {
  date: string
  mean: number
  min: number
  max: number
  count: number
}
