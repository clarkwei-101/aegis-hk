import { useState } from 'react'
import Icon from './Icons.jsx'
import CopyButton from './CopyButton.jsx'
import {
  EVIDENCE_EVENT_LABELS,
  formatDateTime,
  shortHash,
} from '../lib/format.js'

const EVENT_ICON = {
  message_captured: 'chat',
  ioc_extracted: 'hash',
  ioc_verified: 'checkCircle',
  dossier_created: 'fileText',
  kill_switch: 'power',
}

/**
 * Hash-chain evidence viewer. Records are listed newest first (per the
 * contract) and each can be expanded to show payload and hash links.
 */
export default function EvidenceChainView({ records = [], verification = null, loading = false }) {
  const [openIds, setOpenIds] = useState({})

  const toggle = (id) =>
    setOpenIds((prev) => ({ ...prev, [id]: !prev[id] }))

  if (loading && records.length === 0) {
    return (
      <div className="loading-state">
        <span className="spinner" />
        <span>正在載入證據鏈…</span>
      </div>
    )
  }

  const valid = verification ? verification.valid === true : null

  return (
    <div>
      <div className={`chain-banner ${valid === true ? 'valid' : valid === false ? 'broken' : ''}`}>
        <div className="chain-icon">
          {valid === false ? (
            <Icon name="alertTriangle" size={22} />
          ) : (
            <Icon name="link" size={22} />
          )}
        </div>
        <div className="grow">
          <div className="chain-title">
            {valid === true
              ? '鏈條完整 / CHAIN VALID'
              : valid === false
                ? `鏈條破損 / BROKEN AT ${verification.broken_at || '未知位置'}`
                : '鏈條完整性 / CHAIN INTEGRITY'}
          </div>
          <div className="chain-desc">
            {valid === true
              ? `已核驗 ${verification.checked} 條記錄，每條的 hash 均正確承接上一條 previous_hash，未發現竄改痕跡。`
              : valid === false
                ? `核驗 ${verification.checked} 條記錄時發現鏈條斷裂於 ${verification.broken_at || '未知'}，請即時覆核證據來源。`
                : '尚未執行鏈條完整性核驗。'}
          </div>
        </div>
        {verification && verification.checked ? (
          <span className="badge info">{verification.checked} 條記錄</span>
        ) : null}
      </div>

      {records.length === 0 ? (
        <div className="empty-state">
          <div className="empty-icon">
            <Icon name="fileText" size={24} />
          </div>
          <div className="empty-title">證據鏈尚未建立</div>
          <div className="empty-desc">
            每當訊息被擷取、IOC 被提取或核實、卷宗建立或熔斷觸發時，系統會自動寫入一條哈希鏈記錄。
          </div>
        </div>
      ) : (
        records.map((rec) => {
          const open = !!openIds[rec.id]
          return (
            <div className="chain-record" key={rec.id}>
              <div
                className="chain-record-head"
                onClick={() => toggle(rec.id)}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault()
                    toggle(rec.id)
                  }
                }}
              >
                <span className="chain-seq">#{rec.seq}</span>
                <span
                  style={{
                    width: 26,
                    height: 26,
                    borderRadius: 8,
                    display: 'inline-grid',
                    placeItems: 'center',
                    background: 'rgba(99,102,241,0.12)',
                    color: 'var(--primary-light)',
                    flexShrink: 0,
                  }}
                >
                  <Icon name={EVENT_ICON[rec.event_type] || 'fileText'} size={14} />
                </span>
                <span className="grow">
                  <span style={{ fontSize: '0.8125rem', fontWeight: 600, display: 'block' }}>
                    {EVIDENCE_EVENT_LABELS[rec.event_type] || rec.event_type}
                  </span>
                  <span className="text-muted" style={{ fontSize: '0.6875rem' }}>
                    {rec.entity_ref_type ? `${rec.entity_ref_type} · ${rec.entity_ref_id || ''}` : ''} ·{' '}
                    {formatDateTime(rec.created_at)}
                  </span>
                </span>
                <span className="mono text-muted" style={{ fontSize: '0.625rem' }}>
                  {shortHash(rec.hash, 6)}
                </span>
                <Icon name={open ? 'chevronDown' : 'chevronRight'} size={15} style={{ color: 'var(--text-muted)' }} />
              </div>

              {open ? (
                <div className="chain-record-body">
                  <div className="hash-flow mb-4">
                    <span className="hash-box">
                      <span className="text-muted">previous_hash </span>
                      {shortHash(rec.previous_hash, 10)}
                    </span>
                    <Icon name="arrowRight" size={13} className="hash-arrow" />
                    <span className="hash-box" style={{ borderColor: 'rgba(212,175,55,0.45)', color: 'var(--gold-light)' }}>
                      <span className="text-muted">hash </span>
                      {shortHash(rec.hash, 10)}
                    </span>
                    <CopyButton value={rec.hash} label="複製 hash" />
                  </div>

                  {rec.payload && typeof rec.payload === 'object' && Object.keys(rec.payload).length > 0 ? (
                    <pre className="json-block">{JSON.stringify(rec.payload, null, 2)}</pre>
                  ) : (
                    <div className="text-muted" style={{ fontSize: '0.75rem' }}>
                      此記錄沒有附加 payload。
                    </div>
                  )}
                </div>
              ) : null}
            </div>
          )
        })
      )}
    </div>
  )
}
