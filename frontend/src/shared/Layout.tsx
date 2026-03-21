import { Outlet } from 'react-router-dom'

export default function Layout() {
  return (
    <div className="min-h-screen bg-surface-base text-white">
      <Outlet />
    </div>
  )
}
