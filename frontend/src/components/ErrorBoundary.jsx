import React from 'react'
import Icon from './Icons.jsx'

/**
 * Top-level error boundary. A page-level crash shows a recoverable panel
 * instead of a blank screen.
 */
export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { error: null }
  }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error, info) {
    // eslint-disable-next-line no-console
    console.error('Aegis HK render error:', error, info)
  }

  render() {
    const { error } = this.state
    if (!error) return this.props.children

    return (
      <div className="card" style={{ maxWidth: 620, margin: '8vh auto' }}>
        <div className="empty-state">
          <div className="empty-icon" style={{ width: 62, height: 62, color: 'var(--error)' }}>
            <Icon name="alertTriangle" size={28} />
          </div>
          <div className="empty-title" style={{ fontSize: '1.15rem' }}>
            頁面發生錯誤
          </div>
          <div className="empty-desc">
            這個視圖在渲染時發生未預期的錯誤。你可以重新載入頁面，或返回儀表板繼續操作。
          </div>
          <div className="mono text-muted mt-3" style={{ fontSize: '0.6875rem', wordBreak: 'break-all' }}>
            {String(error && error.message ? error.message : error)}
          </div>
          <div className="flex gap-2 mt-4">
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => window.location.reload()}
            >
              <Icon name="refresh" size={15} />
              重新載入
            </button>
            <a href="/" className="btn btn-outline btn-sm">
              <Icon name="grid" size={15} />
              返回儀表板
            </a>
          </div>
        </div>
      </div>
    )
  }
}
