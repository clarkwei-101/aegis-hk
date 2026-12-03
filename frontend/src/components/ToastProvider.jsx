import { createContext, useCallback, useContext, useMemo, useState } from 'react'
import Icon from './Icons.jsx'

const ToastContext = createContext(null)

export function useToast() {
  const ctx = useContext(ToastContext)
  if (!ctx) throw new Error('useToast must be used inside <ToastProvider>')
  return ctx
}

const TONE_ICON = {
  success: 'checkCircle',
  error: 'alertCircle',
  warning: 'alertTriangle',
  info: 'info',
}

/**
 * Lightweight toast host. Every toast auto-dismisses.
 */
export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])

  const dismiss = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id))
  }, [])

  const push = useCallback(
    (title, description = '', tone = 'info') => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
      setToasts((prev) => [...prev.slice(-4), { id, title, description, tone }])
      setTimeout(() => dismiss(id), tone === 'error' ? 7000 : 4200)
      return id
    },
    [dismiss],
  )

  const value = useMemo(() => ({ push, dismiss }), [push, dismiss])

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="toast-host">
        {toasts.map((t) => (
          <div className={`toast ${t.tone}`} key={t.id} role="status">
            <span className="toast-icon">
              <Icon name={TONE_ICON[t.tone] || 'info'} size={17} />
            </span>
            <div className="grow">
              <div className="toast-title">{t.title}</div>
              {t.description ? <div className="toast-desc">{t.description}</div> : null}
            </div>
            <button type="button" className="copy-btn" onClick={() => dismiss(t.id)} aria-label="關閉通知">
              <Icon name="x" size={14} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}

export default ToastProvider
