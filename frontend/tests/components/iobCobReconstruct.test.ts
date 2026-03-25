import { reconstructIOB, reconstructCOB } from '@/utils/iobCobReconstruct'
import type { BolusEvent } from '@/types/glucose'

const BASE = new Date('2026-03-01T08:00:00').getTime()

function makeBolusAt(offsetMs: number, insulin: number, carbs: number | null = null): BolusEvent {
  return {
    timestamp: new Date(BASE + offsetMs).toISOString(),
    insulin_total: insulin,
    insulin_food: null,
    insulin_correction: null,
    carbs_g: carbs,
    bolus_type: 'standard',
    delivery_method: null,
  }
}

const bolus = makeBolusAt(0, 4, 40)

// IOB — oref0 exponential model (DIA=300, peak=75)

it('IOB is full (4u) immediately at bolus time', () => {
  expect(reconstructIOB([bolus], new Date(BASE))).toBeCloseTo(4, 2)
})

it('IOB is zero at or after DIA (300 min)', () => {
  expect(reconstructIOB([bolus], new Date(BASE + 300 * 60_000))).toBe(0)
})

it('IOB is zero for a future bolus', () => {
  const future = makeBolusAt(60_000, 4)
  expect(reconstructIOB([future], new Date(BASE))).toBe(0)
})

it('IOB is non-zero at minute 299 (one minute before DIA)', () => {
  const result = reconstructIOB([bolus], new Date(BASE + 299 * 60_000))
  expect(result).toBeGreaterThan(0)
})

it('IOB stacks correctly for two simultaneous boluses', () => {
  const b2 = makeBolusAt(0, 2)
  expect(reconstructIOB([bolus, b2], new Date(BASE))).toBeCloseTo(6, 2)
})

it('IOB handles empty event array', () => {
  expect(reconstructIOB([], new Date(BASE))).toBe(0)
})

it('IOB skips events with malformed timestamps', () => {
  const bad: BolusEvent = { ...bolus, timestamp: 'not-a-date' }
  expect(reconstructIOB([bad], new Date(BASE))).toBe(0)
})

// COB — triangular model (medium: peak=45, total=180)

it('COB is full (40g) immediately after meal', () => {
  expect(reconstructCOB([bolus], new Date(BASE))).toBeCloseTo(40, 1)
})

it('COB is zero at or after absorption time (180 min)', () => {
  expect(reconstructCOB([bolus], new Date(BASE + 180 * 60_000))).toBeCloseTo(0, 1)
})

it('COB is 50% remaining at peak absorption time (45 min)', () => {
  // At peak, half the carbs have been absorbed
  const result = reconstructCOB([bolus], new Date(BASE + 45 * 60_000))
  expect(result).toBeCloseTo(20, 1)
})

it('COB is zero for a bolus with no carbs', () => {
  const noCarbBolus = makeBolusAt(0, 4, null)
  expect(reconstructCOB([noCarbBolus], new Date(BASE))).toBe(0)
})

it('COB handles empty event array', () => {
  expect(reconstructCOB([], new Date(BASE))).toBe(0)
})

it('COB skips events with malformed timestamps', () => {
  const bad: BolusEvent = { ...bolus, timestamp: 'not-a-date' }
  expect(reconstructCOB([bad], new Date(BASE))).toBe(0)
})
