import { useState, useEffect } from 'react'
import CameraCapture from '@/features/meals/CameraCapture'
import CarbEditor from '@/features/meals/CarbEditor'
import { useMealEstimation } from '@/hooks/useMealEstimation'
import type { FoodItem, MealLogIn } from '@/types/meals'
import apiClient from '@/api/client'

const ANALYSIS_STEPS = [
  'Sending photo to AI...',
  'Identifying foods...',
  'Calculating carb estimates...',
]

function AnalysisSkeleton() {
  const [step, setStep] = useState(0)

  useEffect(() => {
    const id = setInterval(() => setStep((s) => Math.min(s + 1, ANALYSIS_STEPS.length - 1)), 4_000)
    return () => clearInterval(id)
  }, [])

  return (
    <div className="space-y-2 mt-2">
      <p className="text-[10px] text-gray-400 text-center mb-2">{ANALYSIS_STEPS[step]}</p>
      {[1, 2, 3].map((i) => (
        <div key={i} className="h-10 rounded-xl bg-surface-card border border-surface-border animate-pulse" />
      ))}
      <p className="text-[9px] text-gray-600 text-center">This may take up to 60 seconds</p>
    </div>
  )
}

export default function MealLoggerPage() {
  const [photo, setPhoto] = useState<string | null>(null)
  const [foods, setFoods] = useState<FoodItem[]>([])
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const { analyze, isAnalyzing, error: analysisError, tierUsed } = useMealEstimation()

  async function handleCapture(dataUrl: string) {
    setPhoto(dataUrl)
    setSaved(false)
    const detected = await analyze(dataUrl)
    setFoods(detected)
  }

  async function handleLogMeal() {
    if (foods.length === 0) return
    setSaving(true)
    try {
      const payload: MealLogIn = {
        total_carbs_g: Math.round(foods.reduce((s, f) => s + f.carbs, 0) * 10) / 10,
        foods,
        photo_data: photo ?? undefined,
        source: tierUsed ?? 'manual',
      }
      await apiClient.post('/meals/', payload)
      setSaved(true)
      setPhoto(null)
      setFoods([])
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="min-h-screen">
      <div className="px-5 pt-4 pb-3">
        <h1 className="text-xs font-bold tracking-widest text-gray-500 uppercase mb-3">
          Log Meal
        </h1>
      </div>

      <div className="px-4 space-y-4">
        {saved && (
          <div className="rounded-xl bg-emerald-950/30 border border-emerald-900/30 px-3 py-2 text-[10px] text-emerald-400">
            Meal logged.
          </div>
        )}

        {photo ? (
          <div className="relative max-w-sm mx-auto">
            <img src={photo} alt="Meal capture" className="w-full aspect-[4/3] object-cover rounded-2xl" />
            <button
              onClick={() => { setPhoto(null); setFoods([]) }}
              className="absolute top-2 right-2 bg-black/60 rounded-full px-2 py-1 text-[10px] text-white"
            >
              Retake
            </button>
            {tierUsed && !isAnalyzing && (
              <div className="mt-1 text-[9px] text-gray-600 text-right">
                via {tierUsed}
              </div>
            )}
          </div>
        ) : (
          <CameraCapture onCapture={handleCapture} />
        )}

        {isAnalyzing && <AnalysisSkeleton />}

        {analysisError && (
          <div className="rounded-xl bg-red-950/20 border border-red-900/40 px-3 py-2 text-[10px] text-red-400">
            Analysis failed: {analysisError}. Add items manually below.
          </div>
        )}

        {!isAnalyzing && (
          <div>
            <div className="text-[10px] font-bold tracking-widest text-gray-500 uppercase mb-3">
              Carbs
            </div>
            <CarbEditor items={foods} onChange={setFoods} />
          </div>
        )}

        {foods.length > 0 && !isAnalyzing && (
          <button
            onClick={handleLogMeal}
            disabled={saving}
            className="w-full py-3 rounded-2xl bg-emerald-600 text-white text-sm font-semibold disabled:opacity-50"
          >
            {saving ? 'Saving...' : 'Log Meal'}
          </button>
        )}
      </div>
    </div>
  )
}
