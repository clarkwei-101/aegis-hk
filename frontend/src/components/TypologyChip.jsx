import { TYPOLOGY_LABELS } from '../lib/format.js'
import Icon from './Icons.jsx'

const TYPOLOGY_COLORS = {
  investment: '#6366F1',
  impersonation_support: '#3B82F6',
  impersonation_officer: '#8B5CF6',
  fake_platform_advisor: '#A855F7',
  guess_who: '#EC4899',
  job_task: '#F59E0B',
  escort: '#EC4899',
  loan_credit_card: '#F97316',
  other: '#6B6B80',
}

/**
 * Typology chip — the scam-family label used across the console.
 */
export default function TypologyChip({ typology, onClick, active = false, size = 'md' }) {
  const label = TYPOLOGY_LABELS[typology] || typology || '未分類'
  const color = TYPOLOGY_COLORS[typology] || TYPOLOGY_COLORS.other
  const fontSize = size === 'sm' ? '0.625rem' : '0.6875rem'
  const Tag = onClick ? 'button' : 'span'
  return (
    <Tag
      type={onClick ? 'button' : undefined}
      className={`chip${onClick ? ' clickable' : ''}${active ? ' active' : ''}`}
      onClick={onClick}
      style={{
        fontSize,
        color: active ? '#fff' : color,
        borderColor: active ? color : `${color}40`,
        background: active ? `${color}26` : `${color}12`,
      }}
    >
      <Icon name="layers" size={11} />
      {label}
    </Tag>
  )
}

export { TYPOLOGY_COLORS }
