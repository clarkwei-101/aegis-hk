// Playwright config for the Aegis HK console browser checks.
export default {
  testDir: './tests',
  testMatch: '**/*.spec.js',
  timeout: 120000,
  expect: { timeout: 20000 },
  fullyParallel: false,
  workers: 1,
  reporter: [['list']],
  use: {
    baseURL: process.env.AEGIS_WEB_URL || 'http://localhost:5173',
    headless: true,
    viewport: { width: 1600, height: 1000 },
    actionTimeout: 30000,
    navigationTimeout: 30000,
  },
}
