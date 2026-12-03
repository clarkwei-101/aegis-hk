import Icon from './Icons.jsx'
import { relativeTime } from '../lib/format.js'

/**
 * Map the backend alert `kind` onto a display severity band.
 *
 * The backend publishes `level` as the alert TIER ("L1"), not a risk
 * severity, and carries the actual meaning in `kind`:
 *   high_value_ioc → 高危（重要指標被截獲）
 *   risk_escalation → 高危（風險升級）
 *   ioc_verified    → 資訊（核實完成）
 */
const KIND_SEVERITY = {
  high_value_ioc: 'high',
  risk_escalation: 'high',
  ioc_verified: 'low',
  generic: 'medium',
}

const KIND_LABEL = {
  high_value_ioc: '重要 IOC',
  risk_escalation: '風險升級',
  ioc_verified: 'IOC 核實',
  generic: '情報',
}

/**
 * Normalise an L1 alert into the fields the feed renders.
 */
export function normalizeAlert(alert) {
  if (!alert || typeof alert !== 'object') return null
  const kind = alert.kind || 'generic'
  // `severity` wins if the backend ever adds one; otherwise derive from kind.
  const severity = alert.severity
    ? String(alert.severity).toLowerCase()
    : KIND_SEVERITY[kind] || 'medium'
  const level = ['low', 'medium', 'high'].includes(severity) ? severity : 'medium'
  return {
    id: alert.id || `al_${Math.random().toString(36).slice(2, 9)}`,
    kind,
    tier: alert.level || 'L1',
    level,
    title: alert.title || KIND_LABEL[kind] || '情報警報',
    description: alert.body || alert.message || alert.description || '',
    createdAt: alert.created_at || alert.timestamp || alert.time || null,
    acknowledged: alert.acknowledged === true,
    sessionId: alert.session_id || null,
    iocId: alert.ioc_id || null,
    campaignId: alert.campaign_id || null,
    raw: alert,
  }
}

const LEVEL_LABEL = { high: '高危', medium: '中危', low: '資訊' }

/**
 * L1 real-time alert feed.
 */
export default function AlertFeed({ alerts = [], limit = 8, dense = false, onSelect = null }) {
  const items = alerts.map(normalizeAlert).filter(Boolean).slice(0, limit)

  if (items.length === 0) {
    return (
      <div className="empty-state" style={{ padding: 'var(--sp-8) var(--sp-4)' }}>
        <div className="empty-icon" style={{ width: 40, height: 40 }}>
          <Icon name="radio" size={18} />
        </div>
        <div className="empty-desc">目前沒有 L1 即時警報</div>
      </div>
    )
  }

  return (
    <div className="alert-list">
      {items.map((a) => {
        const body = (
          <>
            <span className="alert-icon">
              <Icon
                name={
                  a.level === 'high'
                    ? 'alertTriangle'
                    : a.level === 'medium'
                      ? 'alertCircle'
                      : 'checkCircle'
                }
                size={15}
              />
            </span>
            <div className="alert-body">
              <div className="alert-title">{a.title}</div>
              {a.description ? (
                <div className="alert-desc" style={dense ? { display: '-webkit-box', WebkitLineClamp: 1, WebkitBoxOrient: 'vertical', overflow: 'hidden' } : undefined}>
                  {a.description}
                </div>
              ) : null}
            </div>
            <div style={{ textAlign: 'right', flexShrink: 0 }}>
              <div className="alert-time">{relativeTime(a.createdAt)}</div>
              <div
                className="alert-time"
                style={{
                  color:
                    a.level === 'high'
                      ? 'var(--error)'
                      : a.level === 'medium'
                        ? 'var(--warning)'
                        : 'var(--info)',
                }}
              >
                {LEVEL_LABEL[a.level]}
              </div>
            </div>
          </>
        )
        return onSelect ? (
          <button
            type="button"
            className={`alert-item ${a.level}`}
            key={a.id}
            onClick={() => onSelect(a)}
            style={{ textAlign: 'left', width: '100%' }}
          >
            {body}
          </button>
        ) : (
          <div className={`alert-item ${a.level}`} key={a.id}>
            {body}
          </div>
        )
      })}
    </div>
  )
}

export { KIND_LABEL }
