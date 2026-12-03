import Icon from './Icons.jsx'

/**
 * Metric card with gradient top-border reveal on hover.
 */
export default function StatCard({
  label,
  value,
  meta,
  icon = 'activity',
  tone = 'primary',
  onClick,
}) {
  const Tag = onClick ? 'button' : 'div'
  return (
    <Tag
      type={onClick ? 'button' : undefined}
      className="stat-card"
      onClick={onClick}
      style={onClick ? { textAlign: 'left', width: '100%' } : undefined}
    >
      <div className="stat-top">
        <div className="stat-label">{label}</div>
        <div className="stat-icon">
          <Icon name={icon} size={16} />
        </div>
      </div>
      <div className={`stat-value${tone === 'gold' ? ' gold' : ''}`}>{value}</div>
      {meta ? <div className="stat-meta">{meta}</div> : null}
    </Tag>
  )
}
