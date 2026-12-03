import React, { useMemo, useState } from 'react'
import Icon from './Icons.jsx'
import CopyButton from './CopyButton.jsx'
import {
  IOC_TYPE_LABELS,
  IOC_TYPE_ICON,
  IOC_STATUS_LABELS,
  IOC_STATUS_TONE,
  formatDateTime,
  formatPercent,
} from '../lib/format.js'
import { IOC_TYPE_COLORS } from './IOCBadge.jsx'

function StatusBadge({ status }) {
  const tone = IOC_STATUS_TONE[status] || 'info'
  return <span className={`badge ${tone}`}>{IOC_STATUS_LABELS[status] || status || '未知'}</span>
}

function Confidence({ value }) {
  const pct = Math.max(0, Math.min(100, (Number(value) || 0) * 100))
  return (
    <span className="confidence">
      <span className="confidence-track">
        <span
          className="confidence-fill"
          style={{ width: `${pct}%`, background: pct >= 80 ? 'var(--success)' : pct >= 50 ? 'var(--primary)' : 'var(--warning)' }}
        />
      </span>
      <span className="confidence-value">{formatPercent(value, 0)}</span>
    </span>
  )
}

/**
 * IOC vault table with search, filters, expandable evidence span and a
 * verify action.
 */
export default function IOCTable({
  iocs = [],
  onVerify,
  onOpenCampaign,
  loading = false,
  emptyNode = null,
}) {
  const [query, setQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [typeFilter, setTypeFilter] = useState('all')
  const [expanded, setExpanded] = useState(null)

  const types = useMemo(() => {
    const set = new Set(iocs.map((i) => i.type).filter(Boolean))
    return Array.from(set).sort()
  }, [iocs])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return iocs.filter((ioc) => {
      if (statusFilter !== 'all' && ioc.status !== statusFilter) return false
      if (typeFilter !== 'all' && ioc.type !== typeFilter) return false
      if (!q) return true
      return (
        String(ioc.value || '').toLowerCase().includes(q) ||
        String(ioc.label || '').toLowerCase().includes(q) ||
        String(ioc.normalized_value || '').toLowerCase().includes(q)
      )
    })
  }, [iocs, query, statusFilter, typeFilter])

  if (loading && iocs.length === 0) {
    return (
      <div className="loading-state">
        <span className="spinner" />
        <span>正在載入 IOC 清單…</span>
      </div>
    )
  }

  if (iocs.length === 0) {
    return emptyNode
  }

  return (
    <div>
      <div className="flex-between flex-wrap gap-3 mb-4">
        <div className="input-group" style={{ maxWidth: 320 }}>
          <span className="input-icon">
            <Icon name="search" size={15} />
          </span>
          <input
            className="input"
            placeholder="搜尋 IOC 值、標籤…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <div className="filter-row">
          <select
            className="select"
            style={{ width: 150 }}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="依狀態篩選"
          >
            <option value="all">全部狀態</option>
            {Object.keys(IOC_STATUS_LABELS).map((s) => (
              <option key={s} value={s}>
                {IOC_STATUS_LABELS[s]}
              </option>
            ))}
          </select>
          <select
            className="select"
            style={{ width: 170 }}
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            aria-label="依類型篩選"
          >
            <option value="all">全部類型</option>
            {types.map((t) => (
              <option key={t} value={t}>
                {IOC_TYPE_LABELS[t] || t}
              </option>
            ))}
          </select>
          <span className="chip">{filtered.length} / {iocs.length}</span>
        </div>
      </div>

      <div className="table-wrap">
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th style={{ width: 44 }} />
                <th>IOC 值</th>
                <th style={{ width: 130 }}>類型</th>
                <th style={{ width: 140 }}>信心度</th>
                <th style={{ width: 100 }}>狀態</th>
                <th style={{ width: 160 }}>來源</th>
                <th style={{ width: 150 }}>最後出現</th>
                <th style={{ width: 120 }}>操作</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((ioc) => {
                const color = IOC_TYPE_COLORS[ioc.type] || '#818CF8'
                const isOpen = expanded === ioc.id
                return (
                  <React.Fragment key={ioc.id}>
                    <tr className={ioc.status === 'verified' ? 'verified-row' : ''}>
                      <td>
                        <span
                          style={{
                            width: 26,
                            height: 26,
                            borderRadius: 8,
                            display: 'inline-grid',
                            placeItems: 'center',
                            background: `${color}1A`,
                            color,
                          }}
                        >
                          <Icon name={IOC_TYPE_ICON[ioc.type] || 'hash'} size={14} />
                        </span>
                      </td>
                      <td>
                        <div className="flex-center gap-2">
                          <span className="mono" style={{ color: 'var(--text-primary)' }}>
                            {ioc.value}
                          </span>
                          <CopyButton value={ioc.value} />
                        </div>
                        {ioc.label ? (
                          <div className="text-muted" style={{ fontSize: '0.6875rem' }}>
                            {ioc.label}
                          </div>
                        ) : null}
                      </td>
                      <td>
                        <span className="chip" style={{ color, borderColor: `${color}45`, background: `${color}12` }}>
                          {IOC_TYPE_LABELS[ioc.type] || ioc.type}
                        </span>
                      </td>
                      <td>
                        <Confidence value={ioc.confidence} />
                      </td>
                      <td>
                        <StatusBadge status={ioc.status} />
                      </td>
                      <td>
                        <div className="tag-row">
                          {(ioc.sources || []).slice(0, 3).map((s) => (
                            <span className="chip" key={s} style={{ fontSize: '0.625rem' }}>
                              {s}
                            </span>
                          ))}
                          {(ioc.sources || []).length > 3 ? (
                            <span className="chip" style={{ fontSize: '0.625rem' }}>
                              +{ioc.sources.length - 3}
                            </span>
                          ) : null}
                        </div>
                      </td>
                      <td className="text-secondary" style={{ fontSize: '0.75rem' }}>
                        {formatDateTime(ioc.last_seen_at)}
                      </td>
                      <td>
                        <div className="flex-center gap-2">
                          <button
                            type="button"
                            className="btn btn-outline btn-sm"
                            onClick={() => setExpanded(isOpen ? null : ioc.id)}
                          >
                            <Icon name="eye" size={13} />
                            {isOpen ? '收起' : '詳情'}
                          </button>
                          {ioc.status !== 'verified' && onVerify ? (
                            <button
                              type="button"
                              className="btn btn-gold btn-sm"
                              onClick={() => onVerify(ioc)}
                            >
                              <Icon name="checkCircle" size={13} />
                              核實
                            </button>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                    {isOpen ? (
                      <tr>
                        <td colSpan={8} style={{ background: 'var(--bg-secondary)' }}>
                          <div className="kv">
                            {ioc.evidence_span ? (
                              <div>
                                <div className="kv-key mb-2">原文佐證 (evidence span)</div>
                                <div className="evidence-span">「{ioc.evidence_span}」</div>
                              </div>
                            ) : null}
                            <div className="kv-row">
                              <span className="kv-key">正規化值</span>
                              <span className="kv-val mono">{ioc.normalized_value || '—'}</span>
                            </div>
                            <div className="kv-row">
                              <span className="kv-key">首次出現</span>
                              <span className="kv-val">{formatDateTime(ioc.first_seen_at)}</span>
                            </div>
                            <div className="kv-row">
                              <span className="kv-key">來源會話</span>
                              <span className="kv-val mono">{ioc.session_id || '—'}</span>
                            </div>
                            <div className="kv-row">
                              <span className="kv-key">來源訊息</span>
                              <span className="kv-val mono">{ioc.message_id || '—'}</span>
                            </div>
                            <div className="kv-row">
                              <span className="kv-key">關聯實體</span>
                              <span className="kv-val mono">{ioc.entity_id || '—'}</span>
                            </div>
                            <div className="kv-row">
                              <span className="kv-key">關聯活動</span>
                              <span className="kv-val">
                                {ioc.campaign_id ? (
                                  <button
                                    type="button"
                                    className="chip clickable"
                                    onClick={() => onOpenCampaign && onOpenCampaign(ioc.campaign_id)}
                                  >
                                    <Icon name="target" size={11} />
                                    {ioc.campaign_id}
                                  </button>
                                ) : (
                                  '—'
                                )}
                              </span>
                            </div>
                            <div className="kv-row">
                              <span className="kv-key">SHA-256</span>
                              <span className="kv-val mono">{ioc.sha256 || '—'}</span>
                            </div>
                          </div>
                        </td>
                      </tr>
                    ) : null}
                  </React.Fragment>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="empty-state">
          <div className="empty-icon">
            <Icon name="search" size={22} />
          </div>
          <div className="empty-title">沒有符合條件的 IOC</div>
          <div className="empty-desc">請調整搜尋關鍵字或篩選條件。</div>
        </div>
      ) : null}
    </div>
  )
}
