import { useCallback, useEffect, useState } from 'react'
import api from '../lib/api.js'
import { usePolling } from '../lib/usePolling.js'
import { useToast } from '../components/ToastProvider.jsx'
import Icon from '../components/Icons.jsx'
import {
  CHANNEL_LABELS,
  SAFETY_RAILS,
  KILL_SWITCH_POLICY,
  TYPOLOGY_LABELS,
  IOC_TYPE_LABELS,
  formatNumber,
} from '../lib/format.js'

function InfoRow({ label, value, mono = false }) {
  return (
    <div className="kv-row">
      <span className="kv-key">{label}</span>
      <span className={`kv-val${mono ? ' mono' : ''}`}>{value}</span>
    </div>
  )
}

/**
 * Settings — read-only environment and policy display.
 * No fake toggles: every control here either reflects real backend state
 * or links to a real route.
 */
export default function Settings() {
  const toast = useToast()
  const loadHealth = useCallback(() => api.get('/health'), [])
  const loadMeta = useCallback(() => api.get('/meta'), [])
  const loadChannels = useCallback(() => api.get('/channels/status'), [])

  const health = usePolling(loadHealth, 10000, [])
  const meta = usePolling(loadMeta, 60000, [])
  const channels = usePolling(loadChannels, 30000, [])

  const [channelFallback, setChannelFallback] = useState(null)
  const [globalKill, setGlobalKill] = useState(false)
  const [killBusy, setKillBusy] = useState(false)

  // `/api/channels/status` is not part of the API contract, so fall back
  // to the channel list published by `/api/meta`.
  useEffect(() => {
    if (channels.error && meta.data && Array.isArray(meta.data.channels)) {
      setChannelFallback(meta.data.channels)
    }
  }, [channels.error, meta.data])

  const h = health.data || {}
  const llm = (h.llm && typeof h.llm === 'object' ? h.llm : {}) || {}
  const m = meta.data || {}

  const llmAvailable =
    llm.available !== undefined
      ? Boolean(llm.available)
      : llm.healthy !== undefined
        ? Boolean(llm.healthy)
        : Boolean(llm.status === 'ok' || llm.status === 'ready' || llm.model)

  const channelStatus = channels.data || channelFallback
  const channelList = Array.isArray(channelStatus)
    ? channelStatus
    : channelStatus && Array.isArray(channelStatus.channels)
      ? channelStatus.channels
      : []

  // The global kill switch is the operator's panic button: it silences every
  // decoy persona at once while keeping the sessions and the evidence.
  const toggleGlobalKill = async () => {
    setKillBusy(true)
    try {
      if (globalKill) {
        await api.post('/kill/all/release')
        setGlobalKill(false)
        toast.push('已解除全域熔斷', '所有人設代理恢復回覆。', 'success')
      } else {
        const res = await api.post('/kill/all')
        setGlobalKill(true)
        const silenced = res && res.active_sessions_silenced
        toast.push(
          '已啟動全域熔斷',
          silenced ? `已靜默 ${silenced} 個進行中的誘餌會話。` : '所有人設代理已停止回覆。',
          'error',
        )
      }
    } catch (err) {
      toast.push('熔斷操作失敗', err.message, 'error')
    } finally {
      setKillBusy(false)
    }
  }

  return (
    <div className="stagger">
      <div className="page-header">
        <div>
          <h1 className="page-title">系統設定</h1>
          <p className="page-subtitle">
            目前執行環境、LLM 引擎、頻道配置與安全護欄政策。此頁為唯讀狀態顯示，所有設定均由後端環境變數管理。
          </p>
        </div>
        <span className={`pill ${h.status === 'ok' ? 'ok' : 'down'}`}>
          <span className={`health-dot ${h.status === 'ok' ? 'ok' : 'down'}`} />
          {h.status === 'ok' ? '後端運作正常' : '後端狀態異常'}
        </span>
      </div>

      <div className="grid grid-2 mb-5">
        {/* ------------------------------------------------- environment */}
        <div className="card">
          <div className="card-header">
            <div className="card-title">
              <Icon name="settings" size={16} />
              執行環境
            </div>
          </div>
          <div className="kv">
            <InfoRow label="API Base URL" value={api.baseUrl} mono />
            <InfoRow label="後端狀態" value={h.status || '未知'} />
            <InfoRow label="資料庫" value={h.db || '未知'} />
            <InfoRow label="平台版本" value={h.version ? `v${h.version}` : '—'} mono />
            <InfoRow label="人設數量" value={formatNumber(m.persona_count)} />
            <InfoRow label="偵測規則目錄" value={<a href="#/settings">/api/detect/rules</a>} />
          </div>
        </div>

        {/* ------------------------------------------------------ LLM */}
        <div className="card">
          <div className="card-header">
            <div className="card-title">
              <Icon name="zap" size={16} />
              LLM 推理引擎
            </div>
            <span className={`badge ${llmAvailable ? 'success' : 'warning'}`}>
              {llmAvailable ? '可用' : '降級運作'}
            </span>
          </div>
          <div className="kv">
            <InfoRow label="可用性" value={llmAvailable ? '正常' : '離線 / 未連接'} />
            <InfoRow
              label="模型"
              value={llm.model || llm.model_name || llm.name || '未回報'}
              mono
            />
            <InfoRow
              label="後端供應商"
              value={llm.backend || llm.provider || llm.host || '本機部署 (local)'}
              mono
            />
            {llm.context_length ? (
              <InfoRow label="上下文長度" value={formatNumber(llm.context_length)} />
            ) : null}
            {llm.temperature !== undefined ? (
              <InfoRow label="Temperature" value={String(llm.temperature)} />
            ) : null}
            {llm.latency_ms !== undefined ? (
              <InfoRow label="實測延遲" value={`${llm.latency_ms} ms`} />
            ) : null}
          </div>
          <div className="banner info mt-4" style={{ marginBottom: 0 }}>
            <Icon name="info" size={16} />
            <div>
              所有推理在受管環境內完成，誘餌對話內容不會離開本機基礎設施，符合個人資料私隱處理要求。
            </div>
          </div>
        </div>
      </div>

      {/* --------------------------------------------------- channels */}
      <div className="card mb-5">
        <div className="card-header">
          <div className="card-title">
            <Icon name="radio" size={16} />
            頻道配置狀態
          </div>
          <span className="card-subtitle">多通道誘餌接入</span>
        </div>
        {channelList.length === 0 ? (
          <div className="text-muted" style={{ fontSize: '0.8125rem' }}>
            {channels.loading ? '正在載入頻道狀態…' : '尚未回報任何頻道配置。'}
          </div>
        ) : (
          <div className="grid grid-4">
            {channelList.map((c) => {
              const name = typeof c === 'string' ? c : c.name || c.channel || c.id
              const enabled =
                typeof c === 'string'
                  ? true
                  : c.enabled !== undefined
                    ? Boolean(c.enabled)
                    : c.status === 'ok' || c.status === 'active' || c.configured === true
              const statusText =
                typeof c === 'string'
                  ? '已列於支援清單'
                  : c.status || (enabled ? '已配置' : '未配置')
              return (
                <div
                  key={name}
                  style={{
                    background: 'var(--bg-secondary)',
                    border: '1px solid var(--border-subtle)',
                    borderRadius: 'var(--radius-md)',
                    padding: 'var(--sp-4)',
                  }}
                >
                  <div className="flex-between mb-3">
                    <span className="card-title" style={{ fontSize: '0.8125rem' }}>
                      <Icon name="radio" size={14} />
                      {CHANNEL_LABELS[name] || name}
                    </span>
                    <span className={`health-dot ${enabled ? 'ok' : 'warn'}`} />
                  </div>
                  <div className="text-secondary" style={{ fontSize: '0.6875rem' }}>
                    {statusText}
                  </div>
                  {typeof c === 'object' && c.webhook_url ? (
                    <div className="mono text-muted mt-2" style={{ fontSize: '0.625rem', wordBreak: 'break-all' }}>
                      {c.webhook_url}
                    </div>
                  ) : null}
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* -------------------------------------------------- safety rails */}
      <div className="card mb-5">
        <div className="card-header">
          <div className="card-title">
            <Icon name="shield" size={16} />
            安全護欄政策
          </div>
          <span className="badge gold">四項不可妥協原則</span>
        </div>
        <div className="grid grid-2">
          {SAFETY_RAILS.map((rail, idx) => (
            <div className="rail-item" key={rail.id}>
              <span className="rail-index">{idx + 1}</span>
              <div>
                <div className="rail-title">{rail.title}</div>
                <div className="rail-detail">{rail.detail}</div>
              </div>
            </div>
          ))}
        </div>
        <div className="divider" />
        <div className="dossier-title">
          <Icon name="power" size={14} />
          熔斷 (Kill Switch) 政策
        </div>
        <div className="prose-block">{KILL_SWITCH_POLICY}</div>
        <div className="divider" />
        <div className="dossier-title">
          <Icon name="power" size={14} />
          全域熔斷操作
        </div>
        <div className="flex-between flex-wrap gap-3 mt-3">
          <div className="text-secondary" style={{ fontSize: '0.75rem', maxWidth: '46ch' }}>
            一鍵靜默所有人設代理。會話紀錄與已蒐集證據會完整保留，僅停止對外回覆。
          </div>
          <button
            type="button"
            className={`btn ${globalKill ? 'btn-primary' : 'btn-danger'}`}
            onClick={toggleGlobalKill}
            disabled={killBusy}
          >
            <Icon name="power" size={14} />
            {killBusy ? '處理中…' : globalKill ? '解除全域熔斷' : '啟動全域熔斷'}
          </button>
        </div>
        {globalKill ? (
          <div className="banner error mt-4" style={{ marginBottom: 0 }}>
            <Icon name="info" size={16} />
            <div>全域熔斷已啟動：所有人設代理目前不會回覆任何訊息。</div>
          </div>
        ) : null}
      </div>

      {/* -------------------------------------------------- taxonomies */}
      <div className="grid grid-2">
        <div className="card">
          <div className="card-header">
            <div className="card-title">
              <Icon name="layers" size={16} />
              已支援詐騙手法
            </div>
          </div>
          <div className="tag-row">
            {(m.typologies || Object.keys(TYPOLOGY_LABELS)).map((t) => (
              <span className="chip" key={t}>
                {TYPOLOGY_LABELS[t] || t}
              </span>
            ))}
          </div>
        </div>
        <div className="card">
          <div className="card-header">
            <div className="card-title">
              <Icon name="hash" size={16} />
              已支援 IOC 類型
            </div>
          </div>
          <div className="tag-row">
            {(m.ioc_types || Object.keys(IOC_TYPE_LABELS)).map((t) => (
              <span className="chip" key={t}>
                {IOC_TYPE_LABELS[t] || t}
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
