import { RadialBarChart, RadialBar, PolarAngleAxis, ResponsiveContainer } from 'recharts'

interface Props { gri: number }

export default function RiskGauge({ gri }: Props) {
  const clamped = Math.max(0, Math.min(100, gri))
  const color = gri < 20 ? '#059669' : gri < 40 ? '#F59E0B' : '#EF4444'

  return (
    <div style={{ height: 160 }} className="flex flex-col items-center">
      <ResponsiveContainer width="100%" height="100%">
        <RadialBarChart
          cx="50%" cy="80%"
          innerRadius="60%" outerRadius="90%"
          startAngle={180} endAngle={0}
          data={[{ value: clamped, fill: color }]}
        >
          <PolarAngleAxis type="number" domain={[0, 100]} tick={false} />
          <RadialBar dataKey="value" cornerRadius={6} background={{ fill: '#1F2937' }} />
        </RadialBarChart>
      </ResponsiveContainer>
      <div className="text-center -mt-8">
        <span className="font-display text-2xl tracking-wider" style={{ color }}>{Math.round(clamped)}</span>
        <div className="text-[9px] text-gray-600 uppercase tracking-widest mt-0.5">GRI Score</div>
      </div>
    </div>
  )
}
