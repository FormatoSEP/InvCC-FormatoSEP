/** Mock HTTP boundaries and CAPTCHA while executing the real widget in Chromium. */
const { test: base, expect } = require("@playwright/test");

const config = {
  max_file_bytes: 1024 * 1024,
  turnstile_site_key: "public-test-key",
  rulesets: [
    { id: "sep-regulation", label: "Reglamento SEP", categories: [
      { id: "margin", label: "Márgenes" }, { id: "page_size", label: "Tamaño de página" },
    ] },
    { id: "sep-guide", label: "Guía SEP", categories: [{ id: "typography", label: "Tipografía" }] },
  ],
};

/** Build a report with the service's versioned JSON contract. */
function report(decision = "PASS", violations = [], uncertainties = []) {
  return { schema_version: "1.0", summary: { total: 1, passed: +(decision === "PASS"),
    failed: +(decision === "FAIL"), uncertain: +(decision === "UNCERTAIN") },
  documents: [{ file: "thesis.pdf", decision, violations, uncertainties }] };
}

/** Create one diagnostic with independently chosen physical and logical pages. */
function finding(rule, code, page, logical, description) {
  return { rule, violation_id: code, message: description,
    evidence: [{ page, logical_page: logical, description }] };
}

const test = base.extend({
  service: async ({ page }, use) => {
    const state = { config: structuredClone(config), configStatus: 200, configOffline: false,
      result: report(), status: 200, offline: false, invalidJson: false, submissions: [], hold: null };
    await page.addInitScript(() => {
      window.__captcha = { widgets: [], resets: [], removed: [] };
      window.turnstile = {
        render: (node, options) => { window.__captcha.widgets.push(options); return window.__captcha.widgets.length - 1; },
        reset: (id) => window.__captcha.resets.push(id),
        remove: (id) => window.__captcha.removed.push(id),
      };
    });
    await page.route("**/*", async (route) => {
      const url = new URL(route.request().url());
      if (url.pathname.endsWith("/config") && url.pathname !== "/") {
        if (state.configOffline) return route.abort();
        return route.fulfill({ status: state.configStatus, json: state.config });
      }
      if (url.pathname.endsWith("/verify")) {
        state.submissions.push(route.request());
        if (state.hold) await state.hold;
        if (state.offline) return route.abort();
        if (state.invalidJson) return route.fulfill({ status: 200, contentType: "text/plain", body: "not json" });
        return route.fulfill({ status: state.status, json: state.result });
      }
      if (url.hostname !== "127.0.0.1") return route.abort();
      return route.continue();
    });
    await use(state);
  },
});

/** Open the actual HTML and wait for CAPTCHA initialization. */
async function open(page) {
  await page.goto("/");
  await expect(page.locator("[data-ruleset]")).toBeEnabled();
  await expect.poll(() => page.evaluate(() => window.__captcha.widgets.length)).toBe(1);
}

/** Pick a signature-bearing upload; backend content checks are tested separately. */
async function upload(page, name = "thesis.pdf", buffer = Buffer.from("%PDF-1.7\nsynthetic browser fixture")) {
  await page.locator("[data-file]").setInputFiles({ name, mimeType: "application/pdf", buffer });
}

/** Resolve the real widget's CAPTCHA callback through the test provider. */
async function captcha(page, token = "captcha-token") {
  await page.evaluate((value) => window.__captcha.widgets.at(-1).callback(value), token);
}

/** Prepare a form and submit through the visible controls. */
async function submit(page) {
  await upload(page);
  await expect(page.locator("[data-file-row]")).toBeVisible();
  await captcha(page);
  await page.locator("[data-submit]").click();
}

module.exports = { test, expect, report, finding, open, upload, captcha, submit };
