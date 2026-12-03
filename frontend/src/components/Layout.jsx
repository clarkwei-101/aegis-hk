import { useCallback, useEffect, useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import Sidebar from './Sidebar.jsx'
import TopBar from './TopBar.jsx'
import Icon from './Icons.jsx'
import api, { subscribeConnection } from '../lib/api.js'

/**
 * Normalise the health payload. The contract defines
 * `{ status, llm: {...}, db, version }`; the inner `llm` shape is
 * read defensively so a backend detail change cannot blank the UI.
 */
function readHealth(payload) {
  if (!payload || typeof payload !== 'object') return null
  const llm = payload.llm && typeof payload.llm === 'object' ? payload.llm : {}
  const llmAvailable =
    llm.available !== undefined
      ? Boolean(llm.available)
      : llm.healthy !== undefined
        ? Boolean(llm.healthy)
        : Boolean(llm.status === 'ok' || llm.status === 'ready' || llm.model)
  return {
    status: payload.status || 'unknown',
    version: payload.version || null,
    db: payload.db || null,
    llmAvailable,
    llmModel: llm.model || llm.model_name || llm.name || null,
    llmBackend: llm.backend || llm.provider || llm.host || null,
    raw: payload,
  }
}

export default function Layout() {
  const location = useLocation()
  const [collapsed, setCollapsed] = useState(false)
  const [health, setHealth] = useState(null)
  const [online, setOnline] = useState(true)
  const [healthError, setHealthError] = useState(null)

  const checkHealth = useCallback(async () => {
    try {
      const payload = await api.get('/health', { retries: 1, timeout: 6000 })
      setHealth(readHealth(payload))
      setHealthError(null)
    } catch (err) {
      setHealth(null)
      setHealthError(err)
    }
  }, [])

  useEffect(() => {
    checkHealth()
    const id = setInterval(checkHealth, 10000)
    return () => clearInterval(id)
  }, [checkHealth])

  useEffect(() => subscribeConnection((s) => setOnline(s.online)), [])

  // Auto-collapse the rail on narrow viewports.
  useEffect(() => {
    const onResize = () => {
      if (window.innerWidth < 1100) setCollapsed(true)
    }
    onResize()
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])

  return (
    <div className={`app-shell${collapsed ? ' sidebar-collapsed' : ''}`}>
      <Sidebar
        collapsed={collapsed}
        onToggle={() => setCollapsed((c) => !c)}
        health={health}
      />
      <div className="app-main">
        <TopBar pathname={location.pathname} health={health} onRefresh={checkHealth} />
        <main className="page-content">
          {!online && healthError ? (
            <div className="banner error">
              <Icon name="alertTriangle" size={18} />
              <div>
                <div className="banner-title">後端未連線</div>
                <div>
                  無法連接 Aegis HK 後端 API（{api.baseUrl}）。
                  請確認後端服務已啟動，然後按右上角重新整理重試。
                  {healthError.message ? `（${healthError.message}）` : ''}
                </div>
              </div>
              <div className="banner-actions">
                <button type="button" className="btn btn-ghost btn-sm" onClick={checkHealth}>
                  <Icon name="refresh" size={14} />
                  重新連線
                </button>
              </div>
            </div>
          ) : null}
          <Outlet />
        </main>
      </div>
    </div>
  )
}
