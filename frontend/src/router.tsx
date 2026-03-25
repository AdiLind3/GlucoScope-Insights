import { lazy, Suspense } from 'react'
import { createBrowserRouter, RouterProvider } from 'react-router-dom'
import Layout from '@/shared/Layout'
import SkeletonCard from '@/shared/SkeletonCard'

const LivePage       = lazy(() => import('@/pages/LivePage'))
const HistoryPage    = lazy(() => import('@/pages/HistoryPage'))
const MetricsPage    = lazy(() => import('@/pages/MetricsPage'))
const InsightsPage   = lazy(() => import('@/pages/InsightsPage'))
const MealLoggerPage = lazy(() => import('@/pages/MealLoggerPage'))
const SettingsPage   = lazy(() => import('@/pages/SettingsPage'))

const router = createBrowserRouter([
  {
    path: '/',
    element: <Layout />,
    children: [
      { index: true,       element: <Suspense fallback={<SkeletonCard />}><LivePage /></Suspense> },
      { path: 'history',   element: <Suspense fallback={<SkeletonCard />}><HistoryPage /></Suspense> },
      { path: 'metrics/*', element: <Suspense fallback={<SkeletonCard />}><MetricsPage /></Suspense> },
      { path: 'insights',  element: <Suspense fallback={<SkeletonCard />}><InsightsPage /></Suspense> },
      { path: 'meals',     element: <Suspense fallback={<SkeletonCard />}><MealLoggerPage /></Suspense> },
      { path: 'settings',  element: <Suspense fallback={<SkeletonCard />}><SettingsPage /></Suspense> },
    ],
  },
])

export default function App() {
  return <RouterProvider router={router} />
}
