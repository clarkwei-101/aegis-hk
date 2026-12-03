import { IOC_TYPE_LABELS, IOC_TYPE_ICON } from '../lib/format.js'
import Icon from './Icons.jsx'
import CopyButton from './CopyButton.jsx'

const TYPE_COLORS = {
  crypto_wallet: '#8B5CF6',
  bank_account: '#F59E0B',
  fps_id: '#10B981',
  domain: '#3B82F6',
  url: '#6366F1',
  phone: '#EC4899',
  email: '#14B8A6',
  telegram_id: '#38BDF8',
  whatsapp_id: '#22C55E',
  app_download: '#F97316',
  social_handle: '#A855F7',
}

/**
 * IOC badge — type icon + truncated monospace value with copy affordance.
 */
export default function IOCBadge({ ioc, value, type, onClick, showCopy = true, maxChars = 30 }) {
  const iocType = type || (ioc && ioc.type)
  const raw = value || (ioc && ioc.value) || ''
  const color = TYPE_COLORS[iocType] || '#818CF8'
  const label = IOC_TYPE_LABELS[iocType] || iocType || 'IOC'
  const short = raw.length > maxChars ? `${raw.slice(0, maxChars - 1)}…` : raw

  const inner = (
    <span
      className="chip"
      style={{
        color,
        borderColor: `${color}45`,
        background: `${color}14`,
        fontFamily: 'var(--font-mono)',
        fontSize: '0.6875rem',
      }}
    >
      <Icon name={IOC_TYPE_ICON[iocType] || 'hash'} size={11} />
      <span style={{ color: 'var(--text-secondary)' }}>{label}</span>
      {short ? <span style={{ color }}>{short}</span> : null}
    </span>
  )

  if (onClick) {
    return (
      <button type="button" className="copy-btn" onClick={onClick} title={`${label}: ${raw}`}>
        {inner}
      </button>
    )
  }

  return (
    <span className="inline-flex-center gap-2">
      {inner}
      {showCopy && raw ? <CopyButton value={raw} size={12} /> : null}
    </span>
  )
}

export { TYPE_COLORS as IOC_TYPE_COLORS }
