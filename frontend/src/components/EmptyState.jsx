import Icon from './Icons.jsx'

/**
 * Empty state — always explains what is missing and, where it makes sense,
 * offers the one action that would populate the view.
 */
export default function EmptyState({
  icon = 'info',
  title = '暫無資料',
  description = '',
  actionLabel = '',
  onAction = null,
  secondaryLabel = '',
  onSecondary = null,
}) {
  return (
    <div className="empty-state">
      <div className="empty-icon">
        <Icon name={icon} size={24} />
      </div>
      <div className="empty-title">{title}</div>
      {description ? <p className="empty-desc">{description}</p> : null}
      {(actionLabel && onAction) || (secondaryLabel && onSecondary) ? (
        <div className="flex gap-2 mt-3">
          {actionLabel && onAction ? (
            <button type="button" className="btn btn-primary btn-sm" onClick={onAction}>
              <Icon name="zap" size={15} />
              {actionLabel}
            </button>
          ) : null}
          {secondaryLabel && onSecondary ? (
            <button type="button" className="btn btn-outline btn-sm" onClick={onSecondary}>
              {secondaryLabel}
            </button>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}
