export default function SkeletonCard({ className = '' }: { className?: string }) {
  return (
    <div className={`bg-surface-card rounded-2xl p-5 border border-surface-border animate-pulse ${className}`}>
      <div className="h-4 bg-surface-hover rounded w-1/3 mb-3" />
      <div className="h-10 bg-surface-hover rounded w-1/2 mb-2" />
      <div className="h-3 bg-surface-hover rounded w-2/3" />
    </div>
  )
}
