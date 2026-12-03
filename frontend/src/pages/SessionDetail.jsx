import { useCallback, useState } from 'react'
import { useParams, Link, useNavigate } from 'react-router-dom'
import api from '../lib/api.js'
import { usePolling } from '../lib/usePolling.js'
import Icon from '../components/Icons.jsx'
import RiskBadge from '../components/RiskBadge.jsx'
import TypologyChip from '../components/TypologyChip.jsx'
import IOCBadge from '../components/IOCBadge.jsx'
import EmptyState from '../components/EmptyState.jsx'
import MessageBubble from '../components/MessageBubble.jsx'
import { useToast } from '../components/ToastProvider.jsx'
import {
  CHANNEL_LABELS,
  SESSION_STATUS_LABELS,
  RISK_COMPONENT_LABELS,
  ruleLabel,
  ruleSeverity,
  formatDateTime,
  formatLatency,
  formatNumber,
} from '../lib/format.js'

const COMPONENT_KEYS = ['text_risk', 'behavior_risk', 'url_risk', 'history_risk']

function ComponentBar({ label, value }) {
  const n = Math.max(0, Math.min(100, Number(value) || 0))
  const color = n >= 71 ? 'var(--error)' : n >= 31 ? 'var(--warning)' : 'var(--success)'
  return (
    <div style={{ marginBottom: 'var(--sp-3)' }}>
      <div className="flex-between" style={{ marginBottom: 5 }}>
        <span className="text-secondary" style={{ fontSize: '0.75rem' }}>
          {label}
        </span>
        <span className="num" style={{ fontSize: '0.75rem', fontWeight: 600, color }}>
          {Math.round(n)}
        </span>
      </div>
      <div className="bar-track">
        <div className="bar-fill" style={{ width: `${Math.max(n, 2)}%`, background: color }} />
      </div>
    </div>
  )
}

export default function SessionDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const toast = useToast()
  const [killing, setKilling] = useState(false)

  const load = useCallback(() => api.get(`/sessions/${id}`), [id])
  const detail = usePolling(load, 15000, [id])

  const payload = detail.data || {}
  const session = payload.session
  const messages = payload.messages || []
  const assessment = payload.assessment
  const iocs = payload.iocs || []
  const alerts = payload.alerts || []
  const campaign = payload.campaign
  const evidence = payload.evidence || []

  const kill = async () => {
    setKilling(true)
    try {
      await api.post(`/sessions/${id}/kill`)
      toast.push('會話已熔斷', '誘餌代理已停止對話，事件已寫入證據鏈。', 'success')
      detail.refresh()
    } catch (err) {
      toast.push('熔斷失敗', err.message, 'error')
    } finally {
      setKilling(false)
    }
  }

  if (detail.loading && !session) {
    return (
      <div className="loading-state" style={{ minHeight: 320 }}>
        <span className="spinner" />
        <span>正在載入會話內容…</span>
      </div>
    )
  }

  if (detail.error) {
    return (
      <div className="card">
        <div className="banner error" style={{ marginBottom: 0 }}>
          <Icon name="alertTriangle" size={18} />
          <div>
            <div className="banner-title">無法載入會話</div>
            <div>{detail.error.message}</div>
          </div>
          <div className="banner-actions">
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => navigate('/sessions')}>
              返回列表
            </button>
          </div>
        </div>
      </div>
    )
  }

  if (!session) {
    return (
      <div className="card">
        <EmptyState
          icon="chat"
          title="找不到此會話"
          description={`ID 為 ${id} 的會話不存在。`}
          actionLabel="返回會話列表"
          onAction={() => navigate('/sessions')}
        />
      </div>
    )
  }

  const iocsByMessage = {}
  iocs.forEach((ioc) => {
    if (!ioc.message_id) return
    if (!iocsByMessage[ioc.message_id]) iocsByMessage[ioc.message_id] = []
    iocsByMessage[ioc.message_id].push(ioc)
  })

  const components = (assessment && assessment.components) || {}
  const killed = session.status === 'killed'

  return (
    <div className="stagger">
      <div className="flex-between mb-4 flex-wrap gap-3">
        <Link to="/sessions" className="chip clickable">
          <Icon name="chevronLeft" size={12} />
          返回會話列表
        </Link>
        <span className="chip mono">{session.id}</span>
      </div>

      <div className="page-header">
        <div>
          <h1 className="page-title">
            {session.persona_name || session.persona_id || '誘餌會話'}
          </h1>
          <div className="flex-center gap-2 mt-3 flex-wrap">
            <RiskBadge level={session.risk_level} score={session.risk_score} />
            {session.typology ? <TypologyChip typology={session.typology} /> : null}
            <span className="chip">
              <Icon name="radio" size={11} />
              {CHANNEL_LABELS[session.channel] || session.channel}
            </span>
            <span className={`badge ${killed ? 'error' : session.status === 'active' ? 'success' : ''}`}>
              {SESSION_STATUS_LABELS[session.status] || session.status}
            </span>
          </div>
        </div>
        <button
          type="button"
          className="btn btn-danger"
          onClick={kill}
          disabled={killing || killed || session.status !== 'active'}
        >
          <Icon name="power" size={15} />
          {killed ? '會話已熔斷' : killing ? '熔斷中…' : '熔斷會話'}
        </button>
      </div>

      <div className="grid mb-5" style={{ gridTemplateColumns: 'minmax(0, 1.6fr) minmax(300px, 1fr)' }}>
        {/* ------------------------------------------------------ transcript */}
        <div className="card">
          <div className="card-header">
            <div className="card-title">
              <Icon name="chat" size={16} />
              完整對話紀錄
            </div>
            <span className="card-subtitle">{formatNumber(session.message_count)} 則訊息</span>
          </div>
          {messages.length === 0 ? (
            <EmptyState
              icon="chat"
              title="此會話沒有對話紀錄"
              description="會話可能剛建立，或對話內容已被清理。"
            />
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--sp-4)' }}>
              {messages.map((m) => (
                <MessageBubble
                  key={m.id}
                  message={m}
                  iocs={iocsByMessage[m.id] || []}
                  assessment={m.role === 'fraudster' ? assessment : null}
                />
              ))}
            </div>
          )}
        </div>

        {/* ----------------------------------------------------- assessment */}
        <div>
          <div className="card mb-4">
            <div className="card-header">
              <div className="card-title">
                <Icon name="activity" size={16} />
                風險評估拆解
              </div>
              {assessment ? (
                <span className="badge info">{assessment.llm_model || 'LLM'}</span>
              ) : null}
            </div>
            {assessment ? (
              <>
                {COMPONENT_KEYS.map((k) => (
                  <ComponentBar
                    key={k}
                    label={RISK_COMPONENT_LABELS[k] || k}
                    value={components[k]}
                  />
                ))}
                {assessment.llm_summary ? (
                  <div className="prose-block mt-4" style={{ fontSize: '0.75rem' }}>
                    {assessment.llm_summary}
                  </div>
                ) : null}
                {assessment.recommendation ? (
                  <div className="banner info mt-3" style={{ marginBottom: 0, fontSize: '0.75rem' }}>
                    <Icon name="info" size={16} />
                    <div>{assessment.recommendation}</div>
                  </div>
                ) : null}
                {assessment.rule_hits && assessment.rule_hits.length > 0 ? (
                  <>
                    <div className="field-label mt-4">觸發規則</div>
                    <div className="tag-row">
                      {assessment.rule_hits.map((hit, idx) => (
                        <span
                          className={`rule-hit ${hit.severity || ruleSeverity(hit.rule)}`}
                          key={`${hit.rule}-${idx}`}
                          title={hit.evidence || ruleLabel(hit.rule)}
                        >
                          {ruleLabel(hit.rule)}
                        </span>
                      ))}
                    </div>
                  </>
                ) : null}
              </>
            ) : (
              <div className="text-muted" style={{ fontSize: '0.8125rem' }}>
                此會話尚未產生風險評估。
              </div>
            )}
          </div>

          <div className="card mb-4">
            <div className="card-header">
              <div className="card-title">
                <Icon name="hash" size={16} />
                提取到的 IOC
              </div>
              <span className="card-subtitle">{iocs.length} 個</span>
            </div>
            {iocs.length === 0 ? (
              <div className="text-muted" style={{ fontSize: '0.8125rem' }}>
                尚未從此會話提取到任何指標。
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--sp-3)' }}>
                {iocs.map((ioc) => (
                  <div key={ioc.id}>
                    <div className="flex-between flex-wrap gap-2">
                      <IOCBadge ioc={ioc} />
                      <span className={`badge ${ioc.status === 'verified' ? 'success' : 'info'}`}>
                        {ioc.status === 'verified' ? '已核實' : '已擷取'}
                      </span>
                    </div>
                    {ioc.evidence_span ? (
                      <div className="evidence-span mt-2">「{ioc.evidence_span}」</div>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="card mb-4">
            <div className="card-header">
              <div className="card-title">
                <Icon name="target" size={16} />
                關聯詐騙活動
              </div>
            </div>
            {campaign ? (
              <Link to={`/campaigns/${campaign.id}`} className="chip clickable">
                <Icon name="target" size={11} />
                {campaign.name}
              </Link>
            ) : (
              <div className="text-muted" style={{ fontSize: '0.8125rem' }}>
                此會話尚未歸入任何活動卷宗。
              </div>
            )}
          </div>

          <div className="card mb-4">
            <div className="card-header">
              <div className="card-title">
                <Icon name="alertTriangle" size={16} />
                本會話警報
              </div>
              <span className="card-subtitle">{alerts.length} 條</span>
            </div>
            {alerts.length === 0 ? (
              <div className="text-muted" style={{ fontSize: '0.8125rem' }}>
                此會話尚未觸發警報。
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--sp-3)' }}>
                {alerts.map((a) => (
                  <div className="kv-row" key={a.id}>
                    <span className={`badge ${a.level === 'L1' ? 'error' : 'warning'}`}>
                      {a.level || 'L2'}
                    </span>
                    <span style={{ flex: 1 }}>{a.title || a.kind}</span>
                    {a.created_at ? (
                      <span className="text-muted" style={{ fontSize: '0.6875rem' }}>
                        {new Date(a.created_at).toLocaleString('zh-HK')}
                      </span>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="card">
            <div className="card-header">
              <div className="card-title">
                <Icon name="fileText" size={16} />
                證據記錄
              </div>
              <span className="card-subtitle">{evidence.length} 條</span>
            </div>
            {evidence.length === 0 ? (
              <div className="text-muted" style={{ fontSize: '0.8125rem' }}>
                暫無相關證據記錄。
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--sp-2)' }}>
                {evidence.map((ev) => (
                  <div className="kv-row" key={ev.id}>
                    <span className="kv-key mono">#{ev.seq} {ev.event_type}</span>
                    <span className="kv-val text-secondary" style={{ fontSize: '0.6875rem' }}>
                      {formatDateTime(ev.created_at)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <div className="card-title">
            <Icon name="info" size={16} />
            會話中繼資料
          </div>
          {assessment && assessment.latency_ms ? (
            <span className="card-subtitle">平均延遲 {formatLatency(assessment.latency_ms)}</span>
          ) : null}
        </div>
        <div className="grid grid-3">
          {[
            { label: '建立時間', value: formatDateTime(session.created_at) },
            { label: '最後訊息', value: formatDateTime(session.last_message_at) },
            { label: '訊息數', value: formatNumber(session.message_count) },
            { label: '已核實 IOC', value: formatNumber(session.verified_iocs) },
            { label: '提取 IOC', value: formatNumber(session.iocs_found) },
            { label: '頻道', value: CHANNEL_LABELS[session.channel] || session.channel },
          ].map((m) => (
            <div key={m.label}>
              <div className="kv-key">{m.label}</div>
              <div style={{ fontSize: '0.8125rem', fontWeight: 600, marginTop: 2 }}>{m.value}</div>
            </div>
          ))}
        </div>
        {session.summary ? (
          <div className="prose-block mt-4">{session.summary}</div>
        ) : null}
      </div>
    </div>
  )
}
