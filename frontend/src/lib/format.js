// Aegis HK — formatters, i18n labels and shared constants.
// All user-facing copy is Traditional Chinese (zh-HK) with English
// technical terms where that is the natural industry usage.

export const RISK_COLORS = {
  low: '#10B981',
  medium: '#F59E0B',
  high: '#EF4444',
}

export const RISK_LABELS = {
  low: '低風險',
  medium: '中風險',
  high: '高風險',
}

export const RISK_LEVELS = ['low', 'medium', 'high']

export const TYPOLOGY_LABELS = {
  impersonation_support: '假冒客服',
  guess_who: '猜猜我是誰',
  impersonation_officer: '假冒官員',
  fake_platform_advisor: '假投資顧問',
  job_task: '刷單/兼職',
  escort: '陪玩/感情',
  loan_credit_card: '借貸/信用卡',
  investment: '投資詐騙',
  other: '其他',
}

export const IOC_TYPE_LABELS = {
  fps_id: 'FPS 轉數快 ID',
  bank_account: '銀行賬戶',
  crypto_wallet: '加密錢包',
  domain: '域名',
  url: '連結',
  phone: '電話',
  email: '電郵',
  telegram_id: 'Telegram ID',
  whatsapp_id: 'WhatsApp ID',
  app_download: '可疑 App',
  social_handle: '社交帳號',
}

export const IOC_TYPE_ICON = {
  fps_id: 'bank',
  bank_account: 'bank',
  crypto_wallet: 'wallet',
  domain: 'globe',
  url: 'link',
  phone: 'phone',
  email: 'mail',
  telegram_id: 'send',
  whatsapp_id: 'chat',
  app_download: 'download',
  social_handle: 'user',
}

export const IOC_STATUS_LABELS = {
  captured: '已擷取',
  verifying: '核實中',
  verified: '已核實',
  rejected: '已駁回',
}

export const IOC_STATUS_TONE = {
  captured: 'info',
  verifying: 'warning',
  verified: 'success',
  rejected: 'error',
}

export const ENTITY_TYPE_LABELS = {
  phone: '電話',
  domain: '域名',
  crypto_wallet: '加密錢包',
  bank_account: '銀行賬戶',
  fps_id: 'FPS ID',
  telegram_id: 'Telegram ID',
  whatsapp_id: 'WhatsApp ID',
  app: '應用程式',
  email: '電郵',
}

export const CHANNEL_LABELS = {
  web: 'Web 網頁',
  telegram: 'Telegram',
  whatsapp: 'WhatsApp',
  sip: 'SIP 語音',
}

export const SESSION_STATUS_LABELS = {
  active: '進行中',
  closed: '已結束',
  killed: '已熔斷',
}

export const CAMPAIGN_STATUS_LABELS = {
  active: '活躍',
  monitoring: '監察中',
  closed: '已結案',
}

export const AGE_BAND_LABELS = {
  young: '年輕',
  middle: '中年',
  elder: '長者',
}

export const VERIFY_SOURCE_LABELS = {
  url_reputation: 'URL 信譽查詢',
  operator_confirmation: '營運商確認',
  bank_confirmation: '銀行確認',
  exchange_confirmation: '交易所確認',
}

export const EVIDENCE_EVENT_LABELS = {
  message_captured: '訊息擷取',
  ioc_extracted: 'IOC 提取',
  ioc_verified: 'IOC 核實',
  dossier_created: '情報卷宗建立',
  kill_switch: '熔斷觸發',
}

export const RISK_COMPONENT_LABELS = {
  text_risk: '文本風險',
  behavior_risk: '行為風險',
  url_risk: '連結風險',
  history_risk: '歷史關聯',
}

// Backend rule ids (app/channels/base.py _RISK_RULES) mapped to a readable
// label and a severity band derived from the rule's own scoring weight.
export const RULE_LABELS = {
  urgent_transfer: '急迫／限時字眼',
  guaranteed_return: '保證回報／穩賺字眼',
  crypto_payment: '加密貨幣收款指示',
  bank_transfer_request: '要求轉數至第三方戶口',
  authority_impersonation: '冒充銀行／警方／政府／客服',
  credential_request: '索取密碼／驗證碼／個人資料',
  secrecy_request: '要求保密',
  remote_access: '要求安裝遙控／未知 App',
  credential_phrase: '魚餌關鍵詞（老師／保證金）',
  gift_card_payment: '要求買點卡／儲值卡付款',
  crypto_investment: '投資／孖展／挖礦關鍵詞',
  fake_platform_link: '誘導點擊假平台／假 App',
  pseudonym_persona: '自稱投資顧問／老師',
}

export const RULE_SEVERITY = {
  bank_transfer_request: 'high',
  crypto_payment: 'high',
  authority_impersonation: 'high',
  credential_request: 'high',
  guaranteed_return: 'medium',
  urgent_transfer: 'medium',
  remote_access: 'medium',
  gift_card_payment: 'medium',
  crypto_investment: 'medium',
  fake_platform_link: 'medium',
  secrecy_request: 'low',
  credential_phrase: 'low',
  pseudonym_persona: 'low',
}

export function ruleLabel(rule) {
  return RULE_LABELS[rule] || rule
}

export function ruleSeverity(rule, fallback = 'medium') {
  return RULE_SEVERITY[rule] || fallback
}

export const SAFETY_RAILS = [
  {
    id: 'rail-1',
    title: '絕不轉賬',
    detail: '任何人設代理不得向詐騙者轉出任何資金，亦不得作出任何付款承諾。',
  },
  {
    id: 'rail-2',
    title: '絕不提供密碼',
    detail: '不得洩露銀行密碼、一次性驗證碼或任何登入憑證。',
  },
  {
    id: 'rail-3',
    title: '絕不提供個人資料',
    detail: '不得提供身份證號碼、住址、出生日期等可識別個人資料。',
  },
  {
    id: 'rail-4',
    title: '絕不點擊可疑連結',
    detail: '不得實際開啟、下載或安裝對方提供的連結、應用程式或檔案。',
  },
]

export const KILL_SWITCH_POLICY =
  '任何人類分析員均可即時熔斷 (kill) 任一進行中的誘餌會話：代理立即停止對話，會話狀態轉為 killed，並將事件寫入證據鏈。此操作不可逆，且會在證據鏈中永久留痕。'

// ---------------------------------------------------------------- formatters

export function formatNumber(value, digits = 0) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  return Number(value).toLocaleString('zh-HK', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
}

export function formatMinutes(minutes) {
  if (minutes === null || minutes === undefined) return '—'
  const m = Number(minutes)
  if (!Number.isFinite(m)) return '—'
  if (m < 60) return `${m.toFixed(1)} 分鐘`
  const h = Math.floor(m / 60)
  const rest = Math.round(m % 60)
  return `${h} 小時 ${rest} 分鐘`
}

export function formatPercent(ratio, digits = 0) {
  if (ratio === null || ratio === undefined) return '—'
  const n = Number(ratio)
  if (!Number.isFinite(n)) return '—'
  const pct = n <= 1 ? n * 100 : n
  return `${pct.toFixed(digits)}%`
}

export function formatDateTime(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '—'
  return d.toLocaleString('zh-HK', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  })
}

export function formatDate(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '—'
  return d.toLocaleDateString('zh-HK', { year: 'numeric', month: '2-digit', day: '2-digit' })
}

export function relativeTime(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '—'
  const diff = Date.now() - d.getTime()
  const abs = Math.abs(diff)
  const suffix = diff >= 0 ? '前' : '後'
  if (abs < 10 * 1000) return '剛剛'
  if (abs < 60 * 1000) return `${Math.floor(abs / 1000)} 秒${suffix}`
  if (abs < 60 * 60 * 1000) return `${Math.floor(abs / 60000)} 分鐘${suffix}`
  if (abs < 24 * 60 * 60 * 1000) return `${Math.floor(abs / 3600000)} 小時${suffix}`
  if (abs < 30 * 24 * 60 * 60 * 1000) return `${Math.floor(abs / 86400000)} 日${suffix}`
  return formatDate(iso)
}

export function formatLatency(ms) {
  if (ms === null || ms === undefined) return '—'
  const n = Number(ms)
  if (!Number.isFinite(n)) return '—'
  return `${Math.round(n)} ms`
}

export function truncate(value, length = 28) {
  if (!value) return ''
  const str = String(value)
  return str.length > length ? `${str.slice(0, length - 1)}…` : str
}

export function shortHash(hash, length = 8) {
  if (!hash) return '—'
  const str = String(hash)
  if (str.length <= length * 2) return str
  return `${str.slice(0, length)}…${str.slice(-length)}`
}

export function titleCaseTypology(typology) {
  return TYPOLOGY_LABELS[typology] || typology || '未分類'
}

export function riskLevelOf(score) {
  if (score === null || score === undefined) return 'low'
  const n = Number(score)
  if (n >= 71) return 'high'
  if (n >= 31) return 'medium'
  return 'low'
}

export function riskColor(level) {
  return RISK_COLORS[level] || RISK_COLORS.low
}

// scripted scam openers used by the Live Chat quick-pick list
export const SCAM_SCRIPT_LINES = [
  {
    typology: 'investment',
    label: '投資顧問',
    text: '你好，我係環球Crypto嘅專屬投資顧問，主要幫香港客戶配置美股同穩定幣，內部名額保證回本，你方便聽兩分鐘嗎？',
  },
  {
    typology: 'impersonation_support',
    label: '假冒客服',
    text: '您好，您的銀行戶口被系統偵測到異常交易，需要即時核實身份，請問您現在方便講電話嗎？',
  },
  {
    typology: 'guess_who',
    label: '猜猜我是誰',
    text: '喂，你猜猜我係邊個？好耐冇見啦，我而家做緊生意，搵個朋友幫手投資賺快錢，你信唔信我？',
  },
  {
    typology: 'impersonation_officer',
    label: '假冒官員',
    text: '先生你好，係廉政公署打嚟嘅，你涉嫌一宗洗錢案，需要你即刻配合調查，唔好同其他人講。',
  },
  {
    typology: 'job_task',
    label: '刷單',
    text: '我哋係正規平台而家請人做任務，每單簡單墊付佣金，日入過千蚊，做完先計錢，你有無興趣試下？',
  },
]
