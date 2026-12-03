/**
 * Horizontal bar chart in pure SVG. Used for typology and IOC-type
 * distributions where labels are long and Chinese text needs room.
 */
export default function BarChart({
  data = [],
  height = 20,
  color = '#6366F1',
  showValues = true,
  labelWidth = 132,
  valueWidth = 48,
}) {
  const rows = Array.isArray(data) ? data : []
  if (rows.length === 0) return null
  const max = Math.max(...rows.map((r) => Number(r.value) || 0), 1)

  return (
    <div>
      {rows.map((row) => {
        const pct = ((Number(row.value) || 0) / max) * 100
        const rowColor = row.color || color
        return (
          <div className="bar-row" key={row.key || row.label}>
            <div className="bar-label" title={row.label}>
              {row.label}
            </div>
            <div className="bar-track">
              <div
                className="bar-fill"
                style={{ width: `${Math.max(pct, 1.5)}%`, background: rowColor }}
              />
            </div>
            {showValues ? (
              <div className="bar-value">{row.value}</div>
            ) : (
              <div />
            )}
          </div>
        )
      })}
    </div>
  )
}
