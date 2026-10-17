/** Test report rendering, safe text output and accessible table sorting. */
const { test, expect, report, finding, open, submit } = require("./fixtures");

function diagnostics() {
  return report("FAIL", [
    finding("margin", "margin.outer.too_small", 10, "x", "Zulu"),
    finding("page_size", "page_size.not_letter", 2, "ii", "Alfa"),
    finding("margin", "margin.top.too_large", null, null, "Documento"),
  ], [finding("document_structure", null, 1, "1", "Beta")]);
}

test("renders consecutive diagnostics with separate failure and uncertainty status", async ({ page, service }) => {
  service.result = diagnostics();
  await open(page);
  await submit(page);
  await expect(page.locator("tbody tr")).toHaveCount(4);
  await expect(page.locator(".fv-cell-diagnostic")).toHaveText(["1", "2", "3", "4"]);
  await expect(page.locator(".fv-cell-page")).toHaveText(["10", "2", "Documento", "1"]);
  await expect(page.locator(".fv-cell-logical")).toHaveText(["x", "ii", "—", "1"]);
  await expect(page.locator(".fv-cell-status")).toHaveText(["Incumplimiento", "Incumplimiento", "Incumplimiento", "No concluyente"]);
  await expect(page.locator(".fv-cell-description")).toHaveText(["Zulu", "Alfa", "Documento", "Beta"]);
  await expect(page.locator("[data-results]")).toBeFocused();
  await expect(page.locator("thead th").first()).toHaveAttribute("aria-sort", "ascending");
});

const sorts = [
  ["diagnostic", ["4", "3", "2", "1"], ["1", "2", "3", "4"]],
  ["page", ["4", "2", "1", "3"], ["1", "2", "4", "3"]],
  ["logical", ["2", "1", "4", "3"], ["4", "1", "2", "3"]],
  ["category", ["4", "1", "3", "2"], ["2", "1", "3", "4"]],
  ["code", ["1", "3", "2", "4"], ["2", "3", "1", "4"]],
  ["status", ["1", "2", "3", "4"], ["4", "1", "2", "3"]],
  ["description", ["2", "4", "3", "1"], ["1", "3", "4", "2"]],
];
for (const [column, first, second] of sorts) {
  test(`sorts ${column} in both directions with stable consecutive IDs`, async ({ page, service }) => {
    service.result = diagnostics();
    await open(page);
    await submit(page);
    const index = ["diagnostic", "page", "logical", "category", "code", "status", "description"].indexOf(column);
    const header = page.locator("thead th").nth(index);
    await header.getByRole("button").click();
    await expect(page.locator(".fv-cell-diagnostic")).toHaveText(first);
    await expect(header).toHaveAttribute("aria-sort", column === "diagnostic" ? "descending" : "ascending");
    await header.getByRole("button").click();
    await expect(page.locator(".fv-cell-diagnostic")).toHaveText(second);
    await expect(header).toHaveAttribute("aria-sort", column === "diagnostic" ? "ascending" : "descending");
  });
}

test("sorts Roman and Arabic labels numerically before arbitrary text", async ({ page, service }) => {
  const labels = ["10", "iv", "2", "ix", "A-2", "iii", "A-10", null];
  service.result = report("FAIL", labels.map((logical, index) => finding("margin", "margin.outer.too_small", index + 1, logical, "Texto")));
  await open(page);
  await submit(page);
  await page.getByRole("button", { name: "# pág. lógica" }).click();
  await expect(page.locator(".fv-cell-logical")).toHaveText(["iii", "iv", "ix", "2", "10", "A-2", "A-10", "—"]);
});

for (const [decision, label] of [["PASS", "Sin incumplimientos detectados"], ["FAIL", "Se detectaron incumplimientos"], ["UNCERTAIN", "Revisión no concluyente"]]) {
  test(`renders ${decision} with its own overall state`, async ({ page, service }) => {
    service.result = report(decision);
    await open(page);
    await submit(page);
    await expect(page.locator(".fv-result-header")).toContainText(label);
    await expect(page.locator("table")).toHaveCount(0);
  });
}

test("processing uncertainty marks untouched categories as not evaluated", async ({ page, service }) => {
  service.result = report("UNCERTAIN", [], [finding("pdf_processing", null, null, null, "No se pudo procesar.")]);
  await open(page);
  await submit(page);
  await expect(page.locator(".fv-category-status").filter({ hasText: "Márgenes" })).toContainText("No evaluado");
  await expect(page.locator(".fv-category-status").filter({ hasText: "Tamaño de página" })).toContainText("No evaluado");
  await expect(page.locator(".fv-category-status").filter({ hasText: "pdf_processing" })).toContainText("No concluyente");
});

test("shows failure, uncertainty and no-findings category summaries", async ({ page, service }) => {
  service.config.rulesets[0].categories.push({ id: "line_spacing", label: "Interlineado" });
  service.result = report("FAIL", [finding("margin", "margin.outer.too_small", 1, "1", "Margen")],
    [finding("page_size", null, 1, "1", "Tamaño desconocido")]);
  await open(page);
  await submit(page);
  for (const [category, state] of [["Márgenes", "Incumplimientos"], ["Tamaño de página", "No concluyente"], ["Interlineado", "Sin hallazgos"]]) {
    await expect(page.locator(".fv-category-status").filter({ hasText: category })).toContainText(state);
  }
});

test("untrusted descriptions, filenames and codes render as text, not HTML", async ({ page, service }) => {
  const payload = '<img src=x onerror="window.injected=true">';
  service.result = report("FAIL", [finding(payload, payload, null, payload, payload)]);
  service.result.documents[0].file = payload;
  await open(page);
  await submit(page);
  await expect(page.locator(".fv-cell-description")).toHaveText(payload);
  await expect(page.locator(".fv-result-file")).toHaveText(payload);
  await expect(page.locator("[data-results] img")).toHaveCount(0);
  expect(await page.evaluate(() => window.injected)).toBeUndefined();
});

test("table scrolls on narrow screens without widening the entire page", async ({ page, service }) => {
  service.result = diagnostics();
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page);
  await submit(page);
  const region = page.getByRole("region", { name: /Diagnósticos del documento/ });
  await expect(region).toBeVisible();
  expect(await region.evaluate((node) => node.scrollWidth > node.clientWidth)).toBe(true);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await expect(region).toHaveAttribute("tabindex", "0");
});

test("a newly inserted Drupal widget uses its own same-origin API path", async ({ page, service }) => {
  await open(page);
  await page.evaluate(async () => {
    const clone = document.querySelector("[data-formatosep-app]").cloneNode(true);
    delete clone.dataset.initialized;
    clone.dataset.apiBase = "/drupal/verifier/";
    clone.id = "inserted-widget";
    document.body.append(clone);
    await window.FormatoSEP.mount(clone);
    await window.FormatoSEP.mount(clone);
  });
  await expect(page.locator("#inserted-widget [data-ruleset]")).toBeEnabled();
  expect(await page.evaluate(() => window.__captcha.widgets.length)).toBe(2);
  await expect(page.locator("#inserted-widget [data-submit]")).toBeDisabled();
});
