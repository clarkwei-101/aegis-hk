import { useCallback, useState } from 'react'
import { useParams, Link, useNavigate } from 'react-router-dom'
import api from '../lib/api.js'
import { usePolling } from '../lib/usePolling.js'
import Icon from '../components/Icons.jsx'
import RiskBadge from '../components/RiskBadge.jsx'
import TypologyChip from '../components/TypologyChip.jsx'
import IOCBadge from '../components/IOCBadge.jsx'
import CopyButton from '../components/CopyButton.jsx'
import EmptyState from '../components/EmptyState.jsx'
import Modal from '../components/Modal.jsx'
import { useToast } from '../components/ToastProvider.jsx'
import {
  CAMPAIGN_STATUS_LABELS,
  ENTITY_TYPE_LABELS,
  SESSION_STATUS_LABELS,
  CHANNEL_LABELS,
  formatDateTime,
  formatMinutes,
  formatNumber,
  formatPercent,
} from '../lib/format.js'

export default function CampaignDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const toast = useToast()
  const [signoffOpen, setSignoffOpen] = useState(false)
  const [analyst, setAnalyst] = useState('')
  const [signing, setSigning] = useState(false)

  const load = useCallback(() => api.get(`/campaigns/${id}`), [id])
  const detail = usePolling(load, 20000, [id])

  const payload = detail.data || {}
  const campaign = payload.campaign
  const entities = payload.entities || []
  const iocs = payload.iocs || []
  const sessions = payload.sessions || []
  const evidence = payload.evidence || []

  const signoff = async () => {
    setSigning(true)
    try {
      const res = await api.post(`/campaigns/${id}/signoff`, { analyst: analyst || '分析員' })
      if (res.campaign) {
        toast.push('卷宗已簽署', `由 ${res.campaign.analyst_signoff_by || analyst} 完成簽署`, 'success')
      }
      setSignoffOpen(false)
      detail.refresh()
    } catch (err) {
      toast.push('簽署失敗', err.message, 'error')
    } finally {
      setSigning(false)
    }
  }

  if (detail.loading && !campaign) {
    return (
      <div className="loading-state" style={{ minHeight: 320 }}>
        <span className="spinner" />
        <span>正在載入卷宗內容…</span>
      </div>
    )
  }

  if (detail.error) {
    return (
      <div className="card">
        <div className="banner error" style={{ marginBottom: 0 }}>
          <Icon name="alertTriangle" size={18} />
          <div>
            <div className="banner-title">無法載入卷宗</div>
            <div>{detail.error.message}</div>
          </div>
          <div className="banner-actions">
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => navigate('/campaigns')}>
              返回列表
            </button>
          </div>
        </div>
      </div>
    )
  }

  if (!campaign) {
    return (
      <div className="card">
        <EmptyState
          icon="target"
          title="找不到此卷宗"
          description={`ID 為 ${id} 的卷宗不存在或已被刪除。`}
          actionLabel="返回卷宗列表"
          onAction={() => navigate('/campaigns')}
        />
      </div>
    )
  }

  const signed = campaign.analyst_signoff === true

  return (
    <div className="stagger">
      <div className="flex-between mb-4 flex-wrap gap-3">
        <Link to="/campaigns" className="chip clickable">
          <Icon name="chevronLeft" size={12} />
          返回卷宗列表
        </Link>
        <span className="chip mono">{campaign.id}</span>
      </div>

      <div className="page-header">
        <div>
          <h1 className="page-title">{campaign.name}</h1>
          <div className="flex-center gap-2 mt-3 flex-wrap">
            <TypologyChip typology={campaign.typology} />
            <RiskBadge level={campaign.threat_level} />
            <span
              className={`badge ${campaign.status === 'active' ? 'success' : campaign.status === 'closed' ? '' : 'warning'}`}
            >
              {CAMPAIGN_STATUS_LABELS[campaign.status] || campaign.status}
            </span>
            {signed ? (
              <span className="badge gold">
                <Icon name="checkCircle" size={11} />
                已簽署 · {campaign.analyst_signoff_by || '分析員'}
              </span>
            ) : (
              <span className="badge warning">
                <Icon name="alertCircle" size={11} />
                待簽署
              </span>
            )}
          </div>
        </div>
        <button
          type="button"
          className={`btn ${signed ? 'btn-ghost' : 'btn-gold'}`}
          onClick={() => setSignoffOpen(true)}
          disabled={signed}
        >
          <Icon name="checkCircle" size={15} />
          {signed ? '已完成簽署' : '分析員簽署'}
        </button>
      </div>

      {/* ------------------------------------------------------------ summary */}
      <div className="grid grid-4 mb-5">
        {[
          { label: '關聯實體', value: formatNumber(entities.length || (campaign.entity_ids || []).length), icon: 'network' },
          { label: '關聯 IOC', value: formatNumber(iocs.length || (campaign.ioc_ids || []).length), icon: 'hash' },
          { label: '誘餌會話', value: formatNumber(sessions.length || (campaign.session_ids || []).length), icon: 'chat' },
          { label: '詐騙者耗時', value: formatMinutes(campaign.time_burned_minutes), icon: 'clock' },
        ].map((s) => (
          <div className="stat-card" key={s.label}>
            <div className="stat-top">
              <div className="stat-label">{s.label}</div>
              <div className="stat-icon">
                <Icon name={s.icon} size={15} />
              </div>
            </div>
            <div className="stat-value">{s.value}</div>
          </div>
        ))}
      </div>

      {/* ------------------------------------------------- narrative sections */}
      <div className="grid grid-2 mb-5">
        <div className="dossier-section">
          <div className="dossier-title">
            <Icon name="fileText" size={14} />
            活動摘要
          </div>
          <div className="prose-block">{campaign.script_summary || '尚未撰寫摘要。'}</div>
        </div>

        <div className="dossier-section">
          <div className="dossier-title">
            <Icon name="layers" size={14} />
            話術與漏斗拓撲
          </div>
          <div className="prose-block">{campaign.funnel_topology || '尚未記錄漏斗拓撲。'}</div>
        </div>

        <div className="dossier-section">
          <div className="dossier-title">
            <Icon name="pin" size={14} />
            地理分佈
          </div>
          <div className="prose-block">{campaign.geography || '尚未記錄地理分佈。'}</div>
        </div>

        <div className="dossier-section">
          <div className="dossier-title">
            <Icon name="user" size={14} />
            受眾畫像
          </div>
          <div className="prose-block">{campaign.victim_profile || '尚未記錄受眾畫像。'}</div>
        </div>
      </div>

      {/* -------------------------------------------------------- linked data */}
      <div className="card mb-5">
        <div className="card-header">
          <div className="card-title">
            <Icon name="network" size={16} />
            關聯實體
          </div>
          <span className="card-subtitle">{entities.length} 個</span>
        </div>
        {entities.length === 0 ? (
          <div className="text-muted" style={{ fontSize: '0.8125rem' }}>
            此卷宗尚未連結任何實體。
          </div>
        ) : (
          <div className="table-wrap">
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>實體</th>
                    <th style={{ width: 140 }}>類型</th>
                    <th style={{ width: 110 }}>信心度</th>
                    <th style={{ width: 100 }}>威脅</th>
                    <th style={{ width: 160 }}>最後出現</th>
                  </tr>
                </thead>
                <tbody>
                  {entities.map((e) => (
                    <tr key={e.id}>
                      <td>
                        <div style={{ fontWeight: 600 }}>{e.label || e.value}</div>
                        <div className="mono text-muted">{e.value}</div>
                      </td>
                      <td>
                        <span className="chip">{ENTITY_TYPE_LABELS[e.type] || e.type}</span>
                      </td>
                      <td className="num">{formatPercent(e.confidence, 0)}</td>
                      <td>
                        <RiskBadge level={e.threat_level} size="sm" />
                      </td>
                      <td className="text-secondary" style={{ fontSize: '0.75rem' }}>
                        {formatDateTime(e.last_seen_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      <div className="card mb-5">
        <div className="card-header">
          <div className="card-title">
            <Icon name="hash" size={16} />
            關聯 IOC 與原文佐證
          </div>
          <span className="card-subtitle">{iocs.length} 個</span>
        </div>
        {iocs.length === 0 ? (
          <div className="text-muted" style={{ fontSize: '0.8125rem' }}>
            此卷宗尚未擷取任何 IOC。
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--sp-3)' }}>
            {iocs.map((ioc) => (
              <div
                key={ioc.id}
                style={{
                  background: 'var(--bg-secondary)',
                  border: '1px solid var(--border-subtle)',
                  borderRadius: 'var(--radius-md)',
                  padding: 'var(--sp-4)',
                }}
              >
                <div className="flex-between mb-3 flex-wrap gap-2">
                  <IOCBadge ioc={ioc} />
                  <div className="flex-center gap-2">
                    <span className="chip">
                      <Icon name="trendingUp" size={11} />
                      {formatPercent(ioc.confidence, 0)}
                    </span>
                    <span className={`badge ${ioc.status === 'verified' ? 'success' : 'info'}`}>
                      {ioc.status === 'verified' ? '已核實' : '已擷取'}
                    </span>
                  </div>
                </div>
                {ioc.evidence_span ? (
                  <div className="evidence-span">「{ioc.evidence_span}」</div>
                ) : (
                  <div className="text-muted" style={{ fontSize: '0.75rem' }}>
                    暫無原文佐證。
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="card mb-5">
        <div className="card-header">
          <div className="card-title">
            <Icon name="chat" size={16} />
            誘餌會話
          </div>
          <span className="card-subtitle">{sessions.length} 段</span>
        </div>
        {sessions.length === 0 ? (
          <div className="text-muted" style={{ fontSize: '0.8125rem' }}>
            此卷宗尚未連結任何會話。
          </div>
        ) : (
          <div className="table-wrap">
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>會話</th>
                    <th style={{ width: 120 }}>人設</th>
                    <th style={{ width: 110 }}>頻道</th>
                    <th style={{ width: 120 }}>風險</th>
                    <th style={{ width: 90 }}>IOC</th>
                    <th style={{ width: 110 }}>狀態</th>
                    <th style={{ width: 160 }}>最後訊息</th>
                  </tr>
                </thead>
                <tbody>
                  {sessions.map((s) => (
                    <tr key={s.id} className="clickable" onClick={() => navigate(`/sessions/${s.id}`)}>
                      <td className="mono">{s.id}</td>
                      <td>{s.persona_name || s.persona_id}</td>
                      <td>
                        <span className="chip">{CHANNEL_LABELS[s.channel] || s.channel}</span>
                      </td>
                      <td>
                        <RiskBadge level={s.risk_level} score={s.risk_score} size="sm" />
                      </td>
                      <td className="num">{s.iocs_found ?? 0}</td>
                      <td>
                        <span
                          className={`badge ${s.status === 'active' ? 'success' : s.status === 'killed' ? 'error' : ''}`}
                        >
                          {SESSION_STATUS_LABELS[s.status] || s.status}
                        </span>
                      </td>
                      <td className="text-secondary" style={{ fontSize: '0.75rem' }}>
                        {formatDateTime(s.last_message_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      <div className="card">
        <div className="card-header">
          <div className="card-title">
            <Icon name="fileText" size={16} />
            證據鏈片段
          </div>
          <span className="card-subtitle">{evidence.length} 條記錄</span>
        </div>
        {evidence.length === 0 ? (
          <div className="text-muted" style={{ fontSize: '0.8125rem' }}>
            暫無與此卷宗相關的證據記錄。
          </div>
        ) : (
          <div className="table-wrap">
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th style={{ width: 70 }}>序號</th>
                    <th>事件</th>
                    <th style={{ width: 150 }}>對象</th>
                    <th style={{ width: 170 }}>時間</th>
                    <th style={{ width: 190 }}>Hash</th>
                  </tr>
                </thead>
                <tbody>
                  {evidence.map((ev) => (
                    <tr key={ev.id}>
                      <td className="mono">#{ev.seq}</td>
                      <td>{ev.event_type}</td>
                      <td className="mono text-muted">
                        {ev.entity_ref_type}: {ev.entity_ref_id}
                      </td>
                      <td className="text-secondary" style={{ fontSize: '0.75rem' }}>
                        {formatDateTime(ev.created_at)}
                      </td>
                      <td>
                        <span className="inline-flex-center gap-2">
                          <span className="mono text-muted">
                            {String(ev.hash || '').slice(0, 12)}…
                          </span>
                          <CopyButton value={ev.hash} />
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      <Modal
        open={signoffOpen}
        title="分析員簽署"
        onClose={() => setSignoffOpen(false)}
        footer={
          <>
            <button type="button" className="btn btn-outline" onClick={() => setSignoffOpen(false)}>
              取消
            </button>
            <button type="button" className="btn btn-gold" onClick={signoff} disabled={signing}>
              <Icon name="checkCircle" size={15} />
              {signing ? '簽署中…' : '確認簽署'}
            </button>
          </>
        }
      >
        <p className="text-secondary" style={{ fontSize: '0.8125rem', lineHeight: 1.7 }}>
          簽署代表分析員已覆核此卷宗的實體關聯、IOC 佐證原文及誘餌時間成本，確認內容可作為向執法部門提交的證據基礎。
          簽署後會寫入證據鏈，且不可撤回。
        </p>
        <div>
          <label className="field-label" htmlFor="analyst-name">
            簽署分析員
          </label>
          <input
            id="analyst-name"
            className="input"
            placeholder="輸入姓名或警員編號"
            value={analyst}
            onChange={(e) => setAnalyst(e.target.value)}
          />
        </div>
      </Modal>
    </div>
  )
}
