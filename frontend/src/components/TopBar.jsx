import { useEffect, useState } from 'react'
import Icon from './Icons.jsx'

const PAGE_META = {
  '/': { title: '儀表板', crumb: '總覽 / 儀表板' },
  '/chat': { title: '即時對話', crumb: '誘餌運作 / 即時對話' },
  '/sessions': { title: '誘餌會話', crumb: '誘餌運作 / 會話' },
  '/intel': { title: '實體關聯圖譜', crumb: '情報 / 實體圖譜' },
  '/campaigns': { title: '詐騙活動', crumb: '情報 / 活動' },
  '/iocs': { title: 'IOC 保管庫', crumb: '情報 / IOC 保管庫' },
  '/evidence': { title: '證據鏈', crumb: '存證 / 哈希鏈' },
  '/settings': { title: '系統設定', crumb: '存證 / 系統設定' },
}

function useClock() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000)
    return () => clearInterval(id)
  }, [])
  return now
}

export default function TopBar({ pathname, health, onRefresh }) {
  const now = useClock()
  const meta = PAGE_META[pathname] || { title: '情報控制台', crumb: 'Aegis HK' }
  const healthy = health && health.status === 'ok'

  return (
    <header className="topbar">
      <div className="topbar-left">
        <div className="topbar-heading">
          <div className="topbar-crumb">{meta.crumb}</div>
          <div className="topbar-title">{meta.title}</div>
        </div>
      </div>
      <div className="topbar-right">
        <span className="clock">
          {now.toLocaleTimeString('zh-HK', { hour12: false })} HKT
        </span>
        <span className={`pill ${healthy ? 'ok' : 'down'}`}>
          <span className={`health-dot ${healthy ? 'ok' : 'down'}`} />
          {healthy ? '系統運作中' : '後端未連線'}
        </span>
        {health && health.llmAvailable ? (
          <span className="pill ok" title={`LLM: ${health.llmModel || 'local'}`}>
            <Icon name="zap" size={12} />
            LLM 就緒
          </span>
        ) : (
          <span className="pill warn">
            <Icon name="zap" size={12} />
            LLM 降級
          </span>
        )}
        <button
          type="button"
          className="copy-btn"
          onClick={onRefresh}
          title="重新檢查後端狀態"
          aria-label="重新整理"
        >
          <Icon name="refresh" size={16} />
        </button>
      </div>
    </header>
  )
}
