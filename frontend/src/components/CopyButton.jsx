import { useState, useCallback } from 'react'
import Icon from './Icons.jsx'

/**
 * Copy-to-clipboard button with inline confirmation.
 */
export default function CopyButton({ value, label = '複製', size = 14 }) {
  const [copied, setCopied] = useState(false)

  const onCopy = useCallback(
    async (event) => {
      event.stopPropagation()
      event.preventDefault()
      if (!value) return
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          await navigator.clipboard.writeText(String(value))
        } else {
          const ta = document.createElement('textarea')
          ta.value = String(value)
          ta.style.position = 'fixed'
          ta.style.opacity = '0'
          document.body.appendChild(ta)
          ta.select()
          document.execCommand('copy')
          document.body.removeChild(ta)
        }
        setCopied(true)
        setTimeout(() => setCopied(false), 1600)
      } catch {
        setCopied(false)
      }
    },
    [value],
  )

  return (
    <button
      type="button"
      className={`copy-btn${copied ? ' copied' : ''}`}
      onClick={onCopy}
      title={copied ? '已複製' : label}
      aria-label={label}
    >
      <Icon name={copied ? 'check' : 'copy'} size={size} />
    </button>
  )
}
