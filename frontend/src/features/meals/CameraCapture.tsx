import { useRef, useState, useCallback } from 'react'
import { Camera } from 'lucide-react'

interface Props {
  onCapture: (dataUrl: string) => void
}

export default function CameraCapture({ onCapture }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const [streaming, setStreaming] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const startCamera = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment' },
      })
      if (videoRef.current) {
        videoRef.current.srcObject = stream
        await videoRef.current.play()
        setStreaming(true)
      }
    } catch {
      setError('Camera access denied or unavailable.')
    }
  }, [])

  function capture() {
    const video = videoRef.current
    const canvas = canvasRef.current
    if (!video || !canvas) return
    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
    canvas.getContext('2d')?.drawImage(video, 0, 0)
    onCapture(canvas.toDataURL('image/jpeg', 0.85))
    ;(video.srcObject as MediaStream)?.getTracks().forEach((t) => t.stop())
    setStreaming(false)
  }

  if (error) return (
    <div className="rounded-2xl border border-red-900/40 bg-red-950/20 p-4 text-xs text-red-400">{error}</div>
  )

  return (
    <div className="space-y-3">
      {streaming ? (
        <>
          <video ref={videoRef} className="w-full rounded-2xl" playsInline muted />
          <canvas ref={canvasRef} className="hidden" />
          <button onClick={capture}
            className="w-full py-3 rounded-2xl bg-emerald-600 text-white text-sm font-semibold">
            Capture
          </button>
        </>
      ) : (
        <button onClick={startCamera}
          className="w-full flex items-center justify-center gap-2 py-10 rounded-2xl border border-dashed border-surface-border text-gray-500 hover:text-gray-300 transition-colors">
          <Camera size={24} strokeWidth={1.5} />
          <span className="text-sm">Take a photo of your meal</span>
        </button>
      )}
    </div>
  )
}
