import { useEffect, useRef, useState, useCallback } from 'react'

/**
 * Poll a loader function on an interval, with an option to pause.
 * Keeps the last successful data and exposes an error flag so the
 * caller can show a stale-data indicator rather than a blank screen.
 */
export function usePolling(loader, intervalMs = 5000, deps = [], enabled = true) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)
  const [updatedAt, setUpdatedAt] = useState(null)
  const loaderRef = useRef(loader)
  const mountedRef = useRef(true)
  const timerRef = useRef(null)

  loaderRef.current = loader

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      if (timerRef.current) clearTimeout(timerRef.current)
    }
  }, [])

  const run = useCallback(async () => {
    try {
      const result = await loaderRef.current()
      if (!mountedRef.current) return
      setData(result)
      setError(null)
      setUpdatedAt(Date.now())
    } catch (err) {
      if (!mountedRef.current) return
      setError(err)
    } finally {
      if (mountedRef.current) setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (!enabled) {
      setLoading(false)
      return undefined
    }
    let cancelled = false
    setLoading(true)
    run()
    const tick = async () => {
      if (cancelled) return
      await run()
      if (cancelled) return
      timerRef.current = setTimeout(tick, intervalMs)
    }
    timerRef.current = setTimeout(tick, intervalMs)
    return () => {
      cancelled = true
      if (timerRef.current) clearTimeout(timerRef.current)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [intervalMs, enabled, run, ...deps])

  return { data, error, loading, updatedAt, refresh: run }
}

export default usePolling
