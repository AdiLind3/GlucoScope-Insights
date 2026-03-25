import type { BolusEvent } from '@/types/glucose'

const DIA_MIN = 240
const COB_MIN = 180

function iobFraction(minutesSince: number): number {
  if (minutesSince < 0) return 0   // bolus is in the future
  if (minutesSince === 0) return 1
  if (minutesSince >= DIA_MIN) return 0
  const PEAK = 75
  if (minutesSince <= PEAK) {
    return 1 - (minutesSince ** 2) / (PEAK * DIA_MIN)
  }
  const tau = (PEAK * DIA_MIN) / (DIA_MIN - PEAK)
  return ((DIA_MIN - minutesSince) ** 2) / (tau * (DIA_MIN - PEAK))
}

function cobFraction(minutesSince: number): number {
  if (minutesSince < 0) return 0   // meal is in the future
  if (minutesSince === 0) return 1
  if (minutesSince >= COB_MIN) return 0
  return 1 - minutesSince / COB_MIN
}

export function reconstructIOB(events: BolusEvent[], atTime: Date): number {
  return events.reduce((sum, b) => {
    const mins = (atTime.getTime() - new Date(b.timestamp).getTime()) / 60_000
    return sum + (b.insulin_total ?? 0) * iobFraction(mins)
  }, 0)
}

export function reconstructCOB(events: BolusEvent[], atTime: Date): number {
  return events.reduce((sum, b) => {
    if (!b.carbs_g) return sum
    const mins = (atTime.getTime() - new Date(b.timestamp).getTime()) / 60_000
    return sum + b.carbs_g * cobFraction(mins)
  }, 0)
}
