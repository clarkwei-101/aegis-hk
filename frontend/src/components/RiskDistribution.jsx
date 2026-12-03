import { RISK_COLORS, RISK_LABELS } from '../lib/format.js'

/**
 * Risk distribution — horizontal stacked bar plus a labelled legend.
 */
export default function RiskDistribution({ distribution = {} }) {
  const order = ['low', 'medium', 'high']
  const entries = order
    .map((k) => ({ key: k, value: Number(distribution[k]) || 0 }))
    .filter((e) => e.value > 0)
  const total = entries.reduce((sum, e) => sum + e.value, 0)

  if (total === 0) {
    return (
      <div className="empty-state" style={{ padding: 'var(--sp-8) 0' }}>
        <div className="empty-desc">暫無風險分佈數據</div>
      </div>
    )
  }

  return (
    <div>
      <div className="stacked-bar">
        {entries.map((e) => (
          <div
            key={e.key}
            className="stacked-seg"
            style={{ flexGrow: e.value, background: RISK_COLORS[e.key] }}
            title={`${RISK_LABELS[e.key]}: ${e.value}`}
          />
        ))}
      </div>
      <div className="legend mt-4">
        {order.map((k) => {
          const value = Number(distribution[k]) || 0
          const pct = total > 0 ? (value / total) * 100 : 0
          return (
            <span className="legend-item" key={k}>
              <span className="legend-swatch" style={{ background: RISK_COLORS[k] }} />
              {RISK_LABELS[k]}
              <span style={{ color: 'var(--text-primary)', fontWeight: 600 }}>{value}</span>
              <span style={{ color: 'var(--text-muted)' }}>({pct.toFixed(0)}%)</span>
            </span>
          )
        })}
      </div>
    </div>
  )
}
