import { useState } from 'react'
import apiClient from '@/api/client'
import type { CarbEstimateOut, FoodItem } from '@/types/meals'

interface UseMealEstimationReturn {
  analyze: (photoDataUrl: string) => Promise<FoodItem[]>
  isAnalyzing: boolean
  error: string | null
  tierUsed: string | null
}

export function useMealEstimation(): UseMealEstimationReturn {
  const [isAnalyzing, setIsAnalyzing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [tierUsed, setTierUsed] = useState<string | null>(null)

  async function analyze(photoDataUrl: string): Promise<FoodItem[]> {
    setIsAnalyzing(true)
    setError(null)
    try {
      const raw = photoDataUrl.split(',', 2)[1] ?? photoDataUrl
      const resp = await apiClient.post<CarbEstimateOut>('/meals/analyze', { photo_b64: raw }, { timeout: 90_000 })
      const data = resp.data
      setTierUsed(data.source)
      return data.items.map((item) => ({
        name: item.name,
        carbs: item.carbs_g,
        grams: item.grams,
        carbs_per_100g: item.carbs_per_100g,
        source: 'ai' as const,
      }))
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Analysis failed'
      setError(msg)
      return []
    } finally {
      setIsAnalyzing(false)
    }
  }

  return { analyze, isAnalyzing, error, tierUsed }
}
