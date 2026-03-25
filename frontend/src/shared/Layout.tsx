import { Outlet } from 'react-router-dom'
import { useLayout } from '@/hooks/useLayout'
import Sidebar from './Sidebar'
import BottomNav from './BottomNav'
import OfflineBanner from './OfflineBanner'

export default function Layout() {
  const { isMobile } = useLayout()
  return (
    <>
      <OfflineBanner />
      <div className="min-h-screen bg-surface-base">
        {!isMobile && <Sidebar />}
        <main className={`${!isMobile ? 'pl-60' : ''} pb-16`}>
          <Outlet />
        </main>
        {isMobile && <BottomNav />}
      </div>
    </>
  )
}
