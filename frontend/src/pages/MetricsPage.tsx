import { lazy, Suspense } from 'react'
import { useNavigate, useMatch } from 'react-router-dom'
import { motion } from 'framer-motion'
import TimeRangePicker from '@/shared/TimeRangePicker'
import SkeletonCard from '@/shared/SkeletonCard'

const SummaryTab = lazy(() => import('@/pages/metrics/SummaryTab'))
const AGPTab = lazy(() => import('@/pages/metrics/AGPTab'))
const TrendsTab = lazy(() => import('@/pages/metrics/TrendsTab'))
const VariabilityTab = lazy(() => import('@/pages/metrics/VariabilityTab'))
const RiskTab = lazy(() => import('@/pages/metrics/RiskTab'))
const AccuracyTab = lazy(() => import('@/pages/metrics/AccuracyTab'))

const TABS = [
  { id: 'summary',     label: 'Summary',     path: '/metrics/summary'     },
  { id: 'agp',         label: 'AGP',         path: '/metrics/agp'         },
  { id: 'trends',      label: 'Trends',      path: '/metrics/trends'      },
  { id: 'variability', label: 'Variability', path: '/metrics/variability' },
  { id: 'risk',        label: 'Risk',        path: '/metrics/risk'        },
  { id: 'accuracy',    label: 'Accuracy',    path: '/metrics/accuracy'    },
]

function PlaceholderTab({ label }: { label: string }) {
  return (
    <div className="flex flex-col items-center justify-center py-24 px-6 text-center">
      <div className="font-display text-4xl text-gray-700 mb-2 tracking-wider">
        {label.toUpperCase()}
      </div>
      <div className="text-xs text-gray-600">Coming in next build</div>
    </div>
  )
}

function TabContent({ id, label }: { id: string; label: string }) {
  if (id === 'summary') {
    return (
      <Suspense fallback={<div className="p-4"><SkeletonCard /><SkeletonCard className="mt-3" /></div>}>
        <SummaryTab />
      </Suspense>
    )
  }
  if (id === 'agp') {
    return (
      <Suspense fallback={<div className="p-4"><SkeletonCard className="h-72" /></div>}>
        <AGPTab />
      </Suspense>
    )
  }
  if (id === 'trends') {
    return (
      <Suspense fallback={<div className="p-4"><SkeletonCard className="h-72" /></div>}>
        <TrendsTab />
      </Suspense>
    )
  }
  if (id === 'variability') {
    return (
      <Suspense fallback={<div className="p-4 grid grid-cols-2 gap-3">
        {Array.from({ length: 4 }).map((_, i) => <SkeletonCard key={i} className="h-24" />)}
      </div>}>
        <VariabilityTab />
      </Suspense>
    )
  }
  if (id === 'risk') {
    return (
      <Suspense fallback={<div className="p-4"><SkeletonCard className="h-40" /></div>}>
        <RiskTab />
      </Suspense>
    )
  }
  if (id === 'accuracy') {
    return (
      <Suspense fallback={<div className="p-4 space-y-3"><SkeletonCard className="h-10" /><SkeletonCard className="h-48" /></div>}>
        <AccuracyTab />
      </Suspense>
    )
  }
  return <PlaceholderTab label={label} />
}

export default function MetricsPage() {
  const navigate = useNavigate()
  const matchAGP      = useMatch('/metrics/agp')
  const matchTrends   = useMatch('/metrics/trends')
  const matchVar      = useMatch('/metrics/variability')
  const matchRisk     = useMatch('/metrics/risk')
  const matchAccuracy = useMatch('/metrics/accuracy')

  const activeId =
    matchAGP      ? 'agp'         :
    matchTrends   ? 'trends'      :
    matchVar      ? 'variability' :
    matchRisk     ? 'risk'        :
    matchAccuracy ? 'accuracy'    :
    'summary'

  const activeTab = TABS.find((t) => t.id === activeId) ?? TABS[0]

  return (
    <div className="min-h-screen">
      {/* Header */}
      <div className="px-5 pt-4 pb-3">
        <h1 className="text-xs font-bold tracking-widest text-gray-500 uppercase mb-3">
          Metrics
        </h1>
        <TimeRangePicker />
      </div>

      {/* Sub-tab navigation */}
      <div className="relative border-b border-surface-border">
        <div className="flex overflow-x-auto scrollbar-hide px-2">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => navigate(tab.path)}
              className={`relative px-3 py-2.5 text-xs font-semibold whitespace-nowrap transition-colors flex-shrink-0 ${
                activeId === tab.id ? 'text-emerald-400' : 'text-gray-600 hover:text-gray-300'
              }`}
            >
              {tab.label}
              {activeId === tab.id && (
                <motion.div
                  layoutId="tab-underline"
                  className="absolute bottom-0 left-0 right-0 h-0.5 bg-emerald-500 rounded-full"
                  transition={{ type: 'spring', stiffness: 400, damping: 35 }}
                />
              )}
            </button>
          ))}
        </div>
      </div>

      {/* Tab content with slide transition */}
      <motion.div
        key={activeId}
        initial={{ opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2, ease: 'easeOut' }}
      >
        <TabContent id={activeTab.id} label={activeTab.label} />
      </motion.div>
    </div>
  )
}
