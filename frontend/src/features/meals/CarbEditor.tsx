import { useState } from 'react'
import { Plus, Minus } from 'lucide-react'

export interface FoodItem {
  name: string
  carbs: number
}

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
    onChange([...items, { name: newName.trim(), carbs }])
    setNewName('')
    setNewCarbs('')
  }

  function removeItem(index: number) {
    onChange(items.filter((_, i) => i !== index))
  }

  const total = items.reduce((s, f) => s + f.carbs, 0)

  return (
    <div className="space-y-3">
      {items.map((item, i) => (
        <div key={i} className="flex items-center justify-between bg-surface-card rounded-xl border border-surface-border px-3 py-2">
          <span className="text-sm text-white">{item.name}</span>
          <div className="flex items-center gap-2">
            <span className="text-xs text-amber-300 tabular-nums">{item.carbs}g</span>
            <button onClick={() => removeItem(i)} className="text-gray-600 hover:text-red-400">
              <Minus size={14} />
            </button>
          </div>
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
          <span className="font-semibold text-amber-300 tabular-nums">{total}g</span>
        </div>
      )}
    </div>
  )
}
