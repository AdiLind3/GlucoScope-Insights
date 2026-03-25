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
  mean_glucose: number
  min_glucose: number
  max_glucose: number
  reading_count: number
}

export interface BolusEvent {
  timestamp: string
  insulin_total: number | null
  insulin_food: number | null
  insulin_correction: number | null
  carbs_g: number | null
  bolus_type: string | null
  delivery_method: string | null
}

export interface BasalEvent {
  timestamp: string
  basal_rate: number
  duration_mins: number | null
  basal_type: string
}

export interface DayDetail {
  date: string
  cgm_readings: GlucoseReading[]
  bolus_events: BolusEvent[]
  basal_events: BasalEvent[]
}

export interface IOBPoint {
  timestamp: string
  iob_units: number
}
