import { useCallback, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import api from '../lib/api.js'
import { usePolling } from '../lib/usePolling.js'
import EntityGraph from '../components/EntityGraph.jsx'
import Icon from '../components/Icons.jsx'
import EmptyState from '../components/EmptyState.jsx'
import { useToast } from '../components/ToastProvider.jsx'
import { ENTITY_TYPE_LABELS, formatDateTime, formatPercent } from '../lib/format.js'
import { ENTITY_TYPE_COLORS } from '../components/EntityGraph.jsx'

const RISK_OPTIONS = [
  { value: 'all', label: '全部威脅' },
  { value: 'high', label: '高威脅' },
  { value: 'medium', label: '中威脅' },
  { value: 'low', label: '低威脅' },
]

const GROUP_LABELS = {
  entity: '實體',
  ioc: 'IOC 指標',
  campaign: '詐騙活動',
  session: '誘餌會話',
}

export default function Intelligence() {
  const toast = useToast()
  const navigate = useNavigate()
  const [typeFilter, setTypeFilter] = useState('all')
  const [riskFilter, setRiskFilter] = useState('all')
  const [selected, setSelected] = useState(null)

  const loadGraph = useCallback(() => api.get('/entities/graph'), [])
  const loadEntities = useCallback(() => api.get('/entities'), [])

  const graph = usePolling(loadGraph, 20000, [])
  const entities = usePolling(loadEntities, 30000, [])

  const nodeTypes = useMemo(() => {
    const groups = new Set()
    const types = new Set()
    const nodes = (graph.data && graph.data.nodes) || []
    nodes.forEach((n) => {
      if (!n) return
      if (n.group) groups.add(n.group)
      if (n.group === 'entity' && n.type) types.add(n.type)
    })
    return {
      groups: Array.from(groups).sort(),
      types: Array.from(types).sort(),
    }
  }, [graph.data])

  const entityList = entities.data || []
  const graphNodes = (graph.data && graph.data.nodes) || []
  const graphEdges = (graph.data && graph.data.edges) || []

  const linkedIocs = useMemo(() => {
    if (!selected) return []
    const entity = entityList.find((e) => e.id === selected.id)
    if (entity && Array.isArray(entity.ioc_ids)) return entity.ioc_ids
    return []
  }, [selected, entityList])

  const selectedEntity = useMemo(
    () => entityList.find((e) => e.id === (selected && selected.id)) || selected,
    [entityList, selected],
  )

  const seed = async () => {
    try {
      const res = await api.post('/demo/seed', { reset: true })
      toast.push('示範資料已生成', `建立 ${res.entities} 個實體與 ${res.iocs} 個 IOC`, 'success')
      graph.refresh()
      entities.refresh()
    } catch (err) {
      toast.push('無法生成示範資料', err.message, 'error')
    }
  }

  return (
    <div className="stagger">
      <div className="page-header">
        <div>
          <h1 className="page-title">實體關聯圖譜</h1>
          <p className="page-subtitle">
            以力導向佈局呈現詐騙者使用的實體基礎設施：收款帳戶、錢包、域名、電話與應用程式之間的關聯。
          </p>
        </div>
        <div className="flex-center gap-2">
          <span className="chip">
            <Icon name="network" size={11} />
            {graphNodes.length} 個節點
          </span>
          <span className="chip">
            <Icon name="link" size={11} />
            {graphEdges.length} 條關聯
          </span>
        </div>
      </div>

      <div className="card mb-4">
        <div className="filter-row">
          <span className="field-label" style={{ marginBottom: 0 }}>
            節點類別
          </span>
          <button
            type="button"
            className={`chip clickable${typeFilter === 'all' ? ' active' : ''}`}
            onClick={() => setTypeFilter('all')}
          >
            全部
          </button>
          {nodeTypes.groups.map((g) => (
            <button
              type="button"
              key={g}
              className={`chip clickable${typeFilter === g ? ' active' : ''}`}
              onClick={() => setTypeFilter(g)}
            >
              {GROUP_LABELS[g] || g}
            </button>
          ))}
          <span style={{ width: 20 }} />
          <span className="field-label" style={{ marginBottom: 0 }}>
            實體類型
          </span>
          {nodeTypes.types.map((t) => (
            <button
              type="button"
              key={t}
              className={`chip clickable${typeFilter === t ? ' active' : ''}`}
              onClick={() => setTypeFilter(t)}
              style={
                typeFilter === t && ENTITY_TYPE_COLORS[t]
                  ? { borderColor: ENTITY_TYPE_COLORS[t], color: '#fff' }
                  : undefined
              }
            >
              {ENTITY_TYPE_LABELS[t] || t}
            </button>
          ))}
          <span style={{ width: 20 }} />
          <span className="field-label" style={{ marginBottom: 0 }}>
            威脅等級
          </span>
          {RISK_OPTIONS.map((r) => (
            <button
              type="button"
              key={r.value}
              className={`chip clickable${riskFilter === r.value ? ' active' : ''}`}
              onClick={() => setRiskFilter(r.value)}
            >
              {r.label}
            </button>
          ))}
        </div>
      </div>

      <div className="graph-layout">
        <div className="graph-canvas">
          {graph.loading && graphNodes.length === 0 ? (
            <div className="loading-state" style={{ minHeight: 480 }}>
              <span className="spinner" />
              <span>正在計算圖譜佈局…</span>
            </div>
          ) : (
            <EntityGraph
              graph={graph.data}
              onSelect={setSelected}
              selectedId={selected ? selected.id : null}
              typeFilter={typeFilter}
              riskFilter={riskFilter}
            />
          )}
        </div>

        <aside className="detail-panel">
          {selected ? (
            <>
              <div className="card-header">
                <div className="card-title">
                  <Icon
                    name={
                      selected.type === 'campaign'
                        ? 'target'
                        : selected.type === 'session'
                          ? 'chat'
                          : 'hash'
                    }
                    size={16}
                  />
                  {ENTITY_TYPE_LABELS[selected.type] || selected.type}
                </div>
                <button
                  type="button"
                  className="copy-btn"
                  onClick={() => setSelected(null)}
                  aria-label="關閉詳情"
                >
                  <Icon name="x" size={15} />
                </button>
              </div>

              <div style={{ fontSize: '0.9375rem', fontWeight: 600, marginBottom: 4, wordBreak: 'break-all' }}>
                {selected.value || selected.label}
              </div>
              {selected.label && selected.value ? (
                <div className="text-secondary mb-4" style={{ fontSize: '0.75rem' }}>
                  {selected.label}
                </div>
              ) : null}

              <div className="kv">
                <div className="kv-row">
                  <span className="kv-key">節點 ID</span>
                  <span className="kv-val mono">{selected.id}</span>
                </div>
                <div className="kv-row">
                  <span className="kv-key">類型</span>
                  <span className="kv-val">{ENTITY_TYPE_LABELS[selected.type] || selected.type}</span>
                </div>
                <div className="kv-row">
                  <span className="kv-key">關聯 IOC 數</span>
                  <span className="kv-val num">{selected.count}</span>
                </div>
                {selected.confidence ? (
                  <div className="kv-row">
                    <span className="kv-key">信心度</span>
                    <span className="kv-val">{formatPercent(selected.confidence, 0)}</span>
                  </div>
                ) : null}
                <div className="kv-row">
                  <span className="kv-key">威脅等級</span>
                  <span className="kv-val">
                    <span
                      className={`badge ${
                        selected.threatLevel === 'high'
                          ? 'high'
                          : selected.threatLevel === 'medium'
                            ? 'medium'
                            : 'low'
                      }`}
                    >
                      {selected.threatLevel === 'high'
                        ? '高'
                        : selected.threatLevel === 'medium'
                          ? '中'
                          : '低'}
                    </span>
                  </span>
                </div>
                {selected.campaignId ? (
                  <div className="kv-row">
                    <span className="kv-key">關聯活動</span>
                    <span className="kv-val">
                      <button
                        type="button"
                        className="chip clickable"
                        onClick={() => navigate(`/campaigns/${selected.campaignId}`)}
                      >
                        <Icon name="target" size={11} />
                        {selected.campaignId}
                      </button>
                    </span>
                  </div>
                ) : null}
              </div>

              {linkedIocs.length > 0 ? (
                <>
                  <div className="divider" />
                  <div className="field-label">關聯 IOC（{linkedIocs.length}）</div>
                  <div className="tag-row">
                    {linkedIocs.map((id) => (
                      <span className="chip mono" key={id}>
                        {id}
                      </span>
                    ))}
                  </div>
                </>
              ) : null}
            </>
          ) : (
            <EmptyState
              icon="network"
              title="尚未選取節點"
              description="點擊圖譜上的任何節點以查看其詳細資料與關聯的 IOC。"
            />
          )}
        </aside>
      </div>

      {entities.error ? (
        <div className="banner warn mt-4">
          <Icon name="alertCircle" size={18} />
          <div>
            <div className="banner-title">實體清單載入失敗</div>
            <div>{entities.error.message}</div>
          </div>
          <div className="banner-actions">
            <button type="button" className="btn btn-ghost btn-sm" onClick={seed}>
              <Icon name="zap" size={14} />
              產生示範資料
            </button>
          </div>
        </div>
      ) : null}

      {entityList.length === 0 && !entities.loading ? (
        <div className="card mt-4">
          <EmptyState
            icon="network"
            title="圖譜暫無資料"
            description="尚未有實體紀錄。啟動一段誘餌對話或產生示範資料後，關聯圖譜會自動生成。"
            actionLabel="一鍵演示"
            onAction={seed}
          />
        </div>
      ) : null}

      {entityList.length > 0 ? (
        <div className="card mt-4">
          <div className="card-header">
            <div className="card-title">
              <Icon name="list" size={16} />
              實體明細
            </div>
            <span className="card-subtitle">最後更新 {formatDateTime(new Date().toISOString())}</span>
          </div>
          <div className="table-wrap">
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>實體</th>
                    <th style={{ width: 130 }}>類型</th>
                    <th style={{ width: 110 }}>信心度</th>
                    <th style={{ width: 100 }}>威脅</th>
                    <th style={{ width: 100 }}>IOC 數</th>
                    <th style={{ width: 160 }}>最後出現</th>
                  </tr>
                </thead>
                <tbody>
                  {entityList.map((e) => (
                    <tr
                      key={e.id}
                      className="clickable"
                      onClick={() => setSelected({ ...e, count: (e.ioc_ids || []).length })}
                    >
                      <td>
                        <div style={{ fontWeight: 600 }}>{e.label || e.value}</div>
                        <div className="mono text-muted">{e.value}</div>
                      </td>
                      <td>
                        <span className="chip">{ENTITY_TYPE_LABELS[e.type] || e.type}</span>
                      </td>
                      <td className="num">{formatPercent(e.confidence, 0)}</td>
                      <td>
                        <span
                          className={`badge ${e.threat_level === 'high' ? 'high' : e.threat_level === 'medium' ? 'medium' : 'low'}`}
                        >
                          {e.threat_level === 'high' ? '高' : e.threat_level === 'medium' ? '中' : '低'}
                        </span>
                      </td>
                      <td className="num">{(e.ioc_ids || []).length}</td>
                      <td className="text-secondary" style={{ fontSize: '0.75rem' }}>
                        {formatDateTime(e.last_seen_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  )
}
