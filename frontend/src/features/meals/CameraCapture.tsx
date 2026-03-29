import { useRef, useState, useCallback, useEffect } from 'react'
import { Camera } from 'lucide-react'

interface Props {
  onCapture: (dataUrl: string) => void
}

export default function CameraCapture({ onCapture }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const [streaming, setStreaming] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    return () => {
      streamRef.current?.getTracks().forEach((t) => t.stop())
    }
  }, [])

  // Video and canvas are always in the DOM so refs are available immediately.
  // Visibility is toggled via CSS rather than conditional rendering.

  const startCamera = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' } },
      })
      streamRef.current = stream
      const video = videoRef.current!
      video.srcObject = stream
      video.play().catch(() => {
        // browser autoplay policy may block play(); stream is still active
      })
      setStreaming(true)
    } catch (err) {
      if (err instanceof DOMException && err.name === 'NotAllowedError') {
        setError('Camera access denied. Please allow camera permission and try again.')
      } else {
        setError('Camera unavailable on this device.')
      }
    }
  }, [])

  function capture() {
    const video = videoRef.current
    const canvas = canvasRef.current
    if (!video || !canvas) return
    canvas.width = video.videoWidth || 640
    canvas.height = video.videoHeight || 480
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    ctx.drawImage(video, 0, 0)
    onCapture(canvas.toDataURL('image/jpeg', 0.85))
    streamRef.current?.getTracks().forEach((t) => t.stop())
    streamRef.current = null
    setStreaming(false)
  }

  if (error) return (
    <div className="rounded-2xl border border-red-900/40 bg-red-950/20 p-4 text-xs text-red-400">{error}</div>
  )

  return (
    <div className="space-y-3">
      {/* Always rendered so videoRef is available before streaming starts */}
      <video
        ref={videoRef}
        className={streaming ? 'w-full rounded-2xl' : 'hidden'}
        playsInline
        muted
        autoPlay
      />
      <canvas ref={canvasRef} className="hidden" />

      {streaming ? (
        <button
          onClick={capture}
          className="w-full py-3 rounded-2xl bg-emerald-600 text-white text-sm font-semibold"
        >
          Capture
        </button>
      ) : (
        <button
          onClick={startCamera}
          className="w-full flex items-center justify-center gap-2 py-10 rounded-2xl border border-dashed border-surface-border text-gray-500 hover:text-gray-300 transition-colors"
        >
          <Camera size={24} strokeWidth={1.5} />
          <span className="text-sm">Take a photo of your meal</span>
        </button>
      )}
    </div>
  )
}
