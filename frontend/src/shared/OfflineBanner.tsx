import { useEffect } from 'react'
import { WifiOff } from 'lucide-react'
import { useAppStore } from '@/store'

export default function OfflineBanner() {
  const { isOffline, setIsOffline } = useAppStore()

  useEffect(() => {
    setIsOffline(!navigator.onLine)
    const handleOnline = () => setIsOffline(false)
    const handleOffline = () => setIsOffline(true)
    window.addEventListener('online', handleOnline)
    window.addEventListener('offline', handleOffline)
    return () => {
      window.removeEventListener('online', handleOnline)
      window.removeEventListener('offline', handleOffline)
    }
  }, [setIsOffline])

  if (!isOffline) return null

  return (
    <div className="fixed top-0 inset-x-0 z-50 flex items-center justify-center gap-2 bg-amber-950/90 border-b border-amber-900/50 px-4 py-2">
      <WifiOff size={12} className="text-amber-400 flex-shrink-0" strokeWidth={1.5} />
      <span className="text-[11px] text-amber-300">Offline — showing last synced data</span>
    </div>
  )
}
