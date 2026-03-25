export interface MetricsSummary {
  tir_pct: number
  tbr_pct: number
  tar_pct: number
  very_low_pct: number
  low_pct: number
  high_pct: number
  very_high_pct: number
  mean_glucose: number
  cv_pct: number
  gmi_pct: number
  gri: number
  mage: number
  sensor_usage_pct: number
  period_days: number
  reading_count: number
  [key: string]: number
}

export interface AGPSlot {
  time_of_day_min: number
  p10: number
  p25: number
  median: number
  p75: number
  p90: number
  reading_count: number
}

export interface Pattern {
  pattern_type: string
  detected: boolean
  confidence: number
  severity: 'low' | 'medium' | 'high'
  evidence: Record<string, unknown>
}
