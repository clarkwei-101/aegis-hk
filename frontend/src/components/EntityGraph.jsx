import { useEffect, useMemo, useRef, useState } from 'react'
import {
  forceSimulation,
  forceLink,
  forceManyBody,
  forceCenter,
  forceCollide,
} from 'd3-force'
import Icon from './Icons.jsx'
import { ENTITY_TYPE_LABELS } from '../lib/format.js'

const WIDTH = 900
const HEIGHT = 620

const ENTITY_COLORS = {
  phone: '#EC4899',
  domain: '#3B82F6',
  crypto_wallet: '#8B5CF6',
  bank_account: '#F59E0B',
  fps_id: '#10B981',
  telegram_id: '#38BDF8',
  whatsapp_id: '#22C55E',
  app: '#F97316',
  email: '#14B8A6',
}

const CAMPAIGN_COLOR = '#D4AF37'
const SESSION_COLOR = '#6B6B80'
const IOC_NODE_COLOR = '#A855F7'

/**
 * Coerce the backend graph payload into renderable nodes/links.
 *
 * The backend (app/intel/graph.py) emits each node with a `group` of
 * entity | ioc | campaign | session, and a `type` carrying the entity
 * type (phone / domain / crypto_wallet …) or the campaign typology.
 * Older name variants are tolerated so the view never blanks out.
 */
function normalizeGraph(payload) {
  if (!payload || typeof payload !== 'object') return { nodes: [], links: [] }

  const rawNodes = Array.isArray(payload.nodes) ? payload.nodes : []
  const rawLinks = Array.isArray(payload.edges)
    ? payload.edges
    : Array.isArray(payload.links)
      ? payload.links
      : []

  const nodes = rawNodes
    .map((n) => {
      const id = n.id || n.entity_id || n.key
      if (!id) return null
      const group = n.group || n.kind || n.node_type || 'entity'
      const type = n.type || group
      const count =
        n.ioc_count !== undefined
          ? Number(n.ioc_count)
          : n.iocs !== undefined
            ? Number(Array.isArray(n.iocs) ? n.iocs.length : n.iocs)
            : Number(n.count || 0)
      const campaignIds = Array.isArray(n.campaign_ids)
        ? n.campaign_ids
        : n.campaign_id
          ? [n.campaign_id]
          : []
      return {
        id: String(id),
        group,
        type,
        label: n.label || n.value || n.name || String(id),
        value: n.value || '',
        count: Number.isFinite(count) ? count : 0,
        threatLevel: n.threat_level || n.risk_level || n.level || 'low',
        confidence: Number(n.confidence || 0),
        campaignId: campaignIds[0] || null,
        campaignIds,
        raw: n,
      }
    })
    .filter(Boolean)

  const ids = new Set(nodes.map((n) => n.id))
  const links = rawLinks
    .map((l) => {
      const source = l.source !== undefined && typeof l.source === 'object' ? l.source.id : l.source
      const target = l.target !== undefined && typeof l.target === 'object' ? l.target.id : l.target
      if (!source || !target) return null
      const s = String(source)
      const t = String(target)
      if (!ids.has(s) || !ids.has(t)) return null
      return { source: s, target: t, kind: l.kind || l.type || 'related', label: l.label || '' }
    })
    .filter(Boolean)

  return { nodes, links }
}

export { ENTITY_COLORS as ENTITY_TYPE_COLORS }

function nodeColor(node) {
  if (node.group === 'campaign') return CAMPAIGN_COLOR
  if (node.group === 'session') return SESSION_COLOR
  if (node.group === 'ioc') return IOC_NODE_COLOR
  return ENTITY_COLORS[node.type] || '#818CF8'
}

function nodeRadius(node) {
  if (node.group === 'campaign') return 11
  if (node.group === 'session') return 5
  if (node.group === 'ioc') return 6
  return 6 + Math.min(node.count, 10) * 1.1
}

export default function EntityGraph({ graph, onSelect, selectedId, typeFilter, riskFilter }) {
  const svgRef = useRef(null)
  const [positions, setPositions] = useState({})

  const { nodes, links } = useMemo(() => normalizeGraph(graph), [graph])

  const visibleNodes = useMemo(() => {
    return nodes.filter((n) => {
      if (typeFilter && typeFilter !== 'all') {
        // A filter value is either a node group (entity / ioc / campaign /
        // session) or a concrete entity type (phone, domain, …).
        const matchesGroup = n.group === typeFilter
        const matchesType = n.group === 'entity' && n.type === typeFilter
        if (!matchesGroup && !matchesType) return false
      }
      if (riskFilter && riskFilter !== 'all') {
        const lv = n.threatLevel === 'high' || n.threatLevel === 'medium' ? n.threatLevel : 'low'
        if (lv !== riskFilter) return false
      }
      return true
    })
  }, [nodes, typeFilter, riskFilter])

  const visibleIds = useMemo(() => new Set(visibleNodes.map((n) => n.id)), [visibleNodes])

  const visibleLinks = useMemo(
    () => links.filter((l) => visibleIds.has(l.source) && visibleIds.has(l.target)),
    [links, visibleIds],
  )

  // Custom d3-force simulation, ticked manually and rendered into React state.
  useEffect(() => {
    if (visibleNodes.length === 0) {
      setPositions({})
      return undefined
    }

    const simNodes = visibleNodes.map((n) => ({ ...n }))
    const simLinks = visibleLinks.map((l) => ({ ...l }))

    const simulation = forceSimulation(simNodes)
      .force(
        'link',
        forceLink(simLinks)
          .id((d) => d.id)
          .distance((l) => (l.kind === 'contains' ? 70 : 105))
          .strength(0.55),
      )
      .force('charge', forceManyBody().strength(-320))
      .force('center', forceCenter(WIDTH / 2, HEIGHT / 2))
      .force('collide', forceCollide().radius((d) => nodeRadius(d) + 14))
      .alpha(1)
      .alphaDecay(0.035)

    simulation.on('tick', () => {
      const next = {}
      simNodes.forEach((n) => {
        next[n.id] = {
          x: Math.max(40, Math.min(WIDTH - 40, n.x)),
          y: Math.max(34, Math.min(HEIGHT - 34, n.y)),
        }
      })
      setPositions(next)
    })

    return () => {
      simulation.stop()
      setPositions({})
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visibleNodes, visibleLinks])

  const pos = (id) => positions[id] || { x: WIDTH / 2, y: HEIGHT / 2 }
  const selected = nodes.find((n) => n.id === selectedId) || null
  const neighbourIds = useMemo(() => {
    if (!selectedId) return new Set()
    const set = new Set([selectedId])
    links.forEach((l) => {
      if (l.source === selectedId) set.add(l.target)
      if (l.target === selectedId) set.add(l.source)
    })
    return set
  }, [links, selectedId])

  if (nodes.length === 0) {
    return (
      <div className="empty-state">
        <div className="empty-icon">
          <Icon name="network" size={24} />
        </div>
        <div className="empty-title">尚未建立實體關聯</div>
        <div className="empty-desc">
          圖譜會在誘餌會話提取到 IOC 並連結至實體後自動生成。可先於「即時對話」頁啟動一段對話。
        </div>
      </div>
    )
  }

  return (
    <div>
      <svg ref={svgRef} viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label="實體關聯力導向圖">
        <defs>
          <radialGradient id="nodeGlow">
            <stop offset="0%" stopColor="#fff" stopOpacity="0.9" />
            <stop offset="100%" stopColor="#fff" stopOpacity="0" />
          </radialGradient>
        </defs>

        {visibleLinks.map((l, i) => {
          const s = pos(l.source)
          const t = pos(l.target)
          const active = selectedId && (l.source === selectedId || l.target === selectedId)
          return (
            <line
              key={`${l.source}-${l.target}-${i}`}
              className={`graph-link${active ? ' active' : ''}`}
              x1={s.x}
              y1={s.y}
              x2={t.x}
              y2={t.y}
            />
          )
        })}

        {visibleNodes.map((n) => {
          const p = pos(n.id)
          const r = nodeRadius(n)
          const color = nodeColor(n)
          const dimmed = selectedId && !neighbourIds.has(n.id)
          const isSelected = n.id === selectedId
          if (n.group === 'campaign') {
            const s = r * 1.7
            return (
              <g
                key={n.id}
                className="graph-node"
                opacity={dimmed ? 0.25 : 1}
                onClick={() => onSelect && onSelect(n)}
              >
                <circle className="graph-hit" cx={p.x} cy={p.y} r={s + 6} />
                <polygon
                  points={`${p.x},${p.y - s} ${p.x + s},${p.y} ${p.x},${p.y + s} ${p.x - s},${p.y}`}
                  fill={`${color}33`}
                  stroke={color}
                  strokeWidth={isSelected ? 2.5 : 1.6}
                />
                <text
                  className="graph-label"
                  x={p.x}
                  y={p.y + s + 12}
                  textAnchor="middle"
                  fill={isSelected ? '#fff' : '#A0A0B8'}
                >
                  {String(n.label).slice(0, 16)}
                </text>
              </g>
            )
          }
          return (
            <g
              key={n.id}
              className="graph-node"
              opacity={dimmed ? 0.25 : 1}
              onClick={() => onSelect && onSelect(n)}
            >
              <circle className="graph-hit" cx={p.x} cy={p.y} r={Math.max(r + 6, 10)} />
              <circle cx={p.x} cy={p.y} r={r} fill={`${color}44`} stroke={color} strokeWidth={isSelected ? 2.5 : 1.5} />
              <circle cx={p.x} cy={p.y} r={Math.max(1.6, r * 0.3)} fill={color} />
              {n.count > 0 ? (
                <text
                  className="graph-label"
                  x={p.x}
                  y={p.y + r + 11}
                  textAnchor="middle"
                  fill={isSelected ? '#fff' : '#A0A0B8'}
                >
                  {n.count}
                </text>
              ) : null}
            </g>
          )
        })}
      </svg>

      <div className="legend mt-3">
        <span className="legend-item">
          <span className="legend-swatch" style={{ background: CAMPAIGN_COLOR }} />
          詐騙活動
        </span>
        <span className="legend-item">
          <span className="legend-swatch" style={{ background: SESSION_COLOR }} />
          誘餌會話
        </span>
        <span className="legend-item">
          <span className="legend-swatch" style={{ background: IOC_NODE_COLOR }} />
          IOC 指標
        </span>
        {Object.entries(ENTITY_TYPE_LABELS)
          .filter(([k]) => ENTITY_COLORS[k])
          .map(([k, label]) => (
            <span className="legend-item" key={k}>
              <span className="legend-swatch" style={{ background: ENTITY_COLORS[k] }} />
              {label}
            </span>
          ))}
        <span className="legend-item text-muted">圓點大小 = 關聯 IOC 數量</span>
      </div>
    </div>
  )
}
