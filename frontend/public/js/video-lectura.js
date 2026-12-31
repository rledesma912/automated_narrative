/**
 * «El texto para leer» (Spec-610 §3.7.2, Spec-900 C3): el relato en bloques cortos, con cómo se
 * lee, lo remarcado y las pausas; quién lee y cuánto dura el episodio. Todo se guarda solo.
 */
(function () {
  "use strict";

  const V = window.ForgeVideo;
  const T = window.ForgeTiempos;
  const M = window.ForgeMarcas;
  const { $, $$, esc, S, ppm, actoDe, parrafos, segRango, cambio, duracionTotal, botonPdf, icons, guardar } = V;

  const PAUSAS = [["ninguna", "Seguido"], ["corta", "Pausa corta"], ["larga", "Pausa larga"]];
  const NARRA = { mujer: "narra una mujer", hombre: "narra un hombre" };
  const palabrasDe = (b) => parrafos(b.acto, b.desde, b.hasta).flatMap((p) => p.split(/\s+/).filter(Boolean));

  function renderResumen() {
    const s = S();
    const propuesto = NARRA[s.narra];
    $("[data-resumen]").innerHTML = `
      <div class="flex flex-col gap-1.5">
        <span class="text-forge-muted-caps !tracking-[0.15em]">Quién lee</span>
        <span class="flex flex-wrap gap-1" role="group" aria-label="Quién lee">${s.lectores
          .map((n) => `<button type="button" class="opcion-chica" data-lector="${esc(n)}" aria-pressed="${n === s.lector}">${esc(n)}</button>`)
          .join("")}</span>
        <span class="text-xs text-forge-muted">${propuesto ? `Lo propuso la IA porque ${propuesto}.` : "La IA no supo si narra una mujer o un hombre: elegí vos."}</span>
      </div>
      <div class="flex flex-col gap-1">
        <span class="text-forge-muted-caps !tracking-[0.15em]">Todo el video</span>
        <span class="font-serif text-xl tabular-nums" data-resumen-duracion>≈ ${T.largo(duracionTotal())}</span>
        <span class="text-xs text-forge-muted">con la Calabaza, a ${ppm()} palabras por minuto</span>
      </div>`;
  }

  function textoBloque(b, i) {
    const marcadas = new Set();
    b.marcas.forEach((m) => {
      for (let k = m.desde_palabra; k <= m.hasta_palabra; k++) marcadas.add(k);
    });
    let k = 0;
    return parrafos(b.acto, b.desde, b.hasta)
      .map((p) => {
        const ws = p.split(/\s+/).filter(Boolean);
        let html = "";
        let abierto = false;
        ws.forEach((w, j) => {
          const m = marcadas.has(k);
          if (m && !abierto) {
            html += `${j ? " " : ""}<span class="remarcado">`;
            abierto = true;
          } else if (!m && abierto) {
            html += "</span> ";
            abierto = false;
          } else if (j) html += " ";
          html += `<span class="palabra-video" data-b="${i}" data-k="${k}">${esc(w)}</span>`;
          k++;
        });
        return `<p>${html}${abierto ? "</span>" : ""}</p>`;
      })
      .join("");
  }

  function frases(b) {
    const palabras = palabrasDe(b);
    return b.marcas.map((m) => ({ ...m, texto: palabras.slice(m.desde_palabra, m.hasta_palabra + 1).join(" ") || m.texto }));
  }

  function renderGuion() {
    const s = S();
    const acto = actoDe(V.page.actoSel);
    const indices = s.bloques.map((b, i) => [b, i]).filter(([b]) => b.acto === acto.number);
    const segActo = T.segundos(T.palabras(acto.parrafos.join(" ")), ppm());
    const nums = V.page.actos.map((a) => a.number);
    const pos = nums.indexOf(acto.number);
    const prev = V.page.actos[pos - 1];
    const next = V.page.actos[pos + 1];
    $('[data-panel="guion"]').innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-3">
        <p class="pista-forge"><i data-lucide="info"></i><span>Lo que lee ${esc(s.lector || "quien elijas")}, en bloques cortos. Tocá una palabra para remarcarla, o arrastrá sobre varias para remarcar una frase. Las palabras se cambian en «Corregir el relato».</span></p>
        ${botonPdf("guion")}
      </div>
      <div class="grid gap-4 lg:grid-cols-[13rem_minmax(0,1fr)_15rem] items-start">
        <nav class="card-forge !p-2 flex lg:flex-col gap-1 overflow-x-auto" aria-label="Actos">${V.page.actos
          .map((a) => {
            const n = s.bloques.filter((b) => b.acto === a.number).length;
            const t = T.segundos(T.palabras(a.parrafos.join(" ")), ppm());
            return `<button type="button" class="corregir-acto text-left rounded-lg px-3 py-2 min-w-[9rem] lg:min-w-0" data-acto-guion="${a.number}" aria-current="${a.number === acto.number}"><span class="block text-sm font-medium">${a.number} · ${esc(a.name)}</span><span class="block text-xs tabular-nums opacity-80">${n} ${n === 1 ? "bloque" : "bloques"} · ${T.reloj(t)}</span></button>`;
          })
          .join("")}</nav>
        <div class="card-forge !p-5 flex flex-col gap-4 min-w-0">
          <h3 class="font-serif text-2xl text-forge-accent">Acto ${acto.number} · ${esc(acto.name)}</h3>
          ${cambio(acto.number) ? `<p class="nota-forge nota-forge--warning"><i data-lucide="alert-triangle" class="nota-forge__icono"></i><span>Este acto cambió de párrafos: los bloques ya no coinciden con el texto. Hay que volver a empezar el video.</span></p>` : ""}
          ${indices
            .map(
              ([b, i]) => `
            <article class="rounded-lg border border-forge-border bg-forge-bg p-4 flex flex-col gap-3" data-bloque="${i + 1}">
              <div class="flex flex-wrap items-baseline justify-between gap-2">
                <span class="text-forge-muted-caps !tracking-[0.15em]">Bloque ${i + 1}</span>
                <span class="chip-forge tabular-nums">${T.reloj(segRango(b.acto, b.desde, b.hasta))}</span>
              </div>
              <label class="flex flex-col gap-1 text-sm text-forge-muted">Cómo se lee
                <input type="text" class="rounded-md border border-forge-border bg-forge-surface px-3 py-2 text-forge-text" data-indicacion="${i}" value="${esc(b.indicacion)}">
              </label>
              <div class="prose-forge flex flex-col gap-3 select-text" data-texto-bloque="${i}">${textoBloque(b, i)}</div>
            </article>
            <div class="flex items-center gap-3 text-sm text-forge-muted" role="group" aria-label="Después del bloque ${i + 1}">
              <span class="flex-1 border-t border-dashed border-forge-border"></span>
              ${PAUSAS.map(([v, t]) => `<button type="button" class="opcion-chica" data-pausa="${i}" data-v="${v}" aria-pressed="${b.pausa === v}">${t}</button>`).join("")}
              <span class="flex-1 border-t border-dashed border-forge-border"></span>
            </div>`,
            )
            .join("")}
          <div class="flex flex-wrap justify-between gap-2 pt-3 border-t border-forge-border">
            ${prev ? `<button type="button" class="btn-forge-outline-sm" data-acto-guion="${prev.number}"><i data-lucide="arrow-left" class="w-4 h-4"></i> ${esc(prev.name)}</button>` : "<span></span>"}
            ${next ? `<button type="button" class="btn-forge-outline-sm" data-acto-guion="${next.number}">${esc(next.name)} <i data-lucide="arrow-right" class="w-4 h-4"></i></button>` : ""}
          </div>
        </div>
        <aside class="card-forge !p-4 flex flex-col gap-3 text-sm">
          <span class="text-forge-muted-caps !tracking-[0.15em]">Este acto</span>
          <span class="tabular-nums">${indices.length} bloques · ≈ ${T.largo(segActo)}</span>
          <span class="text-forge-muted-caps !tracking-[0.15em]">Remarcado</span>
          <div class="flex flex-wrap gap-1.5" data-frases>${
            indices.flatMap(([b, i]) => frases(b).map((f) => `<button type="button" class="opcion-chica" data-quitar="${i}" data-d="${f.desde_palabra}" data-h="${f.hasta_palabra}" title="Sacar el remarcado">${esc(f.texto)} ×</button>`)).join("") ||
            '<span class="text-forge-muted">Nada remarcado en este acto.</span>'
          }</div>
          <span class="text-forge-muted-caps !tracking-[0.15em]">En el PDF</span>
          <span class="text-forge-muted">Letra grande, un acto por hoja, «cómo se lee» en gris y las pausas como una línea.</span>
        </aside>
      </div>`;
  }

  function guardarMarcas(i, tramos) {
    const b = S().bloques[i];
    b.marcas = tramos.map(([d, h]) => ({ desde_palabra: d, hasta_palabra: h, texto: "" }));
    renderGuion();
    icons();
    guardar(`bloque-marcas-${i}`, `/blocks/${i + 1}`, { marcas: tramos }, (saved) => (b.marcas = saved.marcas));
  }

  const tramosDe = (b) => b.marcas.map((m) => [m.desde_palabra, m.hasta_palabra]);

  let ignorarClick = false;

  function click(e) {
    if (ignorarClick) {
      ignorarClick = false;
      return;
    }
    const palabra = e.target.closest(".palabra-video");
    if (palabra) {
      const i = Number(palabra.dataset.b);
      return guardarMarcas(i, M.alternarPalabra(tramosDe(S().bloques[i]), Number(palabra.dataset.k)));
    }
    const b = e.target.closest("button");
    if (!b) return;
    const d = b.dataset;
    if (d.actoGuion) {
      V.page.actoSel = Number(d.actoGuion);
      renderGuion();
      return icons();
    }
    if (d.lector !== undefined) {
      const nuevo = S().lector === d.lector ? null : d.lector;
      S().lector = nuevo;
      renderResumen();
      renderGuion();
      icons();
      return guardar("lector", "/reader", { lector: nuevo });
    }
    if (d.pausa !== undefined) {
      const i = Number(d.pausa);
      S().bloques[i].pausa = d.v;
      renderGuion();
      icons();
      return guardar(`bloque-pausa-${i}`, `/blocks/${i + 1}`, { pausa: d.v });
    }
    if (d.quitar !== undefined) {
      const i = Number(d.quitar);
      return guardarMarcas(i, M.alternarTramo(tramosDe(S().bloques[i]), Number(d.d), Number(d.h)));
    }
  }

  function input(t, d) {
    if (d.indicacion === undefined) return;
    const i = Number(d.indicacion);
    S().bloques[i].indicacion = t.value;
    guardar(`bloque-indicacion-${i}`, `/blocks/${i + 1}`, { indicacion: t.value });
  }

  /** Arrastrar sobre varias palabras de un bloque remarca (o saca) la frase. */
  function soltar() {
    const sel = getSelection();
    if (!sel || sel.isCollapsed) return;
    const tocadas = $$(".palabra-video").filter((el) => sel.containsNode(el, true));
    if (tocadas.length < 2) return;
    const i = Number(tocadas[0].dataset.b);
    const ks = tocadas.filter((el) => Number(el.dataset.b) === i).map((el) => Number(el.dataset.k));
    sel.removeAllRanges();
    ignorarClick = true;
    setTimeout(() => (ignorarClick = false), 0);
    guardarMarcas(i, M.alternarTramo(tramosDe(S().bloques[i]), Math.min(...ks), Math.max(...ks)));
  }

  function iniciar() {
    V.page.actoSel = (V.page.actos[0] && V.page.actos[0].number) || 1;
    renderResumen();
    renderGuion();
  }

  V.registrar("lectura", { iniciar, click, input, soltar });
})();
