import Icon from './Icons.jsx'

export function Loading({ label = '載入中…', inline = false }) {
  if (inline) {
    return (
      <span className="inline-flex-center" style={{ color: 'var(--text-muted)', fontSize: '0.75rem' }}>
        <span className="spinner" style={{ width: 14, height: 14, borderWidth: 2 }} />
        {label}
      </span>
    )
  }
  return (
    <div className="loading-state" role="status" aria-live="polite">
      <span className="spinner" />
      <span>{label}</span>
    </div>
  )
}

export function Skeleton({ height = 16, width = '100%', style = {} }) {
  return <div className="skeleton" style={{ height, width, ...style }} />
}

export function SkeletonRows({ rows = 4, height = 40 }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} height={height} />
      ))}
    </div>
  )
}

export function SkeletonCards({ count = 4, height = 120 }) {
  return (
    <div className="grid grid-4">
      {Array.from({ length: count }).map((_, i) => (
        <Skeleton key={i} height={height} />
      ))}
    </div>
  )
}

export default Loading
