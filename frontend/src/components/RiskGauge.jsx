import { riskLevelOf, RISK_COLORS, RISK_LABELS } from '../lib/format.js'

/**
 * Animated arc risk gauge, score 0-100, coloured by band.
 *
 * ``pending`` marks the window in which a turn is being scored: the score
 * is not known yet, so it must not be rendered as a confident "0 / 低風險"
 * — during a live demo that reads as "this message is safe" when in fact
 * the analysis has simply not finished.
 */
export default function RiskGauge({ score = 0, level, size = 108, showLevel = true, pending = false }) {
  const numeric = Math.max(0, Math.min(100, Number(score) || 0))
  const lv = level || riskLevelOf(numeric)
  const color = pending ? 'var(--text-muted)' : (RISK_COLORS[lv] || RISK_COLORS.low)

  const stroke = 9
  const r = (size - stroke) / 2 - 2
  const cx = size / 2
  const cy = size / 2
  const circumference = Math.PI * r // 180-degree arc
  const pct = numeric / 100
  const dash = circumference * pct

  return (
    <div className="risk-gauge">
      <div className="gauge-wrap" style={{ width: size, height: size * 0.62 }}>
        <svg width={size} height={size * 0.62} viewBox={`0 0 ${size} ${size * 0.62}`} role="img" aria-label={pending ? '風險分數分析中' : `風險分數 ${numeric}`}>
          <path
            d={`M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}`}
            fill="none"
            stroke="rgba(255,255,255,0.07)"
            strokeWidth={stroke}
            strokeLinecap="round"
          />
          <path
            d={`M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}`}
            fill="none"
            stroke={color}
            strokeWidth={stroke}
            strokeLinecap="round"
            strokeDasharray={`${dash} ${circumference}`}
            style={{ transition: 'stroke-dasharray 0.8s cubic-bezier(0.4,0,0.2,1), stroke 0.4s' }}
          />
        </svg>
        <div className="gauge-value">
          {pending ? (
            <span className="gauge-score" style={{ color, fontSize: '0.75rem' }}>分析中</span>
          ) : (
            <>
              <span className="gauge-score" style={{ color }}>
                {Math.round(numeric)}
              </span>
              <span className="gauge-max">/ 100</span>
            </>
          )}
        </div>
      </div>
      {showLevel ? (
        <div>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>即時風險分數</div>
          <div style={{ fontSize: '0.9375rem', fontWeight: 600, color, marginTop: 2 }}>
            {pending ? '評估中' : RISK_LABELS[lv]}
          </div>
          <div style={{ fontSize: '0.6875rem', color: 'var(--text-muted)', marginTop: 2 }}>
            {pending
              ? '正在分析詐騙手法與指標'
              : numeric <= 30 ? '未達預警線' : numeric <= 70 ? '已觸發預警' : '高危，須人工介入'}
          </div>
        </div>
      ) : null}
    </div>
  )
}
