import { useCallback } from 'react'
import api from '../lib/api.js'
import { usePolling } from '../lib/usePolling.js'
import EvidenceChainView from '../components/EvidenceChainView.jsx'
import Icon from '../components/Icons.jsx'

export default function Evidence() {
  const loadRecords = useCallback(() => api.get('/evidence'), [])
  const loadVerify = useCallback(() => api.get('/evidence/verify'), [])

  const records = usePolling(loadRecords, 15000, [])
  const verification = usePolling(loadVerify, 30000, [])

  const list = records.data || []

  return (
    <div className="stagger">
      <div className="page-header">
        <div>
          <h1 className="page-title">證據鏈</h1>
          <p className="page-subtitle">
            全部關鍵事件以 SHA-256 哈希鏈式串接，任何一條記錄被竄改都會導致後續鏈條斷裂，可作為呈堂佐證。
          </p>
        </div>
        <div className="flex-center gap-2">
          <span className="chip">
            <Icon name="fileText" size={11} />
            {list.length} 條記錄
          </span>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() => {
              records.refresh()
              verification.refresh()
            }}
          >
            <Icon name="refresh" size={14} />
            重新核驗
          </button>
        </div>
      </div>

      {verification.error ? (
        <div className="banner error mb-4">
          <Icon name="alertTriangle" size={18} />
          <div>
            <div className="banner-title">無法執行鏈條核驗</div>
            <div>{verification.error.message}</div>
          </div>
        </div>
      ) : null}

      <EvidenceChainView
        records={list}
        verification={verification.data}
        loading={records.loading}
      />
    </div>
  )
}
