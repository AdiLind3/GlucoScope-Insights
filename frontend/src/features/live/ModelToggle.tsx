export type ModelView = 'ensemble' | 'ridge_rf' | 'gluformer' | 'compare'

const OPTIONS: { value: ModelView; label: string; color: string }[] = [
  { value: 'ensemble', label: 'Ensemble', color: '#8B5CF6' },
  { value: 'ridge_rf', label: 'Ridge+RF', color: '#3B82F6' },
  { value: 'gluformer', label: 'Gluformer', color: '#F59E0B' },
  { value: 'compare', label: 'Compare', color: '#10b981' },
]

interface Props {
  value: ModelView
  onChange: (v: ModelView) => void
  hasGluformer: boolean
}

export default function ModelToggle({ value, onChange, hasGluformer }: Props) {
  return (
    <div className="flex gap-1 px-3 pb-2" role="group" aria-label="Prediction model">
      {OPTIONS.map(({ value: v, label, color }) => {
        const disabled = v === 'gluformer' && !hasGluformer
        const active = v === value
        return (
          <button
            key={v}
            type="button"
            disabled={disabled}
            onClick={() => !disabled && onChange(v)}
            className={`flex-1 py-0.5 text-[10px] font-semibold rounded-lg transition-all duration-150 ${
              active
                ? 'bg-surface-hover border border-surface-border'
                : disabled
                  ? 'text-gray-700 cursor-not-allowed'
                  : 'text-gray-600 hover:text-gray-400'
            }`}
            style={active ? { color } : undefined}
          >
            {label}
          </button>
        )
      })}
    </div>
  )
}
