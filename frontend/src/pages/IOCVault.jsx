import { useCallback, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import api from '../lib/api.js'
import { usePolling } from '../lib/usePolling.js'
import IOCTable from '../components/IOCTable.jsx'
import Modal from '../components/Modal.jsx'
import Icon from '../components/Icons.jsx'
import EmptyState from '../components/EmptyState.jsx'
import { useToast } from '../components/ToastProvider.jsx'
import { VERIFY_SOURCE_LABELS } from '../lib/format.js'

const SOURCES = ['url_reputation', 'operator_confirmation', 'bank_confirmation', 'exchange_confirmation']

export default function IOCVault() {
  const toast = useToast()
  const navigate = useNavigate()
  const [target, setTarget] = useState(null)
  const [source, setSource] = useState('url_reputation')
  const [verifying, setVerifying] = useState(false)

  const load = useCallback(() => api.get('/iocs'), [])
  const iocs = usePolling(load, 20000, [])
  const list = iocs.data || []

  const counts = list.reduce(
    (acc, i) => {
      acc.total += 1
      if (i.status === 'verified') acc.verified += 1
      if (i.status === 'captured') acc.captured += 1
      return acc
    },
    { total: 0, verified: 0, captured: 0 },
  )

  const verify = async () => {
    if (!target) return
    setVerifying(true)
    try {
      const res = await api.post(`/iocs/${target.id}/verify`, { source })
      if (res.promoted) {
        toast.push(
          'IOC 已提升至已核實',
          `${target.value} 已通過 ${VERIFY_SOURCE_LABELS[source] || source} 核實。`,
          'success',
        )
      } else {
        toast.push(
          '核實來源已記錄',
          '尚需更多獨立來源才能將此 IOC 提升為已核實狀態（三來源規則）。',
          'info',
        )
      }
      setTarget(null)
      iocs.refresh()
    } catch (err) {
      toast.push('核實失敗', err.message, 'error')
    } finally {
      setVerifying(false)
    }
  }

  const seed = async () => {
    try {
      const res = await api.post('/demo/seed', { reset: true })
      toast.push('示範資料已生成', `建立 ${res.iocs} 個 IOC`, 'success')
      iocs.refresh()
    } catch (err) {
      toast.push('無法生成示範資料', err.message, 'error')
    }
  }

  return (
    <div className="stagger">
      <div className="page-header">
        <div>
          <h1 className="page-title">IOC 保管庫</h1>
          <p className="page-subtitle">
            所有從誘餌對話中提取的指標集中儲存，並以多來源交叉核實，確保提交予執法部門的資料可信。
          </p>
        </div>
        <div className="flex-center gap-2">
          <span className="chip">
            <Icon name="hash" size={11} />
            {counts.total} 個
          </span>
          <span className="badge success">
            <Icon name="checkCircle" size={11} />
            {counts.verified} 已核實
          </span>
          <span className="badge info">
            <Icon name="clock" size={11} />
            {counts.captured} 待核實
          </span>
        </div>
      </div>

      <div className="banner info mb-4">
        <Icon name="info" size={18} />
        <div>
          <div className="banner-title">三來源核實規則</div>
          <div>
            任何 IOC 必須累積 <b>2 個以上互相獨立的核實來源</b>（URL 信譽、營運商確認、銀行確認或交易所確認），
            方可由「已擷取」提升為「已核實」，並在表格中以金色邊框標示。
          </div>
        </div>
      </div>

      <IOCTable
        iocs={list}
        loading={iocs.loading}
        onVerify={(ioc) => {
          setTarget(ioc)
          setSource('url_reputation')
        }}
        onOpenCampaign={(cid) => navigate(`/campaigns/${cid}`)}
        emptyNode={
          iocs.loading ? null : (
            <div className="card">
              <EmptyState
                icon="vault"
                title="保管庫尚未有任何 IOC"
                description="當誘餌對話中出現收款帳戶、加密錢包、域名、電話或電郵時，系統會自動提取並存入此處。"
                actionLabel="一鍵演示"
                onAction={seed}
              />
            </div>
          )
        }
      />

      <Modal
        open={!!target}
        title="核實 IOC"
        onClose={() => setTarget(null)}
        footer={
          <>
            <button type="button" className="btn btn-outline" onClick={() => setTarget(null)}>
              取消
            </button>
            <button type="button" className="btn btn-primary" onClick={verify} disabled={verifying}>
              <Icon name="checkCircle" size={15} />
              {verifying ? '提交中…' : '提交核實'}
            </button>
          </>
        }
      >
        {target ? (
          <>
            <div>
              <div className="field-label">待核實指標</div>
              <div className="mono" style={{ fontSize: '0.8125rem', wordBreak: 'break-all' }}>
                {target.value}
              </div>
            </div>
            <div>
              <div className="field-label">選擇核實來源</div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--sp-2)' }}>
                {SOURCES.map((s) => (
                  <label
                    key={s}
                    className={`radio-option${source === s ? ' selected' : ''}`}
                  >
                    <input
                      type="radio"
                      name="verify-source"
                      value={s}
                      checked={source === s}
                      onChange={() => setSource(s)}
                    />
                    <span>
                      <span style={{ fontSize: '0.8125rem', fontWeight: 600, display: 'block' }}>
                        {VERIFY_SOURCE_LABELS[s] || s}
                      </span>
                      <span className="mono text-muted" style={{ fontSize: '0.6875rem' }}>
                        {s}
                      </span>
                    </span>
                  </label>
                ))}
              </div>
            </div>
            <div className="banner warn" style={{ marginBottom: 0 }}>
              <Icon name="alertTriangle" size={16} />
              <div>單一來源不足以將此 IOC 提升至「已核實」；系統會累計來源直至滿足三來源規則。</div>
            </div>
          </>
        ) : null}
      </Modal>
    </div>
  )
}
