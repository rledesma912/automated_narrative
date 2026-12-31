/**
 * Lo común de las páginas del video de una historia (Spec-900 C3): los datos, las cuentas, el
 * guardado automático, los avisos y los clics. Cada página trae su módulo y se anota con
 * `ForgeVideo.registrar(nombre, { iniciar, click, input, soltar })`; corre el de la página que
 * está abierta (`data-video data-pagina="lectura"`).
 *
 * Con hx-boost los scripts de la vista se ejecutan en cada visita: los listeners viven acá y se
 * suman una sola vez por pestaña. Si no, una copia vieja seguía guardando en la historia de antes.
 *
 * Usa ForgeTiempos, ForgeMarcas, ForgeGuardado, ForgeIaModal y ForgeConfirm.
 */
(function () {
  "use strict";

  if (window.ForgeVideo) {
    window.ForgeVideo.init();
    return;
  }

  const API = "/api/v1";
  const DEBOUNCE_MS = 800;
  const T = window.ForgeTiempos;
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  const modulos = {};
  const pending = new Map(); // clave → { timer, save, promise }
  let page = null;

  // ── Datos y cuentas ─────────────────────────────────────────────────────

  const S = () => page.script;
  const ppm = () => page.lectura.palabras_por_minuto;
  const actoDe = (n) => page.actos.find((a) => a.number === n) || { number: n, name: `Acto ${n}`, parrafos: [] };
  const parrafos = (acto, desde, hasta) => actoDe(acto).parrafos.slice(desde - 1, hasta);
  const seg = (texto) => T.segundos(T.palabras(texto), ppm());
  const segRango = (acto, desde, hasta) => T.segundos(T.palabras(parrafos(acto, desde, hasta).join(" ")), ppm());
  const cambio = (acto) => S().estado.estado === "cambiaron_parrafos" && S().estado.actos.includes(acto);

  /** Segundo del video en que empieza cada párrafo (después de la intro). */
  function inicios() {
    const out = {};
    let t = seg(S().calabaza.intro);
    page.actos.forEach((a) => {
      a.parrafos.forEach((p, i) => {
        out[`${a.number}:${i + 1}`] = t;
        t += seg(p);
      });
    });
    return { porParrafo: out, finRelato: t };
  }

  function duracionTotal() {
    const { finRelato } = inicios();
    return finRelato + seg(`${S().calabaza.outro} ${S().cierre_fijo || ""}`);
  }

  // ── Guardado automático ─────────────────────────────────────────────────

  /** Guarda un poco después del último cambio. La versión del relato queda fijada acá: si la
   *  persona cambia de página antes, se guarda igual en la que corresponde. */
  function guardar(key, path, body, alGuardar) {
    const narrativeId = page.narrativeId;
    const id = `${narrativeId} ${key}`;
    const entry = pending.get(id) || { timer: null, promise: Promise.resolve() };
    entry.save = async () => {
      const saved = await put(narrativeId, path, body);
      if (alGuardar) alGuardar(saved);
    };
    clearTimeout(entry.timer);
    entry.timer = setTimeout(() => run(id), DEBOUNCE_MS);
    pending.set(id, entry);
    window.ForgeGuardado.status("pending", "Sin guardar…");
  }

  function run(id) {
    const entry = pending.get(id);
    if (!entry) return Promise.resolve(true);
    clearTimeout(entry.timer);
    entry.timer = null;
    entry.promise = entry.promise.then(entry.save).then(
      () => true,
      () => false,
    );
    entry.promise.then(() => {
      if (pending.get(id) === entry && !entry.timer) pending.delete(id);
    });
    return entry.promise;
  }

  /** Guarda ya lo que falte. `false` si algo no se pudo guardar. */
  async function flushAll() {
    const todo = await Promise.all([...pending.keys()].map((k) => (pending.get(k).timer ? run(k) : pending.get(k).promise)));
    return todo.every((ok) => ok !== false);
  }

  async function put(narrativeId, path, body) {
    const G = window.ForgeGuardado;
    G.status("saving", "Guardando…");
    const resp = await fetch(`${API}/generated-narratives/${narrativeId}/video-script${path}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!resp.ok) {
      const detail = (await resp.json().catch(() => ({}))).detail;
      G.status("error", resp.status === 409 ? "No se guardó: la IA está trabajando en esta historia" : `No se guardó: ${detail || resp.status}`);
      throw new Error(String(resp.status));
    }
    G.status("ok", "Guardado");
    return resp.json();
  }

  // ── Avisos ──────────────────────────────────────────────────────────────

  function renderAvisos() {
    const box = $("[data-avisos-paquete]");
    if (!box) return;
    const notas = [];
    const e = S().estado;
    if (e.estado === "cambio_el_texto") {
      notas.push(["info", "history", "Corregiste el relato después de empezar el video. Acá ya se ve el texto nuevo; si cambiaste mucho, conviene volver a empezar."]);
    } else if (e.estado === "cambiaron_parrafos") {
      const actos = e.actos.map((n) => `${n} (${actoDe(n).name})`).join(", ");
      notas.push(["warning", "alert-triangle", `Cambió la cantidad de párrafos en ${e.actos.length === 1 ? "el acto" : "los actos"} ${actos}: las imágenes y el texto para leer ya no coinciden con el relato. Hay que volver a empezar el video.`]);
    }
    if (S().marcas_perdidas.length) {
      const lista = S().marcas_perdidas.map((m) => `«${esc(m.texto)}» (bloque ${m.bloque})`).join(", ");
      notas.push(["info", "highlighter", `Estas palabras remarcadas ya no están en el texto corregido y se sacaron: ${lista}.`]);
    }
    const detalle = page.root.dataset.rearmarDetalle; // sin él (la IA de ese largo apagada), solo el aviso
    const accion = e.estado !== "al_dia" && detalle ? ` <button type="button" class="nota-forge__accion" data-rearmar data-detalle="${esc(detalle)}">Volver a empezar</button>` : "";
    box.innerHTML = notas
      .map(([tipo, icono, texto], i) => `<p class="nota-forge nota-forge--${tipo}"><i data-lucide="${icono}" class="nota-forge__icono"></i><span>${texto}${i === 0 ? accion : ""}</span></p>`)
      .join("");
  }

  /** «Descargar PDF»: se arma al bajar con lo último guardado; sin él si cambiaron los
   *  párrafos de algún acto (el Core respondería 409). */
  function botonPdf(nombre) {
    if (S().estado.estado === "cambiaron_parrafos") {
      return `<span class="btn-forge-sm opacity-40 cursor-not-allowed" aria-disabled="true" title="Primero hay que volver a empezar el video: cambiaron los párrafos" data-pdf="${nombre}"><i data-lucide="download" class="w-4 h-4"></i> Descargar PDF</span>`;
    }
    return `<a class="btn-forge-sm" hx-boost="false" download href="${API}/generated-narratives/${page.narrativeId}/video-script/${nombre}.pdf" data-pdf="${nombre}"><i data-lucide="download" class="w-4 h-4"></i> Descargar PDF</a>`;
  }

  // ── Acciones comunes ────────────────────────────────────────────────────

  async function copiar(texto, boton) {
    try {
      await navigator.clipboard.writeText(texto);
      window.ForgeGuardado.status("ok", "Copiado");
    } catch {
      window.ForgeGuardado.status("error", "No se pudo copiar: seleccioná el texto a mano");
    }
    boton.blur();
  }

  async function volverAEmpezar(boton) {
    const ok = await window.ForgeConfirm.ask({
      title: "¿Volver a empezar el video?",
      message: boton.dataset.detalle,
      confirmLabel: "Volver a empezar",
    });
    if (!ok) return;
    await flushAll();
    const resp = await fetch(`${API}/stories/${page.storyId}/jobs`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kind: "video_script", narrative_id: page.narrativeId }),
    });
    if (resp.status !== 202) {
      window.ForgeGuardado.status("error", resp.status === 409 ? "La IA ya está trabajando en esta historia: esperá a que termine" : "No se pudo volver a empezar. Probá de nuevo.");
      return;
    }
    window.ForgeIaModal.open(await resp.json(), {
      titulo: "Empezando el video de nuevo…",
      detalle: "Escribe lo que dice la Calabaza en el intro y el outro, y lo que va en pantalla.",
      onDone: () => location.reload(),
    });
  }

  function icons() {
    if (window.lucide) window.lucide.createIcons();
  }

  // ── Eventos (una sola vez por pestaña) ──────────────────────────────────

  const viva = () => page && document.contains(page.root);
  const modulo = () => (viva() ? modulos[page.pagina] : null);

  // Con algo sin guardar, un link espera el guardado: la página siguiente ya lo muestra.
  document.addEventListener(
    "click",
    (e) => {
      const a = e.target.closest && e.target.closest("a[href]");
      if (!a || !pending.size || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      flushAll().then((ok) => {
        if (ok) a.click(); // si no se guardó, se queda acá con el error a la vista
      });
    },
    true,
  );

  document.addEventListener("click", (e) => {
    const m = modulo();
    if (!viva() || !e.target.closest) return;
    const rearmar = e.target.closest("[data-rearmar]");
    if (rearmar && !rearmar.disabled) return volverAEmpezar(rearmar);
    if (m && m.click) m.click(e);
  });
  document.addEventListener("input", (e) => {
    const m = modulo();
    if (m && m.input) m.input(e.target, e.target.dataset || {});
  });
  const soltar = () => {
    const m = modulo();
    if (m && m.soltar) m.soltar();
  };
  document.addEventListener("mouseup", soltar);
  document.addEventListener("touchend", () => setTimeout(soltar, 50));

  window.addEventListener("beforeunload", (e) => {
    if ([...pending.values()].some((p) => p.timer)) {
      flushAll();
      e.preventDefault();
    }
  });

  // ── Arranque ────────────────────────────────────────────────────────────

  /** Las direcciones de antes, con pestañas: `…/video#mapa`. */
  function linkViejo(root) {
    const destino = { "#guion": "lectura", "#mapa": "imagenes" }[location.hash];
    if (root.dataset.pagina !== "historia" || !destino) return false;
    location.replace(`${location.pathname.replace(/\/$/, "")}/${destino}`);
    return true;
  }

  function iniciarModulo() {
    const m = modulo();
    if (!m || page.iniciado) return;
    page.iniciado = true;
    if (m.iniciar) m.iniciar();
    icons();
  }

  function init() {
    const root = $("[data-video]");
    if (!root) {
      page = null;
      return;
    }
    if (linkViejo(root)) return;
    let data = {};
    try {
      data = JSON.parse(($("#video-datos") || {}).textContent || "{}");
    } catch {
      /* sin datos */
    }
    page = {
      root,
      pagina: root.dataset.pagina,
      storyId: root.dataset.storyId,
      narrativeId: root.dataset.narrativeId,
      script: data.script,
      actos: data.actos || [],
      lectura: data.lectura || { palabras_por_minuto: 150 },
      datos: data,
    };
    renderAvisos();
    iniciarModulo();
  }

  function registrar(nombre, m) {
    if (!modulos[nombre]) modulos[nombre] = m;
    if (page && page.pagina === nombre) iniciarModulo();
  }

  window.ForgeVideo = {
    init, registrar, flushAll, guardar, copiar, icons, botonPdf,
    $, $$, esc, S, ppm, actoDe, parrafos, seg, segRango, cambio, inicios, duracionTotal,
    get page() {
      return page;
    },
  };
  init();
})();
