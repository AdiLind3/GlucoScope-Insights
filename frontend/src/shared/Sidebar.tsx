import { NavLink } from 'react-router-dom'
import { Activity, BarChart2, Clock, Lightbulb, UtensilsCrossed, Settings } from 'lucide-react'

const links = [
  { to: '/',         label: 'Live',     Icon: Activity },
  { to: '/history',  label: 'History',  Icon: Clock },
  { to: '/metrics',  label: 'Metrics',  Icon: BarChart2 },
  { to: '/insights', label: 'Insights', Icon: Lightbulb },
  { to: '/meals',    label: 'Meals',    Icon: UtensilsCrossed },
  { to: '/settings', label: 'Settings', Icon: Settings },
]

export default function Sidebar() {
  return (
    <nav className="w-60 h-screen bg-surface-card border-r border-surface-border flex flex-col p-4 fixed left-0 top-0 z-30">
      <div className="text-lg font-bold tracking-tight mb-6 text-white">GlucoVision</div>
      <div className="flex flex-col gap-1">
        {links.map(({ to, label, Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-brand-green/20 text-brand-green'
                  : 'text-gray-500 hover:text-white hover:bg-surface-hover'
              }`
            }
          >
            <Icon size={18} />
            {label}
          </NavLink>
        ))}
      </div>
    </nav>
  )
}
