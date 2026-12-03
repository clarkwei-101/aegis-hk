import { formatLatency, relativeTime, formatDateTime, ruleLabel, ruleSeverity } from '../lib/format.js'
import Icon from './Icons.jsx'
import { IOC_TYPE_COLORS } from './IOCBadge.jsx'

/**
 * Highlight IOC values that appear inline inside the message body.
 * Longest-first so overlapping values are matched greedily.
 */
function highlightIocs(text, iocs) {
  if (!text) return [{ text: text || '', isIoc: false }]
  const usable = (iocs || [])
    .filter((i) => i && i.value)
    .map((i) => ({ value: String(i.value), type: i.type }))
    .sort((a, b) => b.value.length - a.value.length)

  if (usable.length === 0) return [{ text, isIoc: false }]

  const parts = []
  let rest = text
  let guard = 0
  while (rest.length > 0 && guard < 200) {
    guard += 1
    let best = null
    let bestIdx = -1
    usable.forEach((ioc) => {
      const idx = rest.indexOf(ioc.value)
      if (idx !== -1 && (best === null || idx < bestIdx)) {
        best = ioc
        bestIdx = idx
      }
    })
    if (!best) {
      parts.push({ text: rest, isIoc: false })
      break
    }
    if (bestIdx > 0) parts.push({ text: rest.slice(0, bestIdx), isIoc: false })
    parts.push({ text: best.value, isIoc: true, type: best.type })
    rest = rest.slice(bestIdx + best.value.length)
  }
  return parts
}

/**
 * A single conversation turn. The persona (our defender) is right-aligned
 * with the indigo gradient; the fraudster is left-aligned, red-tinted.
 */
export default function MessageBubble({ message, iocs = [], assessment = null }) {
  if (!message) return null
  const ours = message.role === 'persona'
  const isAnalyst = message.role === 'analyst'
  const parts = highlightIocs(message.text, iocs)

  const ruleHits = (assessment && assessment.rule_hits) || []

  return (
    <div className={`msg-row ${ours ? 'ours' : 'theirs'}`}>
      <div className="msg-bubble" style={isAnalyst ? { background: 'var(--bg-elevated)', border: '1px solid var(--border-light)' } : undefined}>
        {parts.map((p, i) =>
          p.isIoc ? (
            <span
              key={i}
              className="ioc-inline"
              style={{ borderColor: `${IOC_TYPE_COLORS[p.type] || '#D4AF37'}88` }}
              title="已識別的 IOC"
            >
              {p.text}
            </span>
          ) : (
            <span key={i}>{p.text}</span>
          ),
        )}
      </div>

      <div className="msg-meta">
        <span>{ours ? '人設代理' : isAnalyst ? '分析員' : '詐騙者'}</span>
        <span>{formatDateTime(message.created_at)}</span>
        {ours && message.latency_ms !== undefined && message.latency_ms !== null ? (
          <span className="msg-latency">
            <Icon name="clock" size={11} />
            {formatLatency(message.latency_ms)}
          </span>
        ) : null}
      </div>

      {iocs.length > 0 || ruleHits.length > 0 ? (
        <div className="msg-extract">
          {iocs.length > 0 ? (
            <>
              <span className="inline-flex-center gap-2">
                <Icon name="hash" size={11} />
                提取 IOC：
              </span>
              {iocs.map((ioc) => (
                <span
                  className="chip"
                  key={ioc.id || ioc.value}
                  style={{
                    borderColor: `${IOC_TYPE_COLORS[ioc.type] || '#818CF8'}55`,
                    color: IOC_TYPE_COLORS[ioc.type] || '#818CF8',
                    fontFamily: 'var(--font-mono)',
                  }}
                >
                  {String(ioc.value || '').slice(0, 24)}
                </span>
              ))}
            </>
          ) : null}
          {ruleHits.length > 0 ? (
            <>
              {iocs.length > 0 ? <span className="text-muted">|</span> : null}
              <span className="inline-flex-center gap-2">
                <Icon name="zap" size={11} />
                觸發規則：
              </span>
              {ruleHits.map((hit, idx) => (
                <span
                  className={`rule-hit ${hit.severity || ruleSeverity(hit.rule)}`}
                  key={`${hit.rule}-${idx}`}
                  title={hit.evidence || ruleLabel(hit.rule)}
                >
                  {ruleLabel(hit.rule)}
                </span>
              ))}
            </>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}
