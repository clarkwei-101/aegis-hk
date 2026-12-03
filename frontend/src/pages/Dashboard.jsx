import { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import api from '../lib/api.js'
import { usePolling } from '../lib/usePolling.js'
import StatCard from '../components/StatCard.jsx'
import Sparkline from '../components/Sparkline.jsx'
import BarChart from '../components/BarChart.jsx'
import RiskDistribution from '../components/RiskDistribution.jsx'
import AlertFeed from '../components/AlertFeed.jsx'
import Icon from '../components/Icons.jsx'
import EmptyState from '../components/EmptyState.jsx'
import { useToast } from '../components/ToastProvider.jsx'
import {
  TYPOLOGY_LABELS,
  IOC_TYPE_LABELS,
  formatNumber,
  formatMinutes,
} from '../lib/format.js'
import { TYPOLOGY_COLORS } from '../components/TypologyChip.jsx'
import { IOC_TYPE_COLORS } from '../components/IOCBadge.jsx'

export default function Dashboard() {
  const toast = useToast()
  const [seeding, setSeeding] = useState(false)

  const loadStats = useCallback(() => api.get('/dashboard/stats'), [])
  const loadAlerts = useCallback(() => api.get('/alerts'), [])

  const stats = usePolling(loadStats, 15000, [])
  const alerts = usePolling(loadAlerts, 5000, [])

  const seed = async () => {
    setSeeding(true)
    try {
      const res = await api.post('/demo/seed', { reset: true })
      toast.push(
        '示範資料已生成',
        `建立 ${res.sessions} 個會話、${res.iocs} 個 IOC、${res.entities} 個實體、${res.campaigns} 個活動`,
        'success',
      )
      stats.refresh()
      alerts.refresh()
    } catch (err) {
      toast.push('無法生成示範資料', err.message, 'error')
    } finally {
      setSeeding(false)
    }
  }

  const d = stats.data || {}
  const alertList = alerts.data || []
  const hasData = stats.data !== null

  const typologyRows = Object.entries(d.typology_distribution || {})
    .map(([key, value]) => ({
      key,
      label: TYPOLOGY_LABELS[key] || key,
      value: Number(value) || 0,
      color: TYPOLOGY_COLORS[key] || '#6366F1',
    }))
    .sort((a, b) => b.value - a.value)

  const iocTypeRows = Object.entries(d.ioc_type_distribution || {})
    .map(([key, value]) => ({
      key,
      label: IOC_TYPE_LABELS[key] || key,
      value: Number(value) || 0,
      color: IOC_TYPE_COLORS[key] || '#818CF8',
    }))
    .sort((a, b) => b.value - a.value)

  return (
    <div className="stagger">
      <div className="page-header">
        <div>
          <h1 className="page-title">總覽儀表板</h1>
          <p className="page-subtitle">
            即時掌握誘餌運作規模、指標累積量與詐騙者被消耗的時間成本。
          </p>
        </div>
        <div className="flex-center gap-2">
          <span className="chip">
            <Icon name="clock" size={11} />
            每 15 秒更新
          </span>
        </div>
      </div>

      {/* ------------------------------------------------------- hero strip */}
      <section
        className="card"
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 'var(--sp-6)',
          flexWrap: 'wrap',
          marginBottom: 'var(--sp-5)',
          background:
            'linear-gradient(120deg, rgba(99,102,241,0.13) 0%, rgba(212,175,55,0.05) 55%, transparent 100%)',
          borderColor: 'rgba(99,102,241,0.22)',
        }}
      >
        <div className="flex-center gap-4">
          <div
            style={{
              width: 54,
              height: 54,
              borderRadius: 'var(--radius-md)',
              background: 'var(--grad-primary)',
              display: 'grid',
              placeItems: 'center',
              boxShadow: '0 10px 30px rgba(99,102,241,0.35)',
              flexShrink: 0,
            }}
          >
            <Icon name="shield" size={28} strokeWidth={2.2} style={{ color: '#fff' }} />
          </div>
          <div>
            <div
              style={{
                fontSize: '1.375rem',
                fontWeight: 700,
                letterSpacing: '0.01em',
                background: 'var(--grad-gold)',
                WebkitBackgroundClip: 'text',
                backgroundClip: 'text',
                WebkitTextFillColor: 'transparent',
              }}
            >
              Aegis HK
            </div>
            <div className="text-secondary" style={{ fontSize: '0.75rem', marginTop: 2 }}>
              香港 AI 反詐騙誘餌情報平台 · Scam-Baiting Intelligence Platform
            </div>
            <div className="flex-center gap-3 mt-3 flex-wrap">
              <span className="pill ok">
                <span className="health-dot ok" />
                L1 警報串流運作中
              </span>
              <span className="chip">
                <Icon name="clock" size={11} />
                每 5 秒更新
              </span>
              {d.avg_response_latency_ms ? (
                <span className="chip">
                  <Icon name="zap" size={11} />
                  平均回應 {formatNumber(d.avg_response_latency_ms)} ms
                </span>
              ) : null}
            </div>
          </div>
        </div>

        <div className="flex-center gap-3">
          <button type="button" className="btn btn-primary" onClick={seed} disabled={seeding}>
            <Icon name="zap" size={16} />
            {seeding ? '生成中…' : '一鍵演示 / Seed Demo Data'}
          </button>
        </div>
      </section>

      {/* -------------------------------------------------------- stat cards */}
      <section className="grid grid-4 mb-5">
        <StatCard
          label="誘餌會話總數"
          value={formatNumber(d.total_sessions)}
          icon="chat"
          meta={
            d.active_sessions !== undefined ? (
              <>
                <Icon name="radio" size={11} />
                {formatNumber(d.active_sessions)} 個進行中
              </>
            ) : null
          }
        />
        <StatCard
          label="已擷取 IOC"
          value={formatNumber(d.total_iocs)}
          icon="hash"
          meta={
            d.total_entities !== undefined ? (
              <>
                <Icon name="network" size={11} />
                {formatNumber(d.total_entities)} 個關聯實體
              </>
            ) : null
          }
        />
        <StatCard
          label="已核實 IOC"
          value={formatNumber(d.verified_iocs)}
          icon="checkCircle"
          tone="gold"
          meta={
            d.total_iocs ? (
              <>
                <Icon name="trendingUp" size={11} />
                核實率{' '}
                {d.total_iocs > 0
                  ? `${((Number(d.verified_iocs) / Number(d.total_iocs)) * 100).toFixed(0)}%`
                  : '0%'}
              </>
            ) : null
          }
        />
        <StatCard
          label="詐騙者耗時"
          value={formatMinutes(d.time_burned_minutes)}
          icon="clock"
          meta={
            d.active_campaigns !== undefined ? (
              <>
                <Icon name="target" size={11} />
                {formatNumber(d.active_campaigns)} 個活躍活動
              </>
            ) : null
          }
        />
      </section>

      {/* -------------------------------------------------- charts + alert feed */}
      <section className="grid mb-5" style={{ gridTemplateColumns: 'minmax(0, 2fr) minmax(320px, 1fr)' }}>
        <div className="card">
          <div className="card-header">
            <div className="card-title">
              <Icon name="trendingUp" size={16} />
              14 日趨勢
            </div>
            <span className="card-subtitle">每日會話數與 IOC 提取量</span>
          </div>
          {stats.loading && !hasData ? (
            <div className="loading-state">
              <span className="spinner" />
              <span>正在載入趨勢數據…</span>
            </div>
          ) : (d.timeline || []).length === 0 ? (
            <EmptyState
              icon="trendingUp"
              title="尚未有時間序列數據"
              description="啟動示範資料後，系統會繪製過去 14 日的會話與 IOC 趨勢。"
              actionLabel="一鍵演示"
              onAction={seed}
            />
          ) : (
            <Sparkline data={d.timeline} />
          )}
        </div>

        <div className="card">
          <div className="card-header">
            <div className="card-title">
              <Icon name="radio" size={16} />
              L1 即時警報
            </div>
            <Link to="/evidence" className="card-subtitle">
              查看證據鏈
            </Link>
          </div>
          {alerts.loading && alertList.length === 0 ? (
            <div className="loading-state">
              <span className="spinner" />
              <span>串流中…</span>
            </div>
          ) : (
            <AlertFeed alerts={alertList} limit={8} />
          )}
        </div>
      </section>

      <section className="grid grid-3">
        <div className="card">
          <div className="card-header">
            <div className="card-title">
              <Icon name="activity" size={16} />
              風險分佈
            </div>
          </div>
          <RiskDistribution distribution={d.risk_distribution || {}} />
        </div>

        <div className="card">
          <div className="card-header">
            <div className="card-title">
              <Icon name="layers" size={16} />
              詐騙手法分佈
            </div>
          </div>
          {typologyRows.length === 0 ? (
            <div className="text-muted" style={{ fontSize: '0.75rem', padding: 'var(--sp-6) 0' }}>
              暫無手法分類數據
            </div>
          ) : (
            <BarChart data={typologyRows} />
          )}
        </div>

        <div className="card">
          <div className="card-header">
            <div className="card-title">
              <Icon name="hash" size={16} />
              IOC 類型分佈
            </div>
          </div>
          {iocTypeRows.length === 0 ? (
            <div className="text-muted" style={{ fontSize: '0.75rem', padding: 'var(--sp-6) 0' }}>
              暫無 IOC 類型數據
            </div>
          ) : (
            <BarChart data={iocTypeRows} />
          )}
        </div>
      </section>
    </div>
  )
}
