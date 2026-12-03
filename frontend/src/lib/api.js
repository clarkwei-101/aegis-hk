// Aegis HK — API client
// Single fetch wrapper used by every page. Surfaces friendly errors,
// tracks backend connectivity (for the "後端未連線" banner) and
// retries transient failures with exponential backoff.

const BASE_URL = (import.meta.env && import.meta.env.VITE_API_BASE) || '/api'

const listeners = new Set()
const state = {
  online: true,
  lastError: null,
  lastOkAt: null,
}

export function subscribeConnection(fn) {
  listeners.add(fn)
  fn(state)
  return () => listeners.delete(fn)
}

function emit() {
  listeners.forEach((fn) => {
    try {
      fn(state)
    } catch {
      /* listener failure must never break the app */
    }
  })
}

export function getConnectionState() {
  return state
}

export class ApiError extends Error {
  constructor(message, status, code, payload) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.payload = payload
  }
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

function extractMessage(status, body) {
  if (body && typeof body === 'object') {
    if (body.error && body.error.message) return body.error.message
    if (body.detail) {
      if (typeof body.detail === 'string') return body.detail
      if (Array.isArray(body.detail)) {
        const first = body.detail[0]
        if (first && first.msg) return first.msg
      }
    }
    if (body.message) return body.message
  }
  if (status === 404) return '找不到要求的資源'
  if (status >= 500) return '後端服務異常'
  if (status === 0) return '無法連線至後端'
  return `請求失敗（HTTP ${status}）`
}

/**
 * Core request helper.
 * @param {string} path path relative to /api, e.g. '/health'
 * @param {object} opts
 */
async function request(path, opts = {}) {
  const {
    method = 'GET',
    body,
    retries = method === 'GET' ? 2 : 0,
    timeout = 12000,
    signal,
  } = opts
  const url = path.startsWith('http') ? path : `${BASE_URL}${path}`
  let attempt = 0
  let lastErr = null

  while (attempt <= retries) {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), timeout)
    if (signal) {
      signal.addEventListener('abort', () => controller.abort(), { once: true })
    }
    try {
      const res = await fetch(url, {
        method,
        headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
        body: body !== undefined ? JSON.stringify(body) : undefined,
        signal: controller.signal,
      })

      let payload = null
      const text = await res.text()
      if (text) {
        try {
          payload = JSON.parse(text)
        } catch {
          payload = text
        }
      }

      if (!res.ok) {
        const message = extractMessage(res.status, payload)
        // 4xx other than 429 are deterministic — do not retry.
        if (res.status < 500 && res.status !== 429) {
          setOnline(false, message)
          throw new ApiError(message, res.status, payload?.error?.code, payload)
        }
        throw new ApiError(message, res.status, payload?.error?.code, payload)
      }

      setOnline(true, null)
      return payload
    } catch (err) {
      lastErr = err
      const isAbort = err && (err.name === 'AbortError' || err.name === 'CanceledError')
      const isApi = err instanceof ApiError
      if (isApi && err.status < 500 && err.status !== 429) throw err
      if (attempt < retries) {
        const backoff = Math.min(400 * Math.pow(2, attempt), 4000)
        await sleep(backoff)
        attempt += 1
        continue
      }
      const message = isAbort ? '請求逾時' : isApi ? err.message : '無法連線至後端'
      setOnline(false, message)
      throw isApi ? err : new ApiError(message, 0, 'network_error', null)
    } finally {
      clearTimeout(timer)
    }
  }
  throw lastErr instanceof ApiError ? lastErr : new ApiError('無法連線至後端', 0, 'network_error', null)
}

function setOnline(ok, error) {
  const changed = state.online !== ok
  state.online = ok
  state.lastError = ok ? null : error
  if (ok) state.lastOkAt = Date.now()
  if (changed) emit()
}

export const api = {
  baseUrl: BASE_URL,
  get: (path, opts) => request(path, { ...opts, method: 'GET' }),
  // The chat endpoint waits for an LLM inference on top of detection,
  // extraction and evidence writing.  A remote backend (the DGX Spark) can
  // take 60-90s for a cold model, and the backend's own LLM timeout is 90s —
  // the client must not give up first, or the operator sees a spurious
  // "請求逾時" while the turn is still being answered.
  post: (path, body, opts) =>
    request(path, { timeout: 120000, ...opts, method: 'POST', body: body ?? {} }),
  del: (path, opts) => request(path, { ...opts, method: 'DELETE' }),
  raw: request,
}

export default api
