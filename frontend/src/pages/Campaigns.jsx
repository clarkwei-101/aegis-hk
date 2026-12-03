import { useCallback, useState } from 'react'
import api from '../lib/api.js'
import { usePolling } from '../lib/usePolling.js'
import CampaignDossier from '../components/CampaignDossier.jsx'
import Icon from '../components/Icons.jsx'
import EmptyState from '../components/EmptyState.jsx'
import { useToast } from '../components/ToastProvider.jsx'
import { CAMPAIGN_STATUS_LABELS, TYPOLOGY_LABELS } from '../lib/format.js'

export default function Campaigns() {
  const toast = useToast()
  const [statusFilter, setStatusFilter] = useState('all')
  const [typologyFilter, setTypologyFilter] = useState('all')

  const loadCampaigns = useCallback(() => api.get('/campaigns'), [])
  const campaigns = usePolling(loadCampaigns, 20000, [])
  const list = campaigns.data || []

  const typologies = Array.from(new Set(list.map((c) => c.typology).filter(Boolean))).sort()

  const filtered = list.filter((c) => {
    if (statusFilter !== 'all' && c.status !== statusFilter) return false
    if (typologyFilter !== 'all' && c.typology !== typologyFilter) return false
    return true
  })

  const seed = async () => {
    try {
      const res = await api.post('/demo/seed', { reset: true })
      toast.push('示範資料已生成', `建立 ${res.campaigns} 個詐騙活動卷宗`, 'success')
      campaigns.refresh()
    } catch (err) {
      toast.push('無法生成示範資料', err.message, 'error')
    }
  }

  return (
    <div className="stagger">
      <div className="page-header">
        <div>
          <h1 className="page-title">詐騙活動卷宗</h1>
          <p className="page-subtitle">
            L3 聚合層：把同一詐騙者的多段誘餌對話、實體、IOC 與時間成本彙整成一份可簽署的情報卷宗。
          </p>
        </div>
        <div className="flex-center gap-2">
          <span className="chip">
            <Icon name="target" size={11} />
            {list.length} 個卷宗
          </span>
        </div>
      </div>

      {list.length > 0 ? (
        <div className="card mb-4">
          <div className="filter-row">
            <span className="field-label" style={{ marginBottom: 0 }}>
              狀態
            </span>
            <button
              type="button"
              className={`chip clickable${statusFilter === 'all' ? ' active' : ''}`}
              onClick={() => setStatusFilter('all')}
            >
              全部
            </button>
            {Object.keys(CAMPAIGN_STATUS_LABELS).map((s) => (
              <button
                type="button"
                key={s}
                className={`chip clickable${statusFilter === s ? ' active' : ''}`}
                onClick={() => setStatusFilter(s)}
              >
                {CAMPAIGN_STATUS_LABELS[s]}
              </button>
            ))}
            <span style={{ width: 20 }} />
            <span className="field-label" style={{ marginBottom: 0 }}>
              手法
            </span>
            <button
              type="button"
              className={`chip clickable${typologyFilter === 'all' ? ' active' : ''}`}
              onClick={() => setTypologyFilter('all')}
            >
              全部
            </button>
            {typologies.map((t) => (
              <button
                type="button"
                key={t}
                className={`chip clickable${typologyFilter === t ? ' active' : ''}`}
                onClick={() => setTypologyFilter(t)}
              >
                {TYPOLOGY_LABELS[t] || t}
              </button>
            ))}
          </div>
        </div>
      ) : null}

      {campaigns.loading && list.length === 0 ? (
        <div className="loading-state">
          <span className="spinner" />
          <span>正在載入詐騙活動卷宗…</span>
        </div>
      ) : null}

      {!campaigns.loading && list.length === 0 ? (
        <div className="card">
          <EmptyState
            icon="target"
            title="尚未建立任何詐騙活動卷宗"
            description="當系統偵測到同一批實體或 IOC 反覆出現時，會自動建立 L3 活動卷宗。你亦可先產生示範資料查看完整卷宗結構。"
            actionLabel="一鍵演示"
            onAction={seed}
          />
        </div>
      ) : null}

      {list.length > 0 && filtered.length === 0 ? (
        <div className="card">
          <EmptyState
            icon="filter"
            title="沒有符合篩選條件的卷宗"
            description="請調整狀態或手法篩選條件。"
          />
        </div>
      ) : null}

      {filtered.length > 0 ? (
        <div className="grid grid-2 stagger">
          {filtered.map((c) => (
            <CampaignDossier campaign={c} key={c.id} />
          ))}
        </div>
      ) : null}
    </div>
  )
}
