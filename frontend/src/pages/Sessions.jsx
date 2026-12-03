import { useCallback, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import api from '../lib/api.js'
import { usePolling } from '../lib/usePolling.js'
import Icon from '../components/Icons.jsx'
import RiskBadge from '../components/RiskBadge.jsx'
import TypologyChip from '../components/TypologyChip.jsx'
import EmptyState from '../components/EmptyState.jsx'
import { useToast } from '../components/ToastProvider.jsx'
import {
  CHANNEL_LABELS,
  SESSION_STATUS_LABELS,
  formatDateTime,
  formatNumber,
  relativeTime,
} from '../lib/format.js'

export default function Sessions() {
  const toast = useToast()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [channelFilter, setChannelFilter] = useState('all')

  const load = useCallback(() => api.get('/sessions'), [])
  const sessions = usePolling(load, 12000, [])
  const list = sessions.data || []

  const channels = useMemo(
    () => Array.from(new Set(list.map((s) => s.channel).filter(Boolean))).sort(),
    [list],
  )

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return list.filter((s) => {
      if (statusFilter !== 'all' && s.status !== statusFilter) return false
      if (channelFilter !== 'all' && s.channel !== channelFilter) return false
      if (!q) return true
      return (
        String(s.persona_name || '').toLowerCase().includes(q) ||
        String(s.id || '').toLowerCase().includes(q) ||
        String(s.typology || '').toLowerCase().includes(q)
      )
    })
  }, [list, query, statusFilter, channelFilter])

  const seed = async () => {
    try {
      const res = await api.post('/demo/seed', { reset: true })
      toast.push('示範資料已生成', `建立 ${res.sessions} 個誘餌會話`, 'success')
      sessions.refresh()
    } catch (err) {
      toast.push('無法生成示範資料', err.message, 'error')
    }
  }

  const activeCount = list.filter((s) => s.status === 'active').length

  return (
    <div className="stagger">
      <div className="page-header">
        <div>
          <h1 className="page-title">誘餌會話</h1>
          <p className="page-subtitle">
            每一次人設代理與詐騙者的接觸都會留下完整紀錄，包含風險評估、提取到的 IOC 與會話狀態。
          </p>
        </div>
        <div className="flex-center gap-2">
          <span className="chip">
            <Icon name="chat" size={11} />
            {list.length} 段
          </span>
          {activeCount > 0 ? (
            <span className="badge success">
              <Icon name="radio" size={11} />
              {activeCount} 進行中
            </span>
          ) : null}
        </div>
      </div>

      {list.length > 0 ? (
        <div className="flex-between flex-wrap gap-3 mb-4">
          <div className="input-group" style={{ maxWidth: 300 }}>
            <span className="input-icon">
              <Icon name="search" size={15} />
            </span>
            <input
              className="input"
              placeholder="搜尋會話 ID、人設、手法…"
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
              {Object.keys(SESSION_STATUS_LABELS).map((s) => (
                <option key={s} value={s}>
                  {SESSION_STATUS_LABELS[s]}
                </option>
              ))}
            </select>
            <select
              className="select"
              style={{ width: 160 }}
              value={channelFilter}
              onChange={(e) => setChannelFilter(e.target.value)}
              aria-label="依頻道篩選"
            >
              <option value="all">全部頻道</option>
              {channels.map((c) => (
                <option key={c} value={c}>
                  {CHANNEL_LABELS[c] || c}
                </option>
              ))}
            </select>
            <span className="chip">{filtered.length} / {list.length}</span>
          </div>
        </div>
      ) : null}

      {sessions.loading && list.length === 0 ? (
        <div className="loading-state">
          <span className="spinner" />
          <span>正在載入會話清單…</span>
        </div>
      ) : null}

      {!sessions.loading && list.length === 0 ? (
        <div className="card">
          <EmptyState
            icon="chat"
            title="尚未有誘餌會話"
            description="啟動一段誘餌對話後，會話會出現在此列表，包含風險分數、提取到的 IOC 數量與完整對話紀錄。"
            actionLabel="一鍵演示"
            onAction={seed}
          />
        </div>
      ) : null}

      {list.length > 0 && filtered.length === 0 ? (
        <div className="card">
          <EmptyState
            icon="filter"
            title="沒有符合條件的會話"
            description="請調整搜尋或篩選條件。"
          />
        </div>
      ) : null}

      {filtered.length > 0 ? (
        <div className="table-wrap">
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ width: 165 }}>會話</th>
                  <th style={{ width: 120 }}>人設</th>
                  <th style={{ width: 120 }}>頻道</th>
                  <th style={{ width: 130 }}>風險</th>
                  <th style={{ width: 140 }}>手法</th>
                  <th style={{ width: 90 }}>IOC</th>
                  <th style={{ width: 100 }}>訊息</th>
                  <th style={{ width: 110 }}>時長</th>
                  <th style={{ width: 110 }}>狀態</th>
                  <th style={{ width: 160 }}>最後活動</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((s) => {
                  const created = s.created_at ? new Date(s.created_at).getTime() : null
                  const last = s.last_message_at ? new Date(s.last_message_at).getTime() : null
                  const duration =
                    created && last ? Math.max(0, Math.round((last - created) / 60000)) : null
                  return (
                    <tr
                      key={s.id}
                      className="clickable"
                      onClick={() => navigate(`/sessions/${s.id}`)}
                    >
                      <td className="mono">{s.id}</td>
                      <td>{s.persona_name || s.persona_id || '—'}</td>
                      <td>
                        <span className="chip">{CHANNEL_LABELS[s.channel] || s.channel}</span>
                      </td>
                      <td>
                        <RiskBadge level={s.risk_level} score={s.risk_score} size="sm" />
                      </td>
                      <td>
                        <TypologyChip typology={s.typology} size="sm" />
                      </td>
                      <td className="num">
                        {s.iocs_found ?? 0}
                        {s.verified_iocs ? (
                          <span className="text-gold" style={{ marginLeft: 4 }}>
                            ({s.verified_iocs})
                          </span>
                        ) : null}
                      </td>
                      <td className="num">{formatNumber(s.message_count)}</td>
                      <td className="num">{duration !== null ? `${duration} 分鐘` : '—'}</td>
                      <td>
                        <span
                          className={`badge ${
                            s.status === 'active'
                              ? 'success'
                              : s.status === 'killed'
                                ? 'error'
                                : ''
                          }`}
                        >
                          {SESSION_STATUS_LABELS[s.status] || s.status}
                        </span>
                      </td>
                      <td className="text-secondary" style={{ fontSize: '0.75rem' }}>
                        <span title={formatDateTime(s.last_message_at)}>
                          {relativeTime(s.last_message_at)}
                        </span>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}
    </div>
  )
}
