import { NavLink } from 'react-router-dom'
import Icon from './Icons.jsx'

const NAV_SECTIONS = [
  {
    label: '總覽',
    items: [{ to: '/', label: '儀表板', icon: 'grid', end: true }],
  },
  {
    label: '誘餌運作',
    items: [
      { to: '/chat', label: '即時對話', icon: 'chat' },
      { to: '/sessions', label: '誘餌會話', icon: 'list' },
    ],
  },
  {
    label: '情報',
    items: [
      { to: '/intel', label: '實體關聯圖譜', icon: 'network' },
      { to: '/campaigns', label: '詐騙活動', icon: 'target' },
      { to: '/iocs', label: 'IOC 保管庫', icon: 'vault' },
    ],
  },
  {
    label: '存證',
    items: [
      { to: '/evidence', label: '證據鏈', icon: 'fileText' },
      { to: '/settings', label: '系統設定', icon: 'settings' },
    ],
  },
]

export default function Sidebar({ collapsed, onToggle, health }) {
  const healthy = health && health.status === 'ok'

  return (
    <aside className={`sidebar${collapsed ? ' collapsed' : ''}`}>
      <div className="sidebar-brand">
        <div className="brand-mark">
          <Icon name="shield" size={19} strokeWidth={2.2} />
        </div>
        <div className="brand-text">
          <div className="brand-name">Aegis HK</div>
          <div className="brand-tag">Scam-Baiting Intel</div>
        </div>
      </div>

      <nav className="sidebar-nav">
        {NAV_SECTIONS.map((section) => (
          <div key={section.label}>
            <div className="nav-section-label">{section.label}</div>
            {section.items.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}
                title={item.label}
              >
                <Icon name={item.icon} size={17} />
                <span className="nav-item-label">{item.label}</span>
              </NavLink>
            ))}
          </div>
        ))}
      </nav>

      <div className="sidebar-footer">
        <div className="health-block">
          <div className="health-row">
            <span className="inline-flex-center gap-2">
              <span className={`health-dot ${healthy ? 'ok' : 'down'}`} />
              後端連線
            </span>
            <span style={{ color: healthy ? 'var(--success)' : 'var(--error)' }}>
              {healthy ? '正常' : '中斷'}
            </span>
          </div>
          <div className="health-row">
            <span>LLM 引擎</span>
            <span
              style={{
                color: health && health.llmAvailable ? 'var(--success)' : 'var(--warning)',
              }}
            >
              {health && health.llmAvailable ? '可用' : '離線'}
            </span>
          </div>
          {health && health.version ? (
            <div className="health-row">
              <span>版本</span>
              <span>v{health.version}</span>
            </div>
          ) : null}
        </div>
        <button type="button" className="sidebar-collapse-btn" onClick={onToggle}>
          <Icon name="chevronLeft" size={15} />
          <span className="nav-item-label">收合選單</span>
        </button>
      </div>
    </aside>
  )
}
