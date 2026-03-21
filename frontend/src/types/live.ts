export type GlowZone = 'in-range' | 'high' | 'very-high' | 'low' | 'very-low'

export type TrendDirection = 'stable' | 'rising' | 'falling'

export interface LiveStatus {
  glucose_mg_dl: number
  trend: TrendDirection
  roc_mg_dl_per_min: number
  iob_units: number
  cob_grams: number
  basal_rate_u_hr: number
  is_temp_basal: boolean
}

export interface IOBPoint {
  timestamp: string
  iob_units: number
}

export function glucoseToGlowZone(mg: number): GlowZone {
  if (mg < 54) return 'very-low'
  if (mg < 70) return 'low'
  if (mg <= 180) return 'in-range'
  if (mg <= 250) return 'high'
  return 'very-high'
}
