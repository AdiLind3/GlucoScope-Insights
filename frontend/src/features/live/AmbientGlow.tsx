import { motion, AnimatePresence } from 'framer-motion'
import { useAppStore } from '@/store'
import type { GlowZone } from '@/types/live'

const zoneStyles: Record<GlowZone, { color: string; rgb: string; opacity: number; duration: number }> = {
  'in-range':  { color: '#059669', rgb: '5,150,105',   opacity: 0.18, duration: 4   },
  'high':      { color: '#F59E0B', rgb: '245,158,11',  opacity: 0.22, duration: 2.5 },
  'very-high': { color: '#EA580C', rgb: '234,88,12',   opacity: 0.24, duration: 2   },
  'low':       { color: '#DC2626', rgb: '220,38,38',   opacity: 0.24, duration: 1.4 },
  'very-low':  { color: '#991B1B', rgb: '153,27,27',   opacity: 0.32, duration: 0.9 },
}

export default function AmbientGlow() {
  const glowZone = useAppStore((s) => s.glowZone)
  const { rgb, opacity, duration } = zoneStyles[glowZone] ?? zoneStyles['in-range']

  return (
    <AnimatePresence mode="wait">
      <motion.div
        key={glowZone}
        className="fixed inset-0 pointer-events-none z-0"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        transition={{ duration: 0.6, ease: 'easeInOut' }}
      >
        {/* Wide wash from top */}
        <motion.div
          className="absolute inset-0"
          animate={{ opacity: [opacity * 0.6, opacity, opacity * 0.6] }}
          transition={{ duration, repeat: Infinity, ease: 'easeInOut' }}
          style={{
            background: `radial-gradient(ellipse 90% 55% at 50% 0%, rgb(${rgb}) 0%, transparent 70%)`,
          }}
        />
        {/* Tighter bloom centered on hero */}
        <motion.div
          className="absolute inset-0"
          animate={{ opacity: [opacity * 0.3, opacity * 0.55, opacity * 0.3] }}
          transition={{ duration: duration * 0.8, repeat: Infinity, ease: 'easeInOut', delay: duration * 0.2 }}
          style={{
            background: `radial-gradient(ellipse 50% 30% at 50% 22%, rgb(${rgb}) 0%, transparent 65%)`,
          }}
        />
      </motion.div>
    </AnimatePresence>
  )
}
