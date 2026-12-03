import { useEffect, useRef, useState } from 'react'
import Icon from './Icons.jsx'
import { formatLatency, relativeTime } from '../lib/format.js'
import RiskGauge from './RiskGauge.jsx'
import TypologyChip from './TypologyChip.jsx'
import MessageBubble from './MessageBubble.jsx'
import { SCAM_SCRIPT_LINES, AGE_BAND_LABELS, ruleLabel, ruleSeverity } from '../lib/format.js'

const AVATAR_COLORS = ['#6366F1', '#8B5CF6', '#EC4899', '#14B8A6', '#F59E0B', '#3B82F6']

function initialOf(name) {
  if (!name) return '?'
  return String(name).trim().charAt(0)
}

/**
 * Live Chat — the demo page. Left: persona + script picker. Right: the
 * conversation, risk gauge and per-turn IOC/rule strips.
 */
export default function ChatPanel({
  personas = [],
  personaId,
  onSelectPersona,
  messages = [],
  session,
  assessment,
  iocs = [],
  alerts = [],
  sending,
  onSend,
  onKill,
  killed,
}) {
  const [draft, setDraft] = useState('')
  const bottomRef = useRef(null)

  useEffect(() => {
    if (bottomRef.current && bottomRef.current.scrollIntoView) {
      bottomRef.current.scrollIntoView({ behavior: 'smooth', block: 'end' })
    }
  }, [messages.length])

  const persona = personas.find((p) => p.id === personaId)
  const isElder = persona && persona.age_band === 'elder'
  const score = assessment ? assessment.score : session ? session.risk_score : 0
  const level = assessment ? assessment.level : session ? session.risk_level : 'low'
  const typology = assessment ? assessment.typology : session ? session.typology : null

  const send = (text) => {
    const value = (text !== undefined ? text : draft).trim()
    if (!value || sending) return
    setDraft('')
    onSend(value)
  }

  const iocsByMessage = {}
  iocs.forEach((ioc) => {
    if (!ioc.message_id) return
    if (!iocsByMessage[ioc.message_id]) iocsByMessage[ioc.message_id] = []
    iocsByMessage[ioc.message_id].push(ioc)
  })

  return (
    <div className="chat-layout">
      {/* ------------------------------------------------- left control pane */}
      <div className="chat-pane">
        <div className="chat-pane-header">
          <div className="card-title">
            <Icon name="users" size={16} />
            誘餌人設
          </div>
          <span className="badge info">{personas.length} 個可用</span>
        </div>

        <div className="chat-pane-body">
          <div>
            <div className="field-label">選擇人設代理</div>
            <div className="persona-list">
              {personas.length === 0 ? (
                <div className="text-muted" style={{ fontSize: '0.75rem', padding: 'var(--sp-3) 0' }}>
                  正在載入人設清單…
                </div>
              ) : (
                personas.map((p) => (
                  <button
                    type="button"
                    key={p.id}
                    className={`persona-item${p.id === personaId ? ' selected' : ''}`}
                    onClick={() => onSelectPersona(p.id)}
                  >
                    <span
                      className="persona-avatar"
                      style={{
                        background: AVATAR_COLORS[(p.name || 'A').charCodeAt(0) % AVATAR_COLORS.length],
                      }}
                    >
                      {initialOf(p.name)}
                    </span>
                    <span className="persona-meta">
                      <span className="persona-name">
                        {p.name}
                        {p.age_band === 'elder' ? (
                          <span className="badge elder">
                            <Icon name="user" size={10} />
                            長者
                          </span>
                        ) : null}
                      </span>
                      <span className="persona-detail">
                        {p.age} 歲 · {p.occupation} · {AGE_BAND_LABELS[p.age_band] || p.age_band}
                      </span>
                    </span>
                    {p.id === personaId ? (
                      <Icon name="checkCircle" size={16} style={{ color: 'var(--primary-light)' }} />
                    ) : null}
                  </button>
                ))
              )}
            </div>
          </div>

          <div className="divider" style={{ margin: 0 }} />

          <div>
            <div className="field-label">話術腳本（點擊即發送）</div>
            <div className="script-list">
              {SCAM_SCRIPT_LINES.map((line) => (
                <button
                  type="button"
                  key={line.typology + line.label}
                  className="script-item"
                  onClick={() => send(line.text)}
                  disabled={sending || killed}
                >
                  <Icon name="zap" size={13} style={{ color: 'var(--warning)', marginTop: 2, flexShrink: 0 }} />
                  <span className="grow">
                    <span className="script-label">{line.label}</span>
                    <span className="script-text">{line.text}</span>
                  </span>
                </button>
              ))}
            </div>
          </div>

          {isElder ? (
            <div className="banner warn" style={{ marginBottom: 0, padding: 'var(--sp-3)' }}>
              <Icon name="alertTriangle" size={15} />
              <div>
                該人設屬<b>長者</b>群體，為香港詐騙案件最高風險受眾，示範時請特別留意情感操控手法。
              </div>
            </div>
          ) : null}
        </div>

        <div className="chat-pane-footer">
          <div className="flex-between mb-3">
            <span className="field-label" style={{ marginBottom: 0 }}>
              頻道狀態
            </span>
            <span className={`pill ${killed ? 'down' : 'ok'}`}>
              <span className={`health-dot ${killed ? 'down' : 'ok'}`} />
              {killed ? '已熔斷' : 'Web 通道在線'}
            </span>
          </div>
          <button
            type="button"
            className="btn btn-danger btn-block btn-sm"
            onClick={onKill}
            disabled={!session || killed || session.status === 'killed'}
          >
            <Icon name="power" size={14} />
            {killed ? '會話已熔斷' : '熔斷會話 (Kill Switch)'}
          </button>
        </div>
      </div>

      {/* --------------------------------------------------- right conversation */}
      <div className="chat-pane">
        <div className="chat-pane-header">
          <div className="card-title">
            <Icon name="radio" size={16} />
            即時誘餌對話
            {session ? (
              <span className="chip" style={{ fontFamily: 'var(--font-mono)', fontSize: '0.625rem' }}>
                {session.id}
              </span>
            ) : null}
          </div>
          <div className="flex-center gap-3">
            {typology ? <TypologyChip typology={typology} size="sm" /> : null}
            {session ? (
              <span className="chip">
                <Icon name="clock" size={11} />
                {relativeTime(session.last_message_at || session.created_at)}
              </span>
            ) : null}
          </div>
        </div>

        <div style={{ padding: 'var(--sp-4) var(--sp-5)', borderBottom: '1px solid var(--border-subtle)' }}>
          <RiskGauge score={score || 0} level={level} pending={sending} />
          {assessment && assessment.explanation ? (
            <p className="text-secondary mt-3" style={{ fontSize: '0.75rem', lineHeight: 1.65 }}>
              {assessment.explanation}
            </p>
          ) : null}
        </div>

        <div className="chat-scroll">
          {messages.length === 0 ? (
            <div className="empty-state">
              <div className="empty-icon">
                <Icon name="chat" size={24} />
              </div>
              <div className="empty-title">尚未開始對話</div>
              <div className="empty-desc">
                從左方選擇一個人設代理，然後點擊左側話術腳本或直接在下方輸入，即可啟動一段詐騙誘餌對話。
              </div>
            </div>
          ) : (
            messages.map((m) => (
              <MessageBubble
                key={m.id}
                message={m}
                iocs={iocsByMessage[m.id] || []}
                assessment={m.role === 'fraudster' ? assessment : null}
              />
            ))
          )}
          {sending ? (
            <div className="msg-row ours">
              <div className="msg-bubble" style={{ opacity: 0.6 }}>
                人設代理正在推理…
              </div>
            </div>
          ) : null}
          <div ref={bottomRef} />
        </div>

        <div className="chat-pane-footer">
          {alerts.length > 0 ? (
            <div className="msg-extract mb-3" style={{ maxWidth: '100%' }}>
              <span className="inline-flex-center gap-2">
                <Icon name="alertTriangle" size={11} />
                L1 警報：
              </span>
              {alerts.map((a) => (
                <span className="rule-hit high" key={a.id}>
                  {a.title || a.kind || a.level || '警報'}
                </span>
              ))}
            </div>
          ) : null}
          {assessment && assessment.rule_hits && assessment.rule_hits.length > 0 ? (
            <div className="msg-extract mb-3" style={{ maxWidth: '100%' }}>
              <span className="inline-flex-center gap-2">
                <Icon name="zap" size={11} />
                本輪觸發規則：
              </span>
              {assessment.rule_hits.map((hit, idx) => (
                <span className={`rule-hit ${hit.severity || ruleSeverity(hit.rule)}`} key={`${hit.rule}-${idx}`}>
                  {ruleLabel(hit.rule)}
                </span>
              ))}
            </div>
          ) : null}
          <div className="chat-input-row">
            <textarea
              className="input"
              rows={2}
              placeholder={
                killed
                  ? '會話已熔斷，無法再發送訊息'
                  : persona
                    ? `以「${persona.name}」的身份回覆詐騙者…`
                    : '請先選擇一個人設代理'
              }
              value={draft}
              disabled={sending || killed || !personaId}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
                  e.preventDefault()
                  send()
                }
              }}
            />
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => send()}
              disabled={sending || killed || !draft.trim() || !personaId}
            >
              <Icon name="send" size={15} />
              發送
            </button>
          </div>
          <div className="flex-between mt-2">
            <span className="text-muted" style={{ fontSize: '0.625rem' }}>
              Cmd / Ctrl + Enter 快速發送
            </span>
            {assessment && assessment.latency_ms !== undefined ? (
              <span className="text-muted" style={{ fontSize: '0.625rem' }}>
                推理延遲 {formatLatency(assessment.latency_ms)}
              </span>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  )
}
