import { Link } from 'react-router-dom'
import Icon from '../components/Icons.jsx'

export default function NotFound() {
  return (
    <div className="card" style={{ maxWidth: 620, margin: '10vh auto' }}>
      <div className="empty-state">
        <div className="empty-icon" style={{ width: 62, height: 62 }}>
          <Icon name="alertTriangle" size={28} />
        </div>
        <div className="empty-title" style={{ fontSize: '1.25rem' }}>
          找不到這個頁面
        </div>
        <div className="empty-desc">
          你所瀏覽的頁面不存在或已被移動。Aegis HK 情报控制台的所有功能都可由左側導覽進入。
        </div>
        <div className="flex gap-2 mt-4">
          <Link to="/" className="btn btn-primary btn-sm">
            <Icon name="grid" size={15} />
            返回儀表板
          </Link>
          <Link to="/chat" className="btn btn-outline btn-sm">
            <Icon name="chat" size={15} />
            前往即時對話
          </Link>
        </div>
      </div>
    </div>
  )
}
