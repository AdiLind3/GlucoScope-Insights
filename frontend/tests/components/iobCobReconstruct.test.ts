import { reconstructIOB, reconstructCOB } from '@/utils/iobCobReconstruct'
import type { BolusEvent } from '@/types/glucose'

const BASE = new Date('2026-03-01T08:00:00').getTime()
const bolus: BolusEvent = {
  timestamp: new Date(BASE).toISOString(),
  insulin_total: 4,
  insulin_food: null,
  insulin_correction: null,
  carbs_g: 40,
  bolus_type: 'standard',
  delivery_method: null,
}

it('IOB is full immediately after bolus', () => {
  const result = reconstructIOB([bolus], new Date(BASE))
  expect(result).toBeCloseTo(4, 1)
})

it('IOB is zero after DIA (240 min)', () => {
  const atTime = new Date(BASE + 240 * 60 * 1000)
  expect(reconstructIOB([bolus], atTime)).toBeCloseTo(0, 1)
})

it('COB is full immediately after meal', () => {
  expect(reconstructCOB([bolus], new Date(BASE))).toBeCloseTo(40, 1)
})

it('COB is zero after absorption time (180 min)', () => {
  const atTime = new Date(BASE + 180 * 60 * 1000)
  expect(reconstructCOB([bolus], atTime)).toBeCloseTo(0, 1)
})

it('returns 0 IOB for bolus events in the future', () => {
  const future = new Date(BASE - 60 * 1000)  // atTime is 60s before bolus
  const futureBolusEvent: BolusEvent = {
    timestamp: new Date(BASE + 60 * 1000).toISOString(),  // bolus 1 min after atTime
    insulin_total: 4,
    insulin_food: null,
    insulin_correction: null,
    carbs_g: null,
    bolus_type: 'standard',
    delivery_method: null,
  }
  expect(reconstructIOB([futureBolusEvent], future)).toBe(0)
})
