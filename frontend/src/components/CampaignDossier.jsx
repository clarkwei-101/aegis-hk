import { Link } from 'react-router-dom'
import Icon from './Icons.jsx'
import RiskBadge from './RiskBadge.jsx'
import TypologyChip, { TYPOLOGY_COLORS } from './TypologyChip.jsx'
import {
  CAMPAIGN_STATUS_LABELS,
  formatMinutes,
  formatNumber,
  formatDateTime,
} from '../lib/format.js'

/**
 * Campaign dossier card. Click through to the full dossier page.
 */
export default function CampaignDossier({ campaign, onOpen }) {
  if (!campaign) return null
  const accent = TYPOLOGY_COLORS[campaign.typology] || '#6366F1'
  const signed = campaign.analyst_signoff === true

  return (
    <Link
      to={`/campaigns/${campaign.id}`}
      className="card hoverable"
      style={{ display: 'block', textDecoration: 'none', color: 'inherit' }}
    >
      <div className="card-header">
        <div style={{ minWidth: 0 }}>
          <div
            className="card-title"
            style={{ fontSize: '0.9375rem', marginBottom: 4, color: 'var(--text-primary)' }}
          >
            {campaign.name}
          </div>
          <div className="flex-center gap-2 flex-wrap">
            <TypologyChip typology={campaign.typology} size="sm" />
            <RiskBadge level={campaign.threat_level} size="sm" />
            <span className={`badge ${campaign.status === 'active' ? 'success' : campaign.status === 'closed' ? '' : 'warning'}`}>
              {CAMPAIGN_STATUS_LABELS[campaign.status] || campaign.status}
            </span>
          </div>
        </div>
        <Icon name="chevronRight" size={18} style={{ color: 'var(--text-muted)', flexShrink: 0 }} />
      </div>

      {campaign.script_summary ? (
        <p
          className="text-secondary"
          style={{
            fontSize: '0.75rem',
            lineHeight: 1.65,
            marginBottom: 'var(--sp-4)',
            display: '-webkit-box',
            WebkitLineClamp: 2,
            WebkitBoxOrient: 'vertical',
            overflow: 'hidden',
          }}
        >
          {campaign.script_summary}
        </p>
      ) : null}

      <div className="grid" style={{ gridTemplateColumns: 'repeat(4, minmax(0, 1fr))', gap: 'var(--sp-3)' }}>
        {[
          { label: '實體', value: formatNumber((campaign.entity_ids || []).length), icon: 'network' },
          { label: 'IOC', value: formatNumber((campaign.ioc_ids || []).length), icon: 'hash' },
          { label: '會話', value: formatNumber((campaign.session_ids || []).length), icon: 'chat' },
          { label: '耗時', value: formatMinutes(campaign.time_burned_minutes), icon: 'clock' },
        ].map((s) => (
          <div
            key={s.label}
            style={{
              background: 'var(--bg-secondary)',
              border: '1px solid var(--border-subtle)',
              borderRadius: 'var(--radius-sm)',
              padding: 'var(--sp-3)',
            }}
          >
            <div className="flex-center gap-2" style={{ color: 'var(--text-muted)', fontSize: '0.625rem' }}>
              <Icon name={s.icon} size={11} />
              {s.label}
            </div>
            <div style={{ fontSize: '0.9375rem', fontWeight: 700, marginTop: 3 }}>{s.value}</div>
          </div>
        ))}
      </div>

      <div className="flex-between mt-4">
        <span className="text-muted" style={{ fontSize: '0.6875rem' }}>
          更新於 {formatDateTime(campaign.updated_at || campaign.created_at)}
        </span>
        {signed ? (
          <span className="badge gold">
            <Icon name="checkCircle" size={11} />
            已簽署 · {campaign.analyst_signoff_by || '分析員'}
          </span>
        ) : (
          <span className="badge warning">
            <Icon name="alertCircle" size={11} />
            待分析員簽署
          </span>
        )}
      </div>
    </Link>
  )
}
