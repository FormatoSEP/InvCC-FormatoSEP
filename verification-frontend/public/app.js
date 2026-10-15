/* Plain, scoped widget; mount() can also be called after a Drupal AJAX insertion. */
(() => {
  let turnstileLoading;
  function loadTurnstile() {
    if (window.turnstile) return Promise.resolve(window.turnstile);
    if (!turnstileLoading) {
      turnstileLoading = new Promise((resolve, reject) => {
        const script = document.createElement("script");
        const fail = () => {
          clearTimeout(timer); script.remove(); turnstileLoading = null;
          reject(new Error("No se pudo cargar el CAPTCHA. Revisa tu conexión."));
        };
        const timer = setTimeout(fail, 15000);
        script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
        script.async = true;
        script.onload = () => { clearTimeout(timer); resolve(window.turnstile); };
        script.onerror = fail;
        document.head.append(script);
      });
    }
    return turnstileLoading;
  }

  function element(tag, className, text) {
    const node = document.createElement(tag);
    node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  async function mount(root) {
    if (root.dataset.initialized) return;
    root.dataset.initialized = "true";
    const query = (name) => root.querySelector(`[data-${name}]`);
    const form = query("form"), input = query("file"), select = query("ruleset");
    const submit = query("submit"), results = query("results"), message = query("message");
    const base = (root.dataset.apiBase || "/api").replace(/\/$/, "");
    let config, file, token = "", busy = false, widgetId, selectionVersion = 0;

    function notify(text, error = false) {
      message.textContent = text;
      message.classList.toggle("fv-error", error);
    }
    function update() { submit.disabled = busy || !config || !file || !select.value || !token; }
    function clearResults() { results.replaceChildren(); results.hidden = true; }

    async function chooseFile(files) {
      if (busy) return;
      const version = ++selectionVersion;
      file = null;
      query("file-row").hidden = true;
      clearResults(); update();
      try {
        if (files.length !== 1) throw new Error("Selecciona un solo archivo PDF.");
        const candidate = files[0];
        if (!config) throw new Error("Espera a que el servicio esté disponible.");
        if (!/\.pdf$/i.test(candidate.name)) throw new Error("El archivo debe ser un PDF (.pdf).");
        if (!candidate.size) throw new Error("El archivo está vacío.");
        if (candidate.size > config.max_file_bytes) throw new Error("El archivo supera el tamaño máximo permitido.");
        const header = new TextDecoder("ascii").decode(await candidate.slice(0, 1024).arrayBuffer());
        if (!header.includes("%PDF-")) throw new Error("El contenido del archivo no parece ser un PDF válido.");
        if (version !== selectionVersion) return;
        file = candidate;
        query("file-name").textContent = `${file.name} · ${(file.size / 1048576).toFixed(2)} MiB`;
        query("file-row").hidden = false;
        notify("Documento listo. Selecciona las reglas y completa el CAPTCHA.");
      } catch (error) {
        if (version === selectionVersion) { input.value = ""; notify(error.message, true); }
      }
      update();
    }

    function render(report) {
      const result = report.documents?.[0];
      if (!result || !["PASS", "FAIL", "UNCERTAIN"].includes(result.decision)
          || !Array.isArray(result.violations) || !Array.isArray(result.uncertainties)) {
        throw new Error("El servicio devolvió una respuesta no válida.");
      }
      clearResults();
      const header = element("div", "fv-result-header");
      header.append(element("h2", "", "Resultado de la revisión"));
      const statuses = { PASS: ["fv-pass", "Sin incumplimientos detectados"], FAIL: ["fv-fail", "Se detectaron incumplimientos"], UNCERTAIN: ["fv-uncertain", "Revisión no concluyente"] };
      const [style, label] = statuses[result.decision];
      header.append(element("span", `fv-badge ${style}`, label));
      results.append(header, element("p", "fv-result-file", result.file));
      results.append(element("p", "fv-caption", "Las categorías sin hallazgos no certifican por separado cada comprobación interna. Las páginas indicadas son las páginas físicas del PDF."));
      const configured = config.rulesets.find((profile) => profile.id === select.value).categories;
      const categories = new Map(configured.map((category) => [category.id, category.label]));
      for (const finding of [...result.violations, ...result.uncertainties]) {
        if (!categories.has(finding.rule)) categories.set(finding.rule, finding.rule);
      }
      const unavailable = result.uncertainties.some((finding) => finding.rule === "pdf_processing");
      for (const [id, title] of categories) {
        const failures = result.violations.filter((finding) => finding.rule === id);
        const unknown = result.uncertainties.filter((finding) => finding.rule === id);
        const card = element("details", "fv-category");
        card.open = failures.length > 0 || unknown.length > 0;
        const summary = element("summary", "", title);
        const state = failures.length ? ["fv-fail", "Incumplimientos"] : unknown.length ? ["fv-uncertain", "No concluyente"] : unavailable ? ["fv-neutral", "No evaluado"] : ["fv-pass", "Sin hallazgos"];
        summary.append(element("span", `fv-badge ${state[0]}`, state[1]));
        card.append(summary);
        if (!failures.length && !unknown.length) card.append(element("p", "fv-caption", unavailable ? "El análisis no se pudo completar." : "El verificador no reportó incidencias en esta categoría."));
        for (const [findings, prefix] of [[failures, "Incumplimiento"], [unknown, "No concluyente"]]) {
          const list = element("ul", "");
          for (const finding of findings) {
            for (const evidence of finding.evidence || []) {
              const location = evidence.page === null ? "Documento" : `Página ${evidence.page}`;
              list.append(element("li", "", `${prefix} · ${location}: ${evidence.description}`));
            }
          }
          if (list.childNodes.length) card.append(list);
        }
        results.append(card);
      }
      results.hidden = false;
      results.focus();
    }

    input.addEventListener("change", () => chooseFile(input.files));
    query("remove").addEventListener("click", () => {
      if (busy) return;
      ++selectionVersion; file = null; input.value = "";
      query("file-row").hidden = true; clearResults(); notify("Selecciona un PDF para continuar."); update();
    });
    select.addEventListener("change", () => { clearResults(); update(); });
    const dropzone = query("dropzone");
    for (const eventName of ["dragenter", "dragover"]) dropzone.addEventListener(eventName, (event) => { event.preventDefault(); if (!busy) dropzone.classList.add("fv-dragover"); });
    for (const eventName of ["dragleave", "drop"]) dropzone.addEventListener(eventName, (event) => { event.preventDefault(); dropzone.classList.remove("fv-dragover"); });
    dropzone.addEventListener("drop", (event) => chooseFile(event.dataTransfer.files));

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (busy || !file || !token || !select.value) { notify("Selecciona un PDF, las reglas y completa el CAPTCHA.", true); return; }
      busy = true; update(); clearResults();
      query("fields").disabled = true;
      submit.textContent = "Verificando…";
      notify("Analizando el documento. Esta operación puede tardar unos momentos.");
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 150000);
      const data = new FormData();
      data.append("file", file); data.append("ruleset", select.value); data.append("captcha_token", token);
      try {
        const response = await fetch(`${base}/verify`, { method: "POST", body: data, signal: controller.signal, credentials: "same-origin" });
        let report;
        try { report = await response.json(); } catch { throw new Error("El servicio devolvió una respuesta no válida."); }
        if (!response.ok) throw new Error(report.error || "No se pudo verificar el documento.");
        render(report); notify("Revisión completada.");
      } catch (error) {
        notify(error.name === "AbortError" ? "La revisión tardó demasiado. Inténtalo nuevamente." : error instanceof TypeError ? "No se pudo conectar con el servicio. Revisa tu conexión e inténtalo nuevamente." : error.message, true);
      } finally {
        clearTimeout(timer); busy = false; token = "";
        query("fields").disabled = false; submit.textContent = "Verificar documento →";
        if (widgetId !== undefined) window.turnstile.reset(widgetId);
        update();
      }
    });

    async function connect() {
      query("retry").hidden = true;
      try {
        const response = await fetch(`${base}/config`, { signal: AbortSignal.timeout(15000), credentials: "same-origin" });
        if (!response.ok) throw new Error("El servicio no está disponible. Inténtalo nuevamente.");
        const settings = await response.json();
        if (!settings.rulesets?.length || !settings.max_file_bytes || !settings.turnstile_site_key) throw new Error("La configuración del servicio no está disponible.");
        config = settings;
        select.replaceChildren();
        for (const profile of config.rulesets) {
          const option = element("option", "", profile.label); option.value = profile.id; select.append(option);
        }
        select.disabled = false;
        query("size-hint").textContent = `Un archivo PDF de hasta ${(config.max_file_bytes / 1048576).toFixed(0)} MiB.`;
        const turnstile = await loadTurnstile();
        if (widgetId !== undefined) turnstile.remove(widgetId);
        widgetId = turnstile.render(query("captcha"), {
          sitekey: config.turnstile_site_key, action: "verify-document", language: "es", theme: "light", size: "flexible",
          callback: (value) => { token = value; update(); },
          "expired-callback": () => { token = ""; notify("El CAPTCHA venció. Complétalo nuevamente."); update(); },
          "error-callback": () => { token = ""; notify("No se pudo completar el CAPTCHA. Inténtalo nuevamente.", true); update(); },
        });
        notify("Selecciona un documento para comenzar.");
      } catch (error) {
        config = null; token = ""; select.disabled = true;
        notify(error instanceof TypeError ? "No se pudo conectar con el servicio." : error.message, true);
        query("retry").hidden = false;
      }
      update();
    }
    query("retry").addEventListener("click", connect);
    await connect();
  }

  window.FormatoSEP = { mount };
  document.querySelectorAll("[data-formatosep-app]").forEach(mount);
})();
