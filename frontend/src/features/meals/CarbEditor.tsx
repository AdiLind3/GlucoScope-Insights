import { useState } from 'react'
import { Plus, Minus } from 'lucide-react'
import type { FoodItem } from '@/types/meals'

interface Props {
  items: FoodItem[]
  onChange: (items: FoodItem[]) => void
}

export default function CarbEditor({ items, onChange }: Props) {
  const [newName, setNewName] = useState('')
  const [newCarbs, setNewCarbs] = useState('')

  function addItem() {
    const carbs = Number(newCarbs)
    if (!newName.trim() || Number.isNaN(carbs) || carbs <= 0) return
    onChange([...items, { name: newName.trim(), carbs, source: 'manual' }])
    setNewName('')
    setNewCarbs('')
  }

  function removeItem(index: number) {
    onChange(items.filter((_, i) => i !== index))
  }

  function updateGrams(index: number, grams: number) {
    const item = items[index]
    const carbs = item.carbs_per_100g != null
      ? Math.round((grams * item.carbs_per_100g) / 100 * 10) / 10
      : item.carbs
    onChange(items.map((f, i) => i === index ? { ...f, grams, carbs } : f))
  }

  const total = items.reduce((s, f) => s + f.carbs, 0)

  return (
    <div className="space-y-3">
      {items.map((item, i) => (
        <div key={i} className="bg-surface-card rounded-xl border border-surface-border px-3 py-2 space-y-1">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="text-sm text-white">{item.name}</span>
              {item.source === 'ai' && (
                <span className="text-[9px] font-bold tracking-wider text-amber-400 bg-amber-950/40 border border-amber-900/30 rounded px-1">AI</span>
              )}
            </div>
            <div className="flex items-center gap-2">
              <span className="text-xs text-amber-300 tabular-nums">{item.carbs}g carbs</span>
              <button onClick={() => removeItem(i)} className="text-gray-600 hover:text-red-400">
                <Minus size={14} />
              </button>
            </div>
          </div>
          {item.source === 'ai' && item.grams != null && (
            <div className="flex items-center gap-2">
              <span className="text-[10px] text-gray-500">Portion:</span>
              <input
                type="number"
                min={0}
                value={item.grams}
                onChange={(e) => updateGrams(i, Number(e.target.value))}
                className="w-16 bg-surface-card border border-surface-border rounded-lg px-2 py-0.5 text-xs text-white tabular-nums outline-none focus:border-emerald-700"
              />
              <span className="text-[10px] text-gray-500">g</span>
              {item.carbs_per_100g != null && (
                <span className="text-[9px] text-gray-600">{item.carbs_per_100g}g/100g</span>
              )}
            </div>
          )}
        </div>
      ))}

      <div className="flex gap-2">
        <input
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          placeholder="Food name"
          className="flex-1 bg-surface-card border border-surface-border rounded-xl px-3 py-2 text-sm text-white placeholder-gray-600 outline-none focus:border-emerald-700"
        />
        <input
          value={newCarbs}
          onChange={(e) => setNewCarbs(e.target.value)}
          placeholder="g"
          type="number"
          min={0}
          className="w-16 bg-surface-card border border-surface-border rounded-xl px-3 py-2 text-sm text-white placeholder-gray-600 outline-none focus:border-emerald-700 tabular-nums"
        />
        <button
          onClick={addItem}
          className="w-9 h-9 rounded-xl bg-emerald-700 flex items-center justify-center flex-shrink-0"
        >
          <Plus size={16} className="text-white" />
        </button>
      </div>

      {items.length > 0 && (
        <div className="flex justify-between text-xs pt-1 border-t border-surface-border">
          <span className="text-gray-600">Total carbs</span>
          <span className="font-semibold text-amber-300 tabular-nums">{Math.round(total * 10) / 10}g</span>
        </div>
      )}
    </div>
  )
}
