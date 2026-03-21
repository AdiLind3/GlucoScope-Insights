interface Props { className?: string }
export default function SkeletonCard({ className = '' }: Props) {
  return <div className={`animate-pulse bg-surface-card rounded-2xl h-24 ${className}`} />
}
