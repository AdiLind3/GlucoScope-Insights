export interface FoodItem {
  name: string
  carbs: number
  grams?: number
  carbs_per_100g?: number
  source?: 'ai' | 'manual'
}

export interface CarbEstimateOut {
  items: Array<{
    name: string
    grams: number
    carbs_per_100g: number
    carbs_g: number
  }>
  total_carbs_g: number
  confidence: string
  source: string
}

export interface MealLogIn {
  total_carbs_g: number
  foods: FoodItem[]
  notes?: string
  photo_data?: string
  source?: string
  confidence?: string
}
