import { RISK_LABELS, RISK_COLORS, riskLevelOf } from '../lib/format.js'
import Icon from './Icons.jsx'

/**
 * Risk level badge. Renders as a coloured pill with a severity dot.
 */
export default function RiskBadge({ level, score, size = 'md', showIcon = false }) {
  const lv = level || riskLevelOf(score)
  const color = RISK_COLORS[lv] || RISK_COLORS.low
  const label = RISK_LABELS[lv] || lv
  const fontSize = size === 'sm' ? '0.625rem' : '0.6875rem'
  return (
    <span
      className={`badge ${lv}`}
      style={{ fontSize, color, borderColor: `${color}55`, background: `${color}18` }}
    >
      <span
        style={{
          width: 5,
          height: 5,
          borderRadius: 9999,
          background: color,
          display: 'inline-block',
        }}
      />
      {showIcon ? <Icon name="alertTriangle" size={11} /> : null}
      {label}
      {score !== undefined && score !== null ? ` ${Math.round(Number(score))}` : ''}
    </span>
  )
}
