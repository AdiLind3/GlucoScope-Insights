import { useEffect } from 'react'

interface ToastProps {
  message: string
  type: 'success' | 'error'
  onClose: () => void
}

export default function Toast({ message, type, onClose }: ToastProps) {
  useEffect(() => {
    const t = setTimeout(onClose, 3000)
    return () => clearTimeout(t)
  }, [onClose])

  const colors = type === 'success'
    ? 'bg-brand-green border-green-700'
    : 'bg-red-900 border-red-700'

  return (
    <div className={`fixed bottom-24 left-1/2 -translate-x-1/2 z-50 px-4 py-2 rounded-xl border text-sm font-medium text-white shadow-lg ${colors}`}>
      {message}
    </div>
  )
}
