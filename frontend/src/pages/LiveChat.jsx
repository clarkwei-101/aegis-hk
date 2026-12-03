import { useCallback, useEffect, useRef, useState } from 'react'
import api from '../lib/api.js'
import { usePolling } from '../lib/usePolling.js'
import ChatPanel from '../components/ChatPanel.jsx'
import Icon from '../components/Icons.jsx'
import { useToast } from '../components/ToastProvider.jsx'

/**
 * Live Chat page — drives POST /api/chat/web and keeps a local
 * transcript. The backend returns the new session, the persona reply,
 * the risk assessment, any newly extracted IOCs and any alerts.
 */
export default function LiveChat() {
  const toast = useToast()
  const [personaId, setPersonaId] = useState(null)
  const [session, setSession] = useState(null)
  const [messages, setMessages] = useState([])
  const [assessment, setAssessment] = useState(null)
  const [iocs, setIocs] = useState([])
  const [alerts, setAlerts] = useState([])
  const [sending, setSending] = useState(false)
  const [killed, setKilled] = useState(false)
  const knownIocIds = useRef(new Set())
  const knownAlertIds = useRef(new Set())

  // The live transcript must survive a page refresh — a demo panel that
  // loses the conversation on reload is unusable on stage. We persist the
  // session id, then rehydrate the transcript from the backend.
  const SESSION_KEY = 'aegis.livechat.session_id'

  const hydrate = useCallback(async (sessionId) => {
    try {
      const detail = await api.get(`/sessions/${sessionId}`)
      const list = Array.isArray(detail.messages) ? detail.messages : []
      setSession(detail.session || null)
      // A hydrate that resolves late must not clobber newer live state: the
      // server's snapshot can predate a turn the operator has already sent,
      // and overwriting it would wipe the transcript mid-conversation.
      setMessages((prev) => (prev.length > 0 ? prev : list))
      setAssessment(detail.assessment || null)
      setIocs((prev) => (prev.length > 0 ? prev : (Array.isArray(detail.iocs) ? detail.iocs : [])))
      setAlerts((prev) => (prev.length > 0 ? prev : (Array.isArray(detail.alerts) ? detail.alerts : [])))
      // Seed the "already announced" sets with the *IOC / alert ids* we have
      // already seen, so a turn replayed after a reload does not re-announce
      // them.  (Message ids were tracked here before, which never matched.)
      ;(Array.isArray(detail.iocs) ? detail.iocs : []).forEach((i) => {
        if (i && i.id) knownIocIds.current.add(i.id)
      })
      ;(Array.isArray(detail.alerts) ? detail.alerts : []).forEach((a) => {
        if (a && a.id) knownAlertIds.current.add(a.id)
      })
    } catch (err) {
      // A stale id (e.g. database reset) must not break the page.
      try {
        window.localStorage.removeItem(SESSION_KEY)
      } catch {
        /* storage unavailable — ignore */
      }
      setSession(null)
      setMessages([])
    }
  }, [])

  // Rehydrate on mount.
  useEffect(() => {
    let saved = null
    try {
      saved = window.localStorage.getItem(SESSION_KEY)
    } catch {
      saved = null
    }
    if (saved) hydrate(saved)
  }, [hydrate])

  const rememberSession = (id) => {
    try {
      window.localStorage.setItem(SESSION_KEY, id)
    } catch {
      /* storage unavailable — the session still works in memory */
    }
  }

  const loadPersonas = useCallback(() => api.get('/personas'), [])
  const personas = usePolling(loadPersonas, 60000, [])

  // Default to the first persona once the list arrives.
  useEffect(() => {
    const list = personas.data || []
    if (list.length > 0 && !personaId) {
      const elder = list.find((p) => p.age_band === 'elder')
      setPersonaId((elder || list[0]).id)
    }
  }, [personas.data, personaId])

  const send = async (text) => {
    if (!personaId) {
      toast.push('請先選擇人設代理', '選定後才能開始誘餌對話。', 'warning')
      return
    }
    setSending(true)
    const localId = `local_${Date.now()}`
    const fraudsterMessage = {
      id: localId,
      role: 'fraudster',
      text,
      created_at: new Date().toISOString(),
    }
    setMessages((prev) => [...prev, fraudsterMessage])

    try {
      const res = await api.post('/chat/web', {
        session_id: session ? session.id : null,
        text,
        persona_id: personaId,
      })
      if (res.session) {
        setSession(res.session)
        rememberSession(res.session.id)
      }
      // The server's inbound message carries the authoritative id — the
      // extracted IOCs are keyed to it, so it must replace the local echo
      // or the inline IOC badges never attach to any bubble.
      if (res.inbound && res.inbound.id) {
        setMessages((prev) =>
          prev.map((m) => (m.id === localId ? { ...m, id: res.inbound.id } : m)),
        )
      }
      if (res.reply) setMessages((prev) => [...prev, res.reply])
      if (res.assessment) setAssessment(res.assessment)

      const newIocs = Array.isArray(res.new_iocs) ? res.new_iocs : []
      if (newIocs.length > 0) {
        setIocs((prev) => [...prev, ...newIocs])
        const fresh = newIocs.filter((i) => i && i.id && !knownIocIds.current.has(i.id))
        fresh.forEach((i) => knownIocIds.current.add(i.id))
        if (fresh.length > 0) {
          toast.push(
            `提取到 ${fresh.length} 個新 IOC`,
            fresh.map((i) => i.value).join('、'),
            'warning',
          )
        }
      }

      const newAlerts = Array.isArray(res.alerts) ? res.alerts : []
      if (newAlerts.length > 0) {
        setAlerts((prev) => [...prev, ...newAlerts])
        const freshAlerts = newAlerts.filter((a) => a && a.id && !knownAlertIds.current.has(a.id))
        freshAlerts.forEach((a) => knownAlertIds.current.add(a.id))
        if (freshAlerts.length > 0) {
          toast.push('L1 警報已產生', '新的高危事件已推送至警報串流。', 'error')
        }
      }
    } catch (err) {
      // The turn never reached the backend, so the local echo would be a lie.
      // Remove it and let the operator retry with the same text.
      setMessages((prev) => prev.filter((m) => m.id !== localId))
      toast.push('訊息發送失敗', err.message, 'error')
    } finally {
      setSending(false)
    }
  }

  const kill = async () => {
    if (!session) return
    try {
      const res = await api.post(`/sessions/${session.id}/kill`)
      if (res.session) {
        setSession(res.session)
        rememberSession(res.session.id)
      }
      setKilled(true)
      toast.push('會話已熔斷', '誘餌代理已停止對話，事件已寫入證據鏈。', 'success')
    } catch (err) {
      toast.push('熔斷失敗', err.message, 'error')
    }
  }

  const personaList = personas.data || []
  const sessionKilled = killed || (session && session.status === 'killed')

  return (
    <div className="stagger">
      <div className="page-header">
        <div>
          <h1 className="page-title">即時誘餌對話</h1>
          <p className="page-subtitle">
            以真實香港人設身份與詐騙者周旋，在對話過程中自動提取收款帳戶、加密錢包、域名等指標。
          </p>
        </div>
        <div className="flex-center gap-2">
          {session ? (
            <span className="chip">
              <Icon name="hash" size={11} />
              {session.id}
            </span>
          ) : null}
          {sessionKilled ? (
            <span className="badge error">
              <Icon name="power" size={11} />
              已熔斷
            </span>
          ) : (
            <span className="badge success">
              <Icon name="radio" size={11} />
              誘餌運作中
            </span>
          )}
        </div>
      </div>

      {personas.error ? (
        <div className="banner error">
          <Icon name="alertTriangle" size={18} />
          <div>
            <div className="banner-title">無法載入人設清單</div>
            <div>{personas.error.message}</div>
          </div>
        </div>
      ) : null}

      <ChatPanel
        personas={personaList}
        personaId={personaId}
        onSelectPersona={setPersonaId}
        messages={messages}
        session={session}
        assessment={assessment}
        iocs={iocs}
        alerts={alerts}
        sending={sending}
        onSend={send}
        onKill={kill}
        killed={sessionKilled}
      />
    </div>
  )
}
