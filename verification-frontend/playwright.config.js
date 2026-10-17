/** Run browser tests against an isolated local static server. */
const { defineConfig } = require("@playwright/test");

const port = Number(process.env.TEST_FRONTEND_PORT || 8765);
module.exports = defineConfig({
  testDir: "./tests/browser",
  fullyParallel: true,
  workers: 2,
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    channel: process.env.PLAYWRIGHT_CHROMIUM_CHANNEL || undefined,
    trace: "retain-on-failure",
  },
  webServer: {
    command: `python3 dev_server.py --host 127.0.0.1 --port ${port}`,
    url: `http://127.0.0.1:${port}`,
    reuseExistingServer: false,
  },
});
