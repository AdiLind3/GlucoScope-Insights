/**
 * Client-side IOB/COB reconstruction for the history scrubber.
 * Direct port of src/services/iob_cob.py — must stay in sync with the backend.
 *
 * IOB: OpenAPS oref0 exponential model (Walsh/Driscoll pharmacokinetics).
 * Source: oref0/lib/iob/calculate.js
 *
 * COB: Triangular absorption model (medium carb type default).
 */

import type { BolusEvent } from '@/types/glucose'

// Rapid insulin (NovoRapid, Humalog, Apidra) — matches IOB_RAPID_* in constants.py
const IOB_RAPID_PEAK_MIN = 75
const IOB_RAPID_DIA_MIN = 300

// Medium carb absorption (mixed meal, bread, fruit) — matches COB_MEDIUM_* in constants.py
const COB_MEDIUM_PEAK_MIN = 45
const COB_MEDIUM_TOTAL_MIN = 180

function oref0IobFraction(t: number, tp: number, td: number): number {
  if (t <= 0) return 1
  if (t >= td) return 0
  const tau = (tp * (1 - tp / td)) / (1 - 2 * tp / td)
  const a = (2 * tau) / td
  const S = 1 / (1 - a + (1 + a) * Math.exp(-td / tau))
  const iob =
    1 -
    S *
      (1 - a) *
      ((t ** 2 / (tau * td * (1 - a)) - t / tau - 1) * Math.exp(-t / tau) + 1)
  return Math.max(0, iob)
}

function cobFractionAbsorbed(t: number, peakMin: number, totalMin: number): number {
  if (t <= 0) return 0
  if (t >= totalMin) return 1
  if (t <= peakMin) return (t / peakMin) * 0.5
  return 0.5 + ((t - peakMin) / (totalMin - peakMin)) * 0.5
}

export function reconstructIOB(events: BolusEvent[], atTime: Date): number {
  return events.reduce((sum, b) => {
    const bolusTime = new Date(b.timestamp)
    if (isNaN(bolusTime.getTime())) return sum
    const mins = (atTime.getTime() - bolusTime.getTime()) / 60_000
    if (mins < 0 || mins >= IOB_RAPID_DIA_MIN) return sum
    return sum + (b.insulin_total ?? 0) * oref0IobFraction(mins, IOB_RAPID_PEAK_MIN, IOB_RAPID_DIA_MIN)
  }, 0)
}

export function reconstructCOB(events: BolusEvent[], atTime: Date): number {
  return events.reduce((sum, b) => {
    if (!b.carbs_g) return sum
    const bolusTime = new Date(b.timestamp)
    if (isNaN(bolusTime.getTime())) return sum
    const mins = (atTime.getTime() - bolusTime.getTime()) / 60_000
    const absorbed = cobFractionAbsorbed(mins, COB_MEDIUM_PEAK_MIN, COB_MEDIUM_TOTAL_MIN)
    return sum + b.carbs_g * (1 - absorbed)
  }, 0)
}
