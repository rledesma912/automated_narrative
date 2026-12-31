/**
 * «Las imágenes del video» (Spec-610 §3.7.2, Spec-900 C3): qué va en pantalla mientras se lee,
 * en orden, con los textos para pedir cada imagen. Todo se guarda solo.
 */
(function () {
  "use strict";

  const V = window.ForgeVideo;
  const T = window.ForgeTiempos;
  const { $, esc, S, parrafos, seg, segRango, cambio, inicios, botonPdf, icons, guardar, copiar } = V;

  const TIPOS = ["imagen", "animacion", "video"];
  // Nombres de clase literales: Tailwind no ve las armadas con `${…}`.
  const COLOR = {
    imagen: "bg-forge-tipo-imagen",
    animacion: "bg-forge-tipo-animacion",
    video: "bg-forge-tipo-video",
    calabaza: "bg-forge-tipo-calabaza",
  };
  const PLURAL = { imagen: ["imagen", "imágenes"], animacion: ["animación", "animaciones"], video: ["video", "videos"] };

  function renderResumen() {
    const s = S();
    const cuenta = (t) => s.momentos.filter((m) => m.tipo === t).length;
    $("[data-resumen]").innerHTML = `
      <span class="font-serif text-xl">${s.momentos.length} momentos</span>
      <span class="text-sm text-forge-muted flex flex-wrap gap-3">${TIPOS.map((t) => `<span class="inline-flex items-center gap-1"><i class="tipo-punto ${COLOR[t]}"></i>${cuenta(t)} ${PLURAL[t][cuenta(t) === 1 ? 0 : 1]}</span>`).join("")}</span>`;
  }

  function renderMapa() {
    const s = S();
    const { porParrafo, finRelato } = inicios();
    const introS = seg(s.calabaza.intro);
    const outroS = seg(`${s.calabaza.outro} ${s.cierre_fijo || ""}`);
    const total = finRelato + outroS;
    const m = s.momentos[V.page.momSel];
    const ini = porParrafo[`${m.acto}:${m.desde}`] ?? 0;
    const dur = segRango(m.acto, m.desde, m.hasta);
    const pct = (x) => `${(x / Math.max(total, 1)) * 100}%`;
    const tramo = (clase, ancho, contenido, extra = "") =>
      `<span class="relative block h-full ${clase}" style="width:${pct(ancho)}" ${extra}>${contenido}</span>`;
    const marcas = [];
    for (let t = 0; t < total; t += 120) marcas.push(`<span class="absolute -translate-x-1/2" style="left:${pct(t)}">${t / 60}′</span>`);
    $('[data-panel="mapa"]').innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-3">
        <p class="pista-forge"><i data-lucide="info"></i><span>Tocá un momento de la línea para ver qué va en pantalla mientras se lee. Al copiar el texto para pedir una imagen se le suma el estilo de todas.</span></p>
        ${botonPdf("mapa")}
      </div>
      <section class="card-forge !p-4 flex flex-col gap-2" aria-label="Línea de tiempo">
        <div class="flex h-11 gap-0.5 rounded-md overflow-hidden">
          ${tramo(COLOR.calabaza, introS, "", 'title="El intro de la Calabaza"')}
          ${s.momentos
            .map((x, i) => {
              const d = segRango(x.acto, x.desde, x.hasta);
              return `<button type="button" class="mapa-tramo ${COLOR[x.tipo]}" style="width:${pct(d)}" data-mom="${i}" aria-current="${i === V.page.momSel}" title="${i + 1}. ${esc(x.que_se_ve)}"><span class="mapa-tramo__num">${i + 1}</span></button>`;
            })
            .join("")}
          ${tramo(COLOR.calabaza, outroS, "", 'title="El outro de la Calabaza"')}
        </div>
        <div class="relative h-4 text-xs text-forge-muted tabular-nums">${marcas.join("")}</div>
        <div class="flex flex-wrap gap-4 text-xs text-forge-muted">${TIPOS.map((t) => `<span class="inline-flex items-center gap-1.5"><i class="tipo-punto ${COLOR[t]}"></i>${esc(s.tipos[t].nombre)}</span>`).join("")}<span class="inline-flex items-center gap-1.5"><i class="tipo-punto ${COLOR.calabaza}"></i>La Calabaza</span></div>
      </section>
      <div class="grid gap-4 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)] items-start">
        <section class="card-forge !p-5 flex flex-col gap-3 min-w-0">
          <span class="text-forge-muted-caps !tracking-[0.15em]">Mientras se lee · <span class="tabular-nums">${T.reloj(ini)} – ${T.reloj(ini + dur)}</span></span>
          ${cambio(m.acto) ? `<p class="nota-forge nota-forge--warning"><i data-lucide="alert-triangle" class="nota-forge__icono"></i><span>Este acto cambió de párrafos: este momento ya no coincide con el texto.</span></p>` : ""}
          <div class="prose-forge text-forge-muted flex flex-col gap-2">${parrafos(m.acto, m.desde, m.hasta).map((p) => `<p>${esc(p)}</p>`).join("")}</div>
        </section>
        <section class="card-forge !p-5 flex flex-col gap-4 min-w-0" data-ficha="${V.page.momSel}">
          <div class="flex flex-wrap items-baseline justify-between gap-2">
            <h3 class="font-serif text-xl">${V.page.momSel + 1}. ${esc(m.que_se_ve)}</h3>
            <span class="chip-forge tabular-nums">${dur} s</span>
          </div>
          <div class="flex flex-col gap-1.5 text-sm text-forge-muted">Qué va
            <span class="flex flex-wrap gap-1" role="group" aria-label="Qué va">${TIPOS.map((t) => `<button type="button" class="opcion-chica" data-tipo="${t}" aria-pressed="${m.tipo === t}"><i class="tipo-punto ${COLOR[t]}"></i> ${esc(s.tipos[t].nombre)}</button>`).join("")}</span>
            <span class="text-xs">${esc(s.tipos[m.tipo].se_genera_con)}</span>
          </div>
          ${campo("que_se_ve", "Qué se ve (para quien edita)", m.que_se_ve)}
          ${campoLargo("prompt_imagen", "Texto para pedir la imagen", m.prompt_imagen, "img")}
          ${m.tipo === "imagen" ? "" : campoLargo("prompt_movimiento", "Texto para pedir el movimiento", m.prompt_movimiento, "mov")}
          <div class="grid gap-4 sm:grid-cols-2">
            <label class="flex flex-col gap-1 text-sm text-forge-muted">Transición
              <select class="rounded-md border border-forge-border bg-forge-surface px-3 py-2 text-forge-text" data-campo="transicion">${s.transiciones.map((t) => `<option${t === m.transicion ? " selected" : ""}>${esc(t)}</option>`).join("")}</select>
            </label>
            ${campo("sonido", "Sonido", m.sonido)}
          </div>
          ${campo("lugar", "Lugar (para el nombre del archivo)", m.lugar)}
          <div class="flex flex-wrap justify-between gap-2 pt-3 border-t border-forge-border">
            ${V.page.momSel ? `<button type="button" class="btn-forge-outline-sm" data-mom="${V.page.momSel - 1}"><i data-lucide="arrow-left" class="w-4 h-4"></i> Anterior</button>` : "<span></span>"}
            ${V.page.momSel < s.momentos.length - 1 ? `<button type="button" class="btn-forge-outline-sm" data-mom="${V.page.momSel + 1}">Siguiente <i data-lucide="arrow-right" class="w-4 h-4"></i></button>` : ""}
          </div>
        </section>
      </div>`;
  }

  function campo(nombre, rotulo, valor) {
    return `<label class="flex flex-col gap-1 text-sm text-forge-muted">${rotulo}
      <input type="text" class="rounded-md border border-forge-border bg-forge-surface px-3 py-2 text-forge-text" data-campo="${nombre}" value="${esc(valor)}">
    </label>`;
  }

  function campoLargo(nombre, rotulo, valor, copiar) {
    return `<div class="flex flex-col gap-1 text-sm text-forge-muted">
      <div class="flex items-center justify-between gap-2"><label for="campo-${nombre}">${rotulo}</label>
        <button type="button" class="btn-forge-outline-sm" data-copiar="${copiar}"><i data-lucide="copy" class="w-4 h-4"></i> Copiar</button></div>
      <textarea id="campo-${nombre}" class="min-h-[6rem] rounded-md border border-forge-border bg-forge-surface px-3 py-2 font-mono text-sm text-forge-text" data-campo="${nombre}">${esc(valor)}</textarea>
    </div>`;
  }

  function click(e) {
    const b = e.target.closest("button");
    if (!b) return;
    const d = b.dataset;
    const i = V.page.momSel;
    const m = S().momentos[i];
    if (d.mom !== undefined) {
      V.page.momSel = Number(d.mom);
      renderMapa();
      return icons();
    }
    if (d.tipo) {
      m.tipo = d.tipo;
      renderMapa();
      renderResumen();
      icons();
      return guardar(`momento-tipo-${i}`, `/moments/${i + 1}`, { tipo: d.tipo });
    }
    if (d.copiar) return copiar(d.copiar === "img" ? `${S().estilo_imagen} ${m.prompt_imagen}` : m.prompt_movimiento, b);
  }

  function input(t, d) {
    if (!d.campo) return;
    const i = V.page.momSel;
    S().momentos[i][d.campo] = t.value;
    guardar(`momento-${d.campo}-${i}`, `/moments/${i + 1}`, { [d.campo]: t.value });
  }

  function iniciar() {
    V.page.momSel = 0;
    renderResumen();
    renderMapa();
  }

  V.registrar("imagenes", { iniciar, click, input });
})();
