import { useState } from 'react'
import CameraCapture from '@/features/meals/CameraCapture'
import CarbEditor, { type FoodItem } from '@/features/meals/CarbEditor'

export default function MealLoggerPage() {
  const [photo, setPhoto] = useState<string | null>(null)
  const [foods, setFoods] = useState<FoodItem[]>([])

  return (
    <div className="min-h-screen">
      <div className="px-5 pt-4 pb-3">
        <h1 className="text-xs font-bold tracking-widest text-gray-500 uppercase mb-3">
          Log Meal
        </h1>
      </div>

      <div className="px-4 space-y-4">
        {photo ? (
          <div className="relative">
            <img src={photo} alt="Meal capture" className="w-full rounded-2xl" />
            <button
              onClick={() => setPhoto(null)}
              className="absolute top-2 right-2 bg-black/60 rounded-full px-2 py-1 text-[10px] text-white"
            >
              Retake
            </button>
            <div className="mt-2 rounded-xl bg-amber-950/30 border border-amber-900/30 px-3 py-2 text-[10px] text-amber-400">
              AI carb estimation coming in Phase 4. Add items manually below.
            </div>
          </div>
        ) : (
          <CameraCapture onCapture={setPhoto} />
        )}

        <div>
          <div className="text-[10px] font-bold tracking-widest text-gray-500 uppercase mb-3">
            Carbs
          </div>
          <CarbEditor items={foods} onChange={setFoods} />
        </div>
      </div>
    </div>
  )
}
