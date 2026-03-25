import { NavLink, useNavigate } from 'react-router-dom'
import { Activity, Clock, BarChart2, Lightbulb, Camera } from 'lucide-react'

const tabs = [
  { to: '/',         label: 'Live',     Icon: Activity },
  { to: '/history',  label: 'History',  Icon: Clock },
  null, // camera FAB slot
  { to: '/metrics',  label: 'Metrics',  Icon: BarChart2 },
  { to: '/insights', label: 'Insights', Icon: Lightbulb },
]

export default function BottomNav() {
  const navigate = useNavigate()
  return (
    <nav className="fixed bottom-0 left-0 right-0 z-30 bg-surface-card border-t border-surface-border">
      <div className="flex items-end h-16 px-2">
        {tabs.map((tab, i) => {
          if (!tab) {
            return (
              <button
                key="camera"
                onClick={() => navigate('/meals')}
                className="flex-1 flex flex-col items-center justify-center pb-1"
              >
                <div className="w-12 h-12 rounded-full bg-brand-green flex items-center justify-center shadow-lg shadow-brand-green/40 -translate-y-3">
                  <Camera size={22} className="text-white" />
                </div>
                <span className="text-[10px] text-brand-green font-medium -mt-1">Meal</span>
              </button>
            )
          }
          return (
            <NavLink
              key={tab.to}
              to={tab.to}
              end={tab.to === '/'}
              className={({ isActive }) =>
                `flex-1 flex flex-col items-center justify-center gap-1 pb-2 pt-1 text-[10px] font-medium transition-colors ${
                  isActive ? 'text-brand-green' : 'text-gray-600'
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <tab.Icon size={20} className={isActive ? 'text-brand-green' : 'text-gray-600'} />
                  {tab.label}
                </>
              )}
            </NavLink>
          )
        })}
      </div>
    </nav>
  )
}
