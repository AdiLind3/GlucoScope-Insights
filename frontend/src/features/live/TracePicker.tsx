const HOURS: Array<3 | 6 | 12 | 24> = [3, 6, 12, 24]

interface Props {
  value: 3 | 6 | 12 | 24
  onChange: (h: 3 | 6 | 12 | 24) => void
}

export default function TracePicker({ value, onChange }: Props) {
  return (
    <div className="flex gap-1 px-3 mb-2" role="group" aria-label="Trace time range">
      {HOURS.map((h) => (
        <button
          key={h}
          type="button"
          onClick={() => onChange(h)}
          className={`flex-1 py-1 text-[10px] font-semibold rounded-lg transition-all duration-150 ${
            value === h
              ? 'bg-emerald-700/70 text-emerald-200'
              : 'text-gray-600 hover:text-gray-400'
          }`}
        >
          {h}h
        </button>
      ))}
    </div>
  )
}
