import { useMemo } from 'react'

/**
 * Pure-SVG sparkline / area chart. Two series, no chart library.
 */
export default function Sparkline({
  data = [],
  width = 720,
  height = 180,
  colorA = '#6366F1',
  colorB = '#D4AF37',
  labelA = '會話',
  labelB = 'IOC',
}) {
  const points = Array.isArray(data) ? data : []

  const geometry = useMemo(() => {
    if (points.length === 0) return null
    const padX = 34
    const padTop = 18
    const padBottom = 26
    const innerW = width - padX * 2
    const innerH = height - padTop - padBottom

    const maxSession = Math.max(...points.map((d) => Number(d.sessions) || 0), 1)
    const maxIoc = Math.max(...points.map((d) => Number(d.iocs) || 0), 1)

    const sx = (i) => padX + (points.length === 1 ? innerW / 2 : (i / (points.length - 1)) * innerW)
    const syA = (v) => padTop + innerH - (Math.max(v, 0) / maxSession) * innerH
    const syB = (v) => padTop + innerH - (Math.max(v, 0) / maxIoc) * innerH

    const lineA = points.map((d, i) => `${sx(i)},${syA(Number(d.sessions) || 0)}`).join(' ')
    const lineB = points.map((d, i) => `${sx(i)},${syB(Number(d.iocs) || 0)}`).join(' ')

    const baseY = padTop + innerH
    const areaA = `${padX},${baseY} ${lineA} ${sx(points.length - 1)},${baseY}`
    const areaB = `${padX},${baseY} ${lineB} ${sx(points.length - 1)},${baseY}`

    // 4 horizontal gridlines
    const grid = [0, 0.25, 0.5, 0.75, 1].map((t) => ({
      y: padTop + innerH * t,
      value: Math.round(maxSession * (1 - t)),
    }))

    const labels = points.map((d, i) => {
      const raw = String(d.date || '')
      const short = raw.length >= 10 ? raw.slice(5) : raw
      return { x: sx(i), text: short, index: i }
    })

    return { lineA, lineB, areaA, areaB, points, sx, syA, syB, grid, labels, padX, baseY, padTop, innerH }
  }, [points, width, height])

  if (!geometry) {
    return (
      <div className="loading-state" style={{ minHeight: height }}>
        <span className="spinner" />
        <span>正在載入時間序列…</span>
      </div>
    )
  }

  const { lineA, lineB, areaA, areaB, sx, syA, syB, grid, labels } = geometry
  const labelStep = Math.max(1, Math.ceil(labels.length / 8))

  return (
    <div>
      <svg viewBox={`0 0 ${width} ${height}`} width="100%" role="img" aria-label="每日會話與 IOC 趨勢圖">
        <defs>
          <linearGradient id="gradAreaA" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={colorA} stopOpacity="0.34" />
            <stop offset="100%" stopColor={colorA} stopOpacity="0.01" />
          </linearGradient>
          <linearGradient id="gradAreaB" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={colorB} stopOpacity="0.24" />
            <stop offset="100%" stopColor={colorB} stopOpacity="0.01" />
          </linearGradient>
        </defs>

        {grid.map((g, i) => (
          <g key={i}>
            <line
              x1="34"
              x2={width - 34}
              y1={g.y}
              y2={g.y}
              stroke="rgba(255,255,255,0.05)"
              strokeWidth="1"
            />
            <text x="28" y={g.y + 3} textAnchor="end" fontSize="9" fill="#6B6B80">
              {g.value}
            </text>
          </g>
        ))}

        <polygon points={areaA} fill="url(#gradAreaA)" />
        <polygon points={areaB} fill="url(#gradAreaB)" />

        <polyline points={lineA} fill="none" stroke={colorA} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
        <polyline points={lineB} fill="none" stroke={colorB} strokeWidth="1.6" strokeDasharray="4 3" strokeLinejoin="round" strokeLinecap="round" />

        {points.map((d, i) => (
          <g key={i}>
            <circle cx={sx(i)} cy={syA(Number(d.sessions) || 0)} r="2.8" fill={colorA} />
            <circle cx={sx(i)} cy={syB(Number(d.iocs) || 0)} r="2.2" fill={colorB} />
          </g>
        ))}

        {labels.map((l, i) =>
          i % labelStep === 0 || i === labels.length - 1 ? (
            <text key={i} x={l.x} y={height - 8} textAnchor="middle" fontSize="9" fill="#6B6B80">
              {l.text}
            </text>
          ) : null,
        )}
      </svg>
      <div className="legend mt-2">
        <span className="legend-item">
          <span className="legend-swatch" style={{ background: colorA }} />
          {labelA}
        </span>
        <span className="legend-item">
          <span className="legend-swatch" style={{ background: colorB }} />
          {labelB}
        </span>
      </div>
    </div>
  )
}
