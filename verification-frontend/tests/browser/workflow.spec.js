/** Cover upload validation, configuration, CAPTCHA and submission lifecycle. */
const { test, expect, report, open, upload, captcha, submit } = require("./fixtures");
const fs = require("node:fs/promises");
const path = require("node:path");

test("configuration populates rules and requires a file and CAPTCHA", async ({ page, service }) => {
  await open(page);
  await expect(page.locator("[data-ruleset] option")).toHaveText(["Reglamento SEP", "Guía SEP"]);
  await expect(page.locator("[data-size-hint]")).toContainText("1 MiB");
  await expect(page.locator("[data-submit]")).toBeDisabled();
  await upload(page);
  await expect(page.locator("[data-file-row]")).toBeVisible();
  await expect(page.locator("[data-submit]")).toBeDisabled();
  await captcha(page);
  await expect(page.locator("[data-submit]")).toBeEnabled();
  expect(service.submissions).toHaveLength(0);
});

for (const [name, content, message] of [
  ["notes.txt", "%PDF-1.7", "debe ser un PDF"],
  ["empty.pdf", "", "está vacío"],
  ["spoofed.pdf", "not a PDF", "no parece ser un PDF"],
]) test(`rejects ${name} before sending`, async ({ page, service }) => {
  await open(page);
  await upload(page, name, Buffer.from(content));
  await expect(page.locator("[data-message]")).toContainText(message);
  await expect(page.locator("[data-file-row]")).toBeHidden();
  await expect(page.locator("[data-submit]")).toBeDisabled();
  expect(service.submissions).toHaveLength(0);
});

test("enforces the configured size with an inclusive limit", async ({ page, service }) => {
  service.config.max_file_bytes = 8;
  await open(page);
  await upload(page, "large.pdf", Buffer.from("%PDF-1234"));
  await expect(page.locator("[data-message]")).toContainText("tamaño máximo");
  await upload(page, "exact.PDF", Buffer.from("%PDF-123"));
  await expect(page.locator("[data-file-row]")).toBeVisible();
});

test("drag and drop accepts one PDF and clears the drag state", async ({ page, service }) => {
  await open(page);
  await page.locator("[data-dropzone]").evaluate((node) => {
    const transfer = new DataTransfer();
    transfer.items.add(new File(["%PDF-1.7"], "dropped.pdf"));
    node.dispatchEvent(new DragEvent("dragover", { bubbles: true, cancelable: true, dataTransfer: transfer }));
    node.dispatchEvent(new DragEvent("drop", { bubbles: true, cancelable: true, dataTransfer: transfer }));
  });
  await expect(page.locator("[data-file-name]")).toContainText("dropped.pdf");
  await expect(page.locator("[data-dropzone]")).not.toHaveClass(/fv-dragover/);
});

test("multiple dropped files are rejected", async ({ page, service }) => {
  await open(page);
  await page.locator("[data-dropzone]").evaluate((node) => {
    const transfer = new DataTransfer();
    for (const name of ["one.pdf", "two.pdf"]) transfer.items.add(new File(["%PDF-1.7"], name));
    node.dispatchEvent(new DragEvent("drop", { bubbles: true, cancelable: true, dataTransfer: transfer }));
  });
  await expect(page.locator("[data-message]")).toContainText("un solo archivo");
  expect(service.submissions).toHaveLength(0);
});

test("remove invalidates a pending asynchronous file selection", async ({ page, service }) => {
  await open(page);
  await page.locator("[data-dropzone]").evaluate((node) => {
    const file = new File(["%PDF-1.7"], "slow.pdf");
    file.slice = () => ({ arrayBuffer: () => new Promise((resolve) => {
      window.finishFile = () => resolve(new TextEncoder().encode("%PDF-1.7").buffer);
    }) });
    node.dispatchEvent(Object.assign(new Event("drop"), { dataTransfer: { files: [file] } }));
    document.querySelector("[data-remove]").click();
    window.finishFile();
  });
  await captcha(page);
  await expect(page.locator("[data-file-row]")).toBeHidden();
  await expect(page.locator("[data-submit]")).toBeDisabled();
});

test("CAPTCHA expiration and errors disable submission", async ({ page, service }) => {
  await open(page);
  await upload(page);
  await captcha(page);
  await page.evaluate(() => window.__captcha.widgets[0]["expired-callback"]());
  await expect(page.locator("[data-submit]")).toBeDisabled();
  await expect(page.locator("[data-message]")).toContainText("venció");
  await captcha(page);
  await page.evaluate(() => window.__captcha.widgets[0]["error-callback"]());
  await expect(page.locator("[data-submit]")).toBeDisabled();
  await expect(page.locator("[data-message]")).toHaveClass(/fv-error/);
});

test("sends the chosen file, rules and CAPTCHA without browser credentials", async ({ page, service }) => {
  await open(page);
  await page.locator("[data-ruleset]").selectOption("sep-guide");
  await submit(page);
  await expect(page.locator("[data-results]")).toBeVisible();
  expect(service.submissions).toHaveLength(1);
  const request = service.submissions[0];
  const body = request.postDataBuffer().toString();
  expect(body).toContain('name="file"; filename="thesis.pdf"');
  expect(body).toContain("%PDF-1.7");
  expect(body).toContain('name="ruleset"\r\n\r\nsep-guide');
  expect(body).toContain('name="captcha_token"\r\n\r\ncaptcha-token');
  expect(request.headers().authorization).toBeUndefined();
  await expect(page.locator("[data-submit]")).toBeDisabled();
  expect(await page.evaluate(() => window.__captcha.resets)).toEqual([0]);
});

test("busy submissions cannot be duplicated and unlock on completion", async ({ page, service }) => {
  let release;
  service.hold = new Promise((resolve) => { release = resolve; });
  await open(page);
  await submit(page);
  await expect(page.locator("[data-fields]")).toHaveJSProperty("disabled", true);
  await expect(page.locator("[data-submit]")).toHaveText("Verificando…");
  await page.locator("[data-form]").evaluate((form) => form.dispatchEvent(new Event("submit", { cancelable: true })));
  await expect.poll(() => service.submissions.length).toBe(1);
  release();
  await expect(page.locator("[data-results]")).toBeVisible();
  await expect(page.locator("[data-fields]")).toHaveJSProperty("disabled", false);
});

for (const kind of ["api", "connection", "json", "contract"]) {
  test(`handles ${kind} failure and resets CAPTCHA`, async ({ page, service }) => {
    if (kind === "api") { service.status = 413; service.result = { error: "El PDF supera el límite." }; }
    if (kind === "connection") service.offline = true;
    if (kind === "json") service.invalidJson = true;
    if (kind === "contract") service.result = { documents: [] };
    await open(page);
    await submit(page);
    const message = kind === "api" ? "supera el límite" : kind === "connection" ? "No se pudo conectar" : "respuesta no válida";
    await expect(page.locator("[data-message]")).toContainText(message);
    await expect(page.locator("[data-results]")).toBeHidden();
    await expect(page.locator("[data-fields]")).toHaveJSProperty("disabled", false);
    expect(await page.evaluate(() => window.__captcha.resets)).toEqual([0]);
  });
}

test("verification timeout aborts and allows another attempt", async ({ page, service }) => {
  await page.clock.install();
  await open(page);
  let pending;
  await page.route("**/api/verify", (route) => { pending = route; });
  await submit(page);
  await expect.poll(() => Boolean(pending)).toBe(true);
  await page.clock.fastForward(150001);
  await expect(page.locator("[data-message]")).toContainText("tardó demasiado");
  await expect(page.locator("[data-fields]")).toHaveJSProperty("disabled", false);
  await pending.abort().catch(() => {});
});

test("connection failure can be retried without duplicate initialization", async ({ page, service }) => {
  service.configOffline = true;
  await page.goto("/");
  await expect(page.locator("[data-retry]")).toBeVisible();
  await expect(page.locator("[data-ruleset]")).toBeDisabled();
  service.configOffline = false;
  await page.locator("[data-retry]").click();
  await expect(page.locator("[data-ruleset]")).toBeEnabled();
  await page.evaluate(() => window.FormatoSEP.mount(document.querySelector("[data-formatosep-app]")));
  expect(await page.evaluate(() => window.__captcha.widgets.length)).toBe(1);
});

test("invalid configuration keeps the form disabled", async ({ page, service }) => {
  service.config.rulesets = [];
  await page.goto("/");
  await expect(page.locator("[data-message]")).toContainText("configuración");
  await expect(page.locator("[data-retry]")).toBeVisible();
  await expect(page.locator("[data-submit]")).toBeDisabled();
});

test("additional rulesets come from API configuration", async ({ page, service }) => {
  service.config.rulesets.push({ id: "custom", label: "Programa específico", categories: [] });
  await open(page);
  await page.locator("[data-ruleset]").selectOption("custom");
  await submit(page);
  await expect(page.locator("[data-results]")).toBeVisible();
  expect(service.submissions[0].postDataBuffer().toString()).toContain('name="ruleset"\r\n\r\ncustom');
});

test("unavailable configuration returns a recoverable error", async ({ page, service }) => {
  service.configStatus = 503;
  await page.goto("/");
  await expect(page.locator("[data-message]")).toContainText("servicio no está disponible");
  await expect(page.locator("[data-retry]")).toBeVisible();
  await expect(page.locator("[data-submit]")).toBeDisabled();
});

/** Let the real CAPTCHA script loader run while keeping the provider offline. */
async function enableScriptLoader(page) {
  const source = await fs.readFile(path.join(__dirname, "../../public/app.js"), "utf8");
  await page.route("**/app.js", (route) => route.fulfill({ contentType: "text/javascript",
    body: `window.savedTestProvider = window.turnstile; delete window.turnstile;\n${source}` }));
}

test("CAPTCHA script loading failure can be retried", async ({ page, service }) => {
  await enableScriptLoader(page);
  await page.goto("/");
  await expect(page.locator("[data-message]")).toContainText("No se pudo cargar el CAPTCHA");
  await expect(page.locator("[data-retry]")).toBeVisible();
  await page.evaluate(() => { window.turnstile = window.savedTestProvider; });
  await page.locator("[data-retry]").click();
  await expect(page.locator("[data-ruleset]")).toBeEnabled();
  await expect.poll(() => page.evaluate(() => window.__captcha.widgets.length)).toBe(1);
});

test("CAPTCHA script timeout restores the retry control", async ({ page, service }) => {
  await page.clock.install();
  await enableScriptLoader(page);
  let pending;
  await page.route("https://challenges.cloudflare.com/**", (route) => { pending = route; });
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await expect.poll(() => Boolean(pending)).toBe(true);
  await page.clock.fastForward(15001);
  await expect(page.locator("[data-message]")).toContainText("No se pudo cargar el CAPTCHA");
  await expect(page.locator("[data-retry]")).toBeVisible();
  await expect(page.locator("[data-submit]")).toBeDisabled();
  await pending.abort().catch(() => {});
});

test("changing rules or removing the PDF clears stale results", async ({ page, service }) => {
  await open(page);
  await submit(page);
  await expect(page.locator("[data-results]")).toBeVisible();
  await page.locator("[data-ruleset]").selectOption("sep-guide");
  await expect(page.locator("[data-results]")).toBeHidden();
  await page.locator("[data-remove]").click();
  await expect(page.locator("[data-file-row]")).toBeHidden();
  await expect(page.locator("[data-submit]")).toBeDisabled();
});
