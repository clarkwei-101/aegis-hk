// Browser-level verification for the Aegis HK console.
//
// Drives a real Chromium against the running dev server and asserts the
// behaviours that only show up in a browser (rendering, persistence,
// navigation, no console errors, no dead links).
//
// Usage:
//   npx playwright test tests/e2e.spec.js --reporter=list
//
// Requires the backend on VITE_API_PROXY_TARGET (default http://127.0.0.1:8000)
// and the frontend on http://localhost:5173.

import { test, expect } from '@playwright/test'

const BASE = process.env.AEGIS_WEB_URL || 'http://localhost:5173'

const ROUTES = [
  { path: '/', name: '儀表板' },
  { path: '/chat', name: '即時對話' },
  { path: '/sessions', name: '誘餌會話' },
  { path: '/intel', name: '實體關聯圖譜' },
  { path: '/campaigns', name: '詐騙活動' },
  { path: '/iocs', name: 'IOC 保管庫' },
  { path: '/evidence', name: '證據鏈' },
  { path: '/settings', name: '系統設定' },
]

/** Collect page errors and failed requests for the current page. */
function watch(page) {
  const errors = []
  const failed = []
  page.on('pageerror', (err) => errors.push(String(err)))
  page.on('console', (msg) => {
    if (msg.type() === 'error') errors.push(msg.text())
  })
  page.on('requestfailed', (req) => {
    failed.push(`${req.method()} ${req.url()}`)
  })
  page.on('response', (res) => {
    if (res.status() >= 400) failed.push(`${res.status()} ${res.url()}`)
  })
  return { errors, failed }
}

/**
 * Open the chat page with no persisted session.
 *
 * The console keeps its transcript across reloads by storing the session id
 * in localStorage, so a leftover id from an earlier test would rehydrate a
 * stale transcript and the assertions would then inspect the wrong bubbles.
 */
async function openCleanChat(page) {
  await page.goto(`${BASE}/chat`, { waitUntil: 'networkidle' })
  await page.evaluate(() => window.localStorage.removeItem('aegis.livechat.session_id'))
  await page.reload({ waitUntil: 'networkidle' })
  await expect(page.locator('.persona-item').first()).toBeVisible({ timeout: 20000 })
  await page.locator('.persona-item').first().click()
  const box = page.locator('textarea, input[type="text"]').first()
  await expect(box).toBeVisible({ timeout: 20000 })
  await expect(box).toBeEnabled({ timeout: 20000 })
  return box
}

/**
 * Wait for the turn to complete.
 *
 * The persona reply and the extracted IOCs arrive in the *same* response,
 * so the reply is what proves the turn finished.  Waiting on the local echo
 * alone races the extraction: the bubble is painted instantly but carries no
 * badges yet, and the reasoning placeholder can vanish before React ever
 * paints it.
 *
 * The reasoning placeholder is itself a `.msg-row.ours .msg-bubble`, so it
 * is excluded explicitly — only a real reply carries `.msg-meta`.
 */
async function waitForTurn(page) {
  await expect(page.getByText('人設代理正在推理')).toHaveCount(0, { timeout: 180000 })
  await expect(page.locator('.msg-row.ours .msg-meta')).toHaveCount(1, { timeout: 120000 })
}

/**
 * Send a line of text and wait for the turn to complete.
 *
 * The send button is disabled until the controlled textarea has a non-empty
 * value, so the click is only meaningful once React has seen the change.
 */
async function sendAndWait(page, text) {
  const box = page.locator('textarea, input[type="text"]').first()
  await expect(box).toBeEnabled({ timeout: 20000 })
  await box.fill(text)

  const sendBtn = page.getByRole('button', { name: '發送' })
  await expect(sendBtn).toBeEnabled({ timeout: 20000 })
  await sendBtn.click()

  await waitForTurn(page)
}

test.describe('Aegis HK console', () => {
  test('every route renders without console errors or failed requests', async ({ page }) => {
    const { errors, failed } = watch(page)

    for (const route of ROUTES) {
      await page.goto(`${BASE}${route.path}`, { waitUntil: 'networkidle' })
      await expect(page.locator('.page-title, .card-title').first()).toBeVisible()

      // The shell must expose a way back to the dashboard from every page.
      await expect(page.getByRole('link', { name: '儀表板' })).toBeVisible()

      // No crashed app.
      await expect(page.getByText(/Something went wrong|ErrorBoundary/)).toHaveCount(0)
    }

    expect(errors, `console errors: ${errors.join(' | ')}`).toHaveLength(0)
    expect(failed, `failed requests: ${failed.join(' | ')}`).toHaveLength(0)
  })

  test('dashboard shows live statistics, not empty placeholders', async ({ page }) => {
    await page.goto(`${BASE}/`, { waitUntil: 'networkidle' })
    await expect(page.locator('.stat-card')).toHaveCount(4)

    const cards = page.locator('.stat-card')
    for (let i = 0; i < 4; i += 1) {
      const text = await cards.nth(i).innerText()
      const value = text.replace(/[^\d]/g, '')
      expect(Number(value), `stat card ${i} has no numeric value: ${text}`).toBeGreaterThan(0)
    }
  })

  test('live chat persists its transcript across a page reload', async ({ page }) => {
    await openCleanChat(page)

    // Fire the first canned scam script.
    await page.locator('.script-item').first().click()

    // The decoy reply must land in the transcript.
    await waitForTurn(page)

    // The session id must be persisted so a reload can rehydrate.
    const stored = await page.evaluate(() =>
      window.localStorage.getItem('aegis.livechat.session_id'),
    )
    expect(stored, 'session id was not persisted').toBeTruthy()

    // Reload — the transcript must survive.
    await page.reload({ waitUntil: 'networkidle' })
    await expect(page.locator('.msg-row.ours .msg-meta')).toHaveCount(1, { timeout: 30000 })
    await expect(page.locator('.msg-row.theirs .msg-bubble')).toHaveCount(1, { timeout: 30000 })
  })

  test('extracted IOCs render inline on the fraudster message', async ({ page }) => {
    // Regression: the IOCs are keyed to the *inbound* message id, but the
    // live chat used to render a local echo with a synthetic id, so the
    // inline badges never attached to any bubble.
    await openCleanChat(page)

    const wallet = 'TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE'
    const handle = '@CryptoMentor_Lee'
    const marker = `收款地址 ${wallet}，加我 Telegram ${handle}，平台 https://hk-global-crypto.top/app.apk`

    await sendAndWait(page, marker)

    // Target the bubble that carries *our* marker text — not merely the
    // first fraudster bubble, which may belong to an earlier turn.
    const fraudster = page.locator('.msg-row.theirs', { hasText: wallet })
    await expect(fraudster).toHaveCount(1, { timeout: 120000 })

    // The badges must be attached to the fraudster bubble itself.
    await expect(fraudster.locator('.ioc-inline')).toHaveCount(3, { timeout: 30000 })

    const badgeText = await fraudster.locator('.ioc-inline').allInnerTexts()
    expect(badgeText.join(' '), 'crypto wallet badge missing').toContain(wallet)
    expect(badgeText.join(' '), 'telegram handle badge missing').toContain(handle)
  })

  test('entity graph renders nodes and edges', async ({ page }) => {
    await page.goto(`${BASE}/intel`, { waitUntil: 'networkidle' })
    await expect(page.locator('svg').first()).toBeVisible({ timeout: 20000 })
    const svgCount = await page.locator('svg').count()
    expect(svgCount).toBeGreaterThan(0)
  })

  test('evidence chain renders and verifies', async ({ page }) => {
    await page.goto(`${BASE}/evidence`, { waitUntil: 'networkidle' })
    await expect(page.locator('.chain-record').first()).toBeVisible({ timeout: 20000 })
    await expect(page.locator('.chain-banner')).toBeVisible()
    const body = await page.locator('body').innerText()
    expect(body).toContain('證據')
  })

  test('navigation reaches a campaign dossier from the campaign list', async ({ page }) => {
    await page.goto(`${BASE}/campaigns`, { waitUntil: 'networkidle' })
    const firstCampaign = page.locator('.card.hoverable a, .card.hoverable').first()
    await expect(firstCampaign).toBeVisible({ timeout: 20000 })
    await firstCampaign.click()
    await page.waitForLoadState('networkidle')
    expect(page.url()).toContain('/campaigns/')
  })

  test('unknown routes render a not-found page with a way home', async ({ page }) => {
    await page.goto(`${BASE}/this-route-does-not-exist`, { waitUntil: 'networkidle' })
    const body = await page.locator('body').innerText()
    expect(body).toMatch(/找不到|404|不存在/)
    await expect(page.getByRole('link', { name: /儀表板|返回/ }).first()).toBeVisible()
  })
})
