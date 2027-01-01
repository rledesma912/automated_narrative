/**
 * El intro o el outro de la Calabaza, en cuatro pasos (Spec-900 §3.4; el trabajo es el de la
 * Spec-830): 1 lo que dice · 2 la voz · 3 las tomas, una frase por vez · 4 el video. Lo hace
 * Lucas sin nadie más.
 *
 * Se abre en el paso que sigue (`situacion.paso`, lo decide el Core) y hay un solo botón lleno:
 * lo que sigue. Los pasos largos son jobs (`calabaza_video`) con el modal de la IA; se reengancha
 * a uno en curso al recargar. Las funciones puras van en `puro` (Vitest).
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api.puro;
    return;
  }
  root.ForgeVideo.registrar("calabaza", api.modulo);
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const API = "/api/v1";
  const PLANO = { medio: "Plano medio", cerca: "Primer plano" };
  const PASOS = ["Lo que dice", "La voz", "Las tomas", "El video"];
  const AYUDA = {
    intro: "Presenta la historia, sin contar nada que no pase al principio. Unos 15 segundos.",
    outro: "Un chiste sobre lo que pasó y una última frase inquietante. Unos 25 segundos.",
  };
  const ETAPAS = {
    calabaza_voz: "Pidiendo la voz de la Calabaza…",
    esperando_gpu: "Esperando que se libere la compu de los videos…",
    calabaza_movimientos: "Eligiendo cómo se mueve en cada frase…",
    calabaza_guia: "Ensayando el movimiento de la frase {n} de {total}…",
    calabaza_tomas: "Haciendo las tomas de la frase {n} de {total}…",
    calabaza_armando: "Armando el video y el paquete para DaVinci…",
  };
  const TITULOS = {
    voz: ["Haciendo la voz…", "La compu de la voz lee lo que dice la Calabaza, frase por frase."],
    tomas: ["Haciendo las tomas…", "Los videos de la Calabaza, frase por frase."],
    toma: ["Haciendo otra toma…", "Una toma nueva para esta frase. Las otras no se tocan."],
    armar: ["Armando el video…", "Junta las tomas que elegiste con la voz, el título y los efectos."],
  };

  // ── puras ──────────────────────────────────────────────────────────────

  function segundos(s) {
    return `${(Math.round(s * 10) / 10).toLocaleString("es-AR")} s`;
  }

  function tarda(s) {
    if (!s) return "";
    const min = Math.round(s / 60);
    return min >= 1 ? `≈ ${min} min` : "menos de un minuto";
  }

  const letra = (i) => String.fromCharCode(65 + i);

  // Sin frases (la voz salió, pero no se llegó a elegir cómo se mueve), también falta hacerlas.
  const faltanTomas = (v) => v.faltan_tomas > 0 || v.tramos_sin_tomas > 0 || v.tramos.length === 0;
  const hayTomas = (v) => v.texto_al_dia && v.tramos.some((t) => t.tomas.length > 0);

  /** Spec-910: ¿cada frase ya tiene su movimiento? Se miran y se cambian antes de las tomas. */
  const hayMovimientos = (v) => !!v.texto_al_dia && v.tramos.length > 0 && v.tramos.every((t) => t.movimiento);

  /** Los que puede hacer una frase: primero el suyo, después los libres y al final los que ya
   *  usa otra (se pueden repetir, pero se nota). */
  function paraElegir(v, i) {
    const t = v.tramos[i];
    const deOtras = new Map();
    v.tramos.forEach((x, k) => {
      if (k !== i && x.movimiento && !deOtras.has(x.movimiento.clave)) deOtras.set(x.movimiento.clave, k + 1);
    });
    const peso = (m) => (m.clave === t.movimiento.clave ? 0 : deOtras.has(m.clave) ? 2 : 1);
    return v.movimientos
      .filter((m) => m.clave === t.movimiento.clave || t.posibles.includes(m.clave))
      .map((m) => ({ ...m, frase: deOtras.get(m.clave) || null }))
      .sort((a, b) => peso(a) - peso(b));
  }

  /** Spec-920: ¿lo escrito se pasa de lo que conviene? `tope`, en palabras, viene del Core. */
  const quedoLargo = (texto, tope) => !!tope && texto.split(/\s+/).filter(Boolean).length > tope;

  /** Cuál de las versiones propuestas es la que está puesta; `null` si se cambió a mano. */
  const versionPuesta = (calabaza) =>
    Object.keys(calabaza.outros || {}).find((k) => calabaza.outros[k] === calabaza.outro.trim()) || null;

  function puedeArmar(v) {
    return v.texto_al_dia && v.tramos.length > 0 && v.faltan_elegir === 0 && v.tramos_sin_tomas === 0;
  }

  /** ¿Se puede abrir el paso? El 1, siempre; el armado de antes se sigue pudiendo bajar. */
  function sePuede(v, paso) {
    if (paso === 1) return true;
    if (paso === 2) return !!v.texto_al_dia;
    if (paso === 3) return hayTomas(v) || hayMovimientos(v);
    return puedeArmar(v) || !!v.armado;
  }

  /** ¿Ya está hecho? Lo que queda antes del que sigue, y todo si está listo. */
  function hecho(v, paso) {
    return v.situacion.clave === "listo" || (v.situacion.clave !== "sin_texto" && paso < v.situacion.paso);
  }

  /** La próxima frase sin toma elegida, dando la vuelta desde `desde` (un índice). -1 si no hay. */
  function proximaSinElegir(tramos, desde) {
    for (let k = 1; k <= tramos.length; k++) {
      const i = (desde + k) % tramos.length;
      if (tramos[i].elegida == null) return i;
    }
    return -1;
  }

  // ── la página ──────────────────────────────────────────────────────────

  const V = () => window.ForgeVideo;
  const P = () => V().page;
  const datos = () => P().datos.calabaza[P().cual];
  const NOMBRE = () => P().cual; // «intro» | «outro»
  const icono = (n) => `<i data-lucide="${n}" class="w-4 h-4"></i>`;
  const pista = (texto, i = "info") => `<p class="pista-forge"><i data-lucide="${i}"></i><span>${texto}</span></p>`;
  const nota = (tipo, texto) =>
    `<p class="nota-forge nota-forge--${tipo}"><i data-lucide="${tipo === "warning" ? "alert-triangle" : "info"}" class="nota-forge__icono"></i><span>${texto}</span></p>`;
  const lleno = (attrs, texto, extra = "") => `<button type="button" class="btn-forge-sm" ${attrs}>${texto}${extra}</button>`;
  const borde = (attrs, texto) => `<button type="button" class="btn-forge-outline-sm disabled:opacity-40 disabled:cursor-not-allowed" ${attrs}>${texto}</button>`;
  const tiempo = (s) => `<span class="text-sm text-forge-muted">Tarda ${tarda(s)}.</span>`;
  const fila = (...x) => `<div class="flex flex-wrap items-center gap-3">${x.filter(Boolean).join("")}</div>`;

  function barra(v) {
    return `<nav aria-label="Pasos"><ol class="pasos-forge flex-wrap">${PASOS.map((nombre, i) => {
      const n = i + 1;
      const actual = n === P().paso;
      const clase = actual ? "actual" : sePuede(v, n) ? "link" : "no";
      const dentro = `<span class="pasos-forge__numero">${hecho(v, n) ? "✓" : n}</span><span>${nombre}</span>`;
      const paso = clase === "link"
        ? `<button type="button" class="pasos-forge__paso pasos-forge__paso--link" data-cal-ir="${n}">${dentro}</button>`
        : `<span class="pasos-forge__paso pasos-forge__paso--${clase}" ${actual ? 'aria-current="step"' : ""}>${dentro}</span>`;
      return `<li class="flex items-center gap-1">${paso}${n < PASOS.length ? '<span class="pasos-forge__linea" aria-hidden="true"></span>' : ""}</li>`;
    }).join("")}</ol></nav>`;
  }

  const VERSIONES = { publico: "Se ríe del público", consejo: "Da un consejo" };
  const IDEAL = { intro: 15, outro: 25 };

  /** Las dos versiones del outro que propuso la IA. Las de antes de la Spec-920 no traen. */
  function versiones() {
    const { esc, S } = V();
    const c = S().calabaza;
    if (NOMBRE() !== "outro" || Object.keys(c.outros || {}).length < 2) return "";
    const puesta = versionPuesta(c);
    const tarjetas = Object.entries(c.outros)
      .map(
        ([k, texto]) => `<label class="opcion-forge">
          <input type="radio" class="peer sr-only" name="version-outro" value="${k}" data-cal-version ${k === puesta ? "checked" : ""}>
          <span class="opcion-forge__caja h-full"><span class="flex flex-col gap-2 min-w-0">
            <span class="font-medium">${VERSIONES[k] || k}</span>
            <span class="prose-forge text-base">${esc(texto)}</span>
          </span></span></label>`,
      )
      .join("");
    return `<fieldset class="flex flex-col gap-3">
      <legend class="mb-3 text-forge-muted">Hay dos para elegir. ¿Cuál te gusta más?</legend>
      <div class="grid gap-3 md:grid-cols-2">${tarjetas}</div>
    </fieldset>`;
  }

  function avisoLargo(texto) {
    const cual = NOMBRE();
    if (!quedoLargo(texto, (V().S().calabaza_tope || {})[cual])) return "";
    return nota("warning", `Quedó largo: dura ≈ ${V().seg(texto)} s y lo ideal son unos ${IDEAL[cual]}. Si lo acortás ahora, también se hace más rápido.`);
  }

  const cuentaTexto = (t) => `${window.ForgeTiempos.palabras(t)} palabras · ≈ ${V().seg(t)} s`;

  function paso1(v) {
    const { esc, S } = V();
    const cual = NOMBRE();
    const texto = S().calabaza[cual];
    const cierre = cual === "outro" && S().cierre_fijo
      ? `<div class="rounded-lg border border-dashed border-forge-border px-4 py-3 text-sm text-forge-muted"><span class="text-forge-muted-caps !tracking-[0.15em]">Después, siempre igual</span><br>${esc(S().cierre_fijo)}</div>`
      : "";
    return `
      ${v.hay_voz && !v.texto_al_dia ? nota("warning", "Cambiaste lo que dice la Calabaza. Se rehace solo lo de las frases que cambiaron; las demás se quedan con la toma que elegiste.") : ""}
      ${versiones()}
      <label class="text-forge-muted" for="calabaza-${cual}">${versiones() ? "Y si querés, cambiale lo que quieras." : "Leelo y cambiá lo que quieras."} ${AYUDA[cual]}</label>
      <textarea id="calabaza-${cual}" class="prose-forge w-full min-h-[8rem] max-h-[34vh] overflow-y-auto rounded-lg border border-forge-border bg-forge-bg px-4 py-3" data-calabaza="${cual}">${esc(texto)}</textarea>
      <span class="text-sm text-forge-muted tabular-nums" data-calabaza-dato>${cuentaTexto(texto)}</span>
      <div data-cal-largo role="status">${v.texto_al_dia ? "" : avisoLargo(texto)}</div>
      ${cierre}
      ${fila(lleno("data-cal-voz", v.texto_al_dia ? "Seguir" : "Está bien, hacer la voz"), v.texto_al_dia ? "" : tiempo(v.estimado.voz), borde("data-cal-copiar", `${icono("copy")} Copiar el texto`))}`;
  }

  function paso2(v) {
    const { esc } = V();
    if (hayMovimientos(v) && !hayTomas(v)) {
      return `
      <p class="text-forge-muted">Escuchala. Si algo suena raro, cambiá el texto y hacela de nuevo.</p>
      ${fila(`<audio controls preload="metadata" src="${esc(v.voz)}" class="max-w-full"></audio>`, `<span class="text-sm text-forge-muted">Dura ${segundos(v.voz_segundos)}</span>`)}
      ${fila(lleno('data-cal-ir="3"', "Me gusta, seguir"), borde('data-cal-ir="1"', "Cambiar lo que dice"))}
      ${pista("Ahora vas a ver cómo se mueve la Calabaza en cada frase.")}`;
    }
    const sigue = faltanTomas(v)
      ? fila(lleno('data-cal-paso="tomas"', hayTomas(v) ? "Seguir haciendo las tomas" : "Me gusta, hacer las tomas"), borde('data-cal-ir="1"', "Cambiar lo que dice"), tiempo(v.estimado.tomas))
      : fila(lleno('data-cal-ir="3"', "Ver las tomas"), borde('data-cal-ir="1"', "Cambiar lo que dice"));
    return `
      <p class="text-forge-muted">Escuchala. Si algo suena raro, cambiá el texto y hacela de nuevo.</p>
      ${fila(`<audio controls preload="metadata" src="${esc(v.voz)}" class="max-w-full"></audio>`, `<span class="text-sm text-forge-muted">Dura ${segundos(v.voz_segundos)}</span>`)}
      ${sigue}
      ${faltanTomas(v) ? pista("Las tomas son los videos de la Calabaza diciendo cada frase.") : ""}`;
  }

  function tomaHtml(t, x, i, boton) {
    const { esc } = V();
    const elegida = t.elegida === x.semilla;
    const elegir = (boton === "lleno" ? lleno : borde)(`data-cal-elegir="${x.semilla}"`, "Me quedo con esta");
    return `<figure class="flex flex-col gap-3 rounded-lg border ${elegida ? "border-forge-accent" : "border-forge-border"} p-3">
      <video class="w-full rounded" controls preload="metadata" src="${esc(x.url)}"></video>
      <figcaption class="flex flex-wrap items-center justify-between gap-2">
        <span class="font-medium">Toma ${letra(i)}</span>
        ${elegida ? '<span class="chip-forge chip-forge--cumple">La elegida</span>' : elegir}
      </figcaption>
      ${x.sirve ? "" : pista(x.violeta ? "La boca le brilla por dentro. Mirala igual: si no va, pedí otra." : "La cámara se acerca o la Calabaza se corre. Mirala igual: si no va, pedí otra.")}
    </figure>`;
  }

  // Se mueven solas, salvo que la persona haya pedido menos movimiento.
  const previa = (m, clase) => {
    const quieta = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
    return `<video class="${clase} rounded bg-forge-neutral-bg" src="${V().esc(m.vista)}" muted loop playsinline ${quieta ? "controls" : "autoplay"} aria-label="Cómo es «${V().esc(m.nombre)}»"></video>`;
  };

  /** Los movimientos que puede hacer la frase abierta. */
  function lista(v, i) {
    const { esc } = V();
    const t = v.tramos[i];
    const tarjetas = paraElegir(v, i)
      .map((m) => {
        const suyo = m.clave === t.movimiento.clave;
        return `<label class="opcion-forge">
          <input type="radio" class="peer sr-only" name="movimiento-${t.n}" value="${m.clave}" data-cal-movimiento="${i}" ${suyo ? "checked" : ""}>
          <span class="opcion-forge__caja h-full"><span class="flex flex-col gap-2 min-w-0 w-full">
            ${previa(m, "w-full")}
            <span class="font-medium">${esc(m.nombre)}</span>
            ${m.frase ? `<span class="text-sm text-forge-muted">Ya está en la frase ${m.frase}</span>` : ""}
          </span></span></label>`;
      })
      .join("");
    return `<fieldset class="flex flex-col gap-3 rounded-lg border border-forge-border p-4" data-cal-lista="${i}">
      <legend class="px-1 font-medium">¿Cómo se mueve en la frase ${i + 1}?</legend>
      ${t.tomas.length ? pista(`Si lo cambiás, a esta frase hay que hacerle la toma de nuevo (${tarda(v.estimado.toma)}).`) : ""}
      <div class="grid gap-3 grid-cols-2 lg:grid-cols-3">${tarjetas}</div>
      ${fila(borde(`data-cal-cambiar="${i}"`, "Cerrar"))}
    </fieldset>`;
  }

  /** Spec-910: antes de las tomas, qué hace en cada frase. Cambiarlo acá no cuesta nada. */
  function movimientos(v) {
    const { esc } = V();
    const filas = v.tramos
      .map(
        (t, i) => `<li class="flex flex-col gap-3 border-t border-forge-border pt-4" data-cal-fila="${i}">
          <div class="flex flex-wrap items-center gap-4">
            ${previa(t.movimiento, "w-40 shrink-0")}
            <div class="flex flex-1 min-w-[14rem] flex-col gap-1">
              <span class="text-sm text-forge-muted">Frase ${i + 1} · ${PLANO[t.plano] || t.plano}</span>
              <span class="prose-forge">«${esc(t.texto)}»</span>
              <span class="font-medium" data-cal-nombre>${esc(t.movimiento.nombre)}</span>
            </div>
            ${P().lista === i ? "" : borde(`data-cal-cambiar="${i}" aria-label="Cambiar el movimiento de la frase ${i + 1}"`, "Cambiar")}
          </div>
          ${P().lista === i ? lista(v, i) : ""}
        </li>`,
      )
      .join("");
    return `
      <p class="text-forge-muted">Así se va a mover la Calabaza en cada frase. Si alguno no te gusta, cambialo ahora: después hay que hacer la toma de nuevo.</p>
      ${fila(lleno('data-cal-paso="tomas"', "Hacer las tomas"), tiempo(v.estimado.tomas))}
      <ol class="flex flex-col gap-4">${filas}</ol>`;
  }

  function paso3(v) {
    const { esc } = V();
    if (!hayTomas(v)) return movimientos(v);
    const n = v.tramos.length;
    P().frase = Math.min(Math.max(P().frase, 0), n - 1);
    const i = P().frase;
    const t = v.tramos[i];
    const faltan = faltanTomas(v);
    const todas = puedeArmar(v);
    // Un solo botón lleno: hacer las tomas que faltan; si están, elegir; con todas elegidas, seguir.
    const boton = faltan || todas ? "borde" : "lleno";
    const tira = v.tramos
      .map((x, k) => {
        const rotulo = `Frase ${k + 1}${x.elegida != null ? ", elegida" : ", sin elegir"}`;
        return `<button type="button" class="opcion-chica tabular-nums" data-cal-frase="${k}" aria-pressed="${k === i}" aria-label="${rotulo}" title="${rotulo}">${x.elegida != null ? "✓ " : ""}${k + 1}</button>`;
      })
      .join("");
    return `
      ${faltan ? `<div class="flex flex-col gap-3">${nota("info", "Todavía faltan tomas de algunas frases. Las que ya están no se pierden.")}${fila(lleno('data-cal-paso="tomas"', "Seguir haciendo las tomas"), tiempo(v.estimado.tomas))}</div>` : ""}
      ${todas ? fila(`<span class="text-forge-muted">Ya elegiste todas.</span>`, lleno('data-cal-ir="4"', "Seguir")) : ""}
      <div class="flex flex-wrap items-baseline justify-between gap-2">
        <h4 class="font-serif text-lg" data-cal-tramo="${t.n}">Frase ${i + 1} de ${n}</h4>
        <span class="text-sm text-forge-muted">${PLANO[t.plano] || t.plano} · ${segundos(t.dura)}${v.faltan_elegir ? ` · ${v.faltan_elegir === 1 ? "falta" : "faltan"} elegir ${v.faltan_elegir}` : ""}</span>
      </div>
      <p class="prose-forge">«${esc(t.texto)}»</p>
      ${t.movimiento ? fila(`<span class="text-forge-muted">Se mueve así: <strong class="text-forge-text" data-cal-nombre>${esc(t.movimiento.nombre)}</strong></span>`, P().lista === i ? "" : borde(`data-cal-cambiar="${i}"`, "Cambiar")) : ""}
      ${t.movimiento && P().lista === i ? lista(v, i) : ""}
      ${t.tomas.length ? `<div class="grid gap-4 sm:grid-cols-2">${t.tomas.map((x, k) => tomaHtml(t, x, k, boton)).join("")}</div>` : pista("Esta frase todavía no tiene tomas.")}
      ${t.tomas.length ? fila(`<span class="text-forge-muted">${t.tomas.length === 1 ? "¿No te gusta?" : "¿Ninguna te gusta?"}</span>`, borde("data-cal-otra", "Hacer otra toma"), tiempo(v.estimado.toma)) : ""}
      <div class="flex flex-wrap items-center justify-between gap-3 border-t border-forge-border pt-4">
        ${borde(`data-cal-frase="${i - 1}" ${i === 0 ? "disabled" : ""}`, `${icono("arrow-left")} Anterior`)}
        <span class="flex flex-wrap justify-center gap-1" role="group" aria-label="Las frases">${tira}</span>
        ${borde(`data-cal-frase="${i + 1}" ${i === n - 1 ? "disabled" : ""}`, `Siguiente ${icono("arrow-right")}`)}
      </div>`;
  }

  function paso4(v) {
    const { esc } = V();
    const a = v.armado;
    const listo = puedeArmar(v);
    const partes = [];
    if (!a) {
      partes.push(`<p class="text-forge-muted">Ya elegiste todas las tomas. Falta juntarlas con la voz, el título y los efectos.</p>`);
      partes.push(fila(lleno('data-cal-paso="armar"', "Armar el video", ""), tiempo(v.estimado.armar)));
      return partes.join("");
    }
    if (!a.al_dia) {
      partes.push(nota("warning", "Cambiaste algo desde que lo armaste: este es el de antes."));
      partes.push(
        listo
          ? fila(lleno('data-cal-paso="armar"', "Armarlo de nuevo"), tiempo(v.estimado.armar))
          : fila(lleno(`data-cal-ir="${v.situacion.paso === 4 ? 3 : v.situacion.paso}"`, `Seguir con «${PASOS[(v.situacion.paso === 4 ? 3 : v.situacion.paso) - 1]}»`)),
      );
    }
    const bajar = a.al_dia ? "btn-forge-sm" : "btn-forge-outline-sm";
    const otra = NOMBRE() === "intro" ? "outro" : "intro";
    const faltaOtra = a.al_dia && P().datos.calabaza[otra].situacion.clave !== "listo";
    // Los botones van arriba: con el video primero quedaban fuera de la pantalla.
    partes.push(`<div class="flex flex-wrap gap-3">
        ${a.zip ? `<a class="${bajar}" hx-boost="false" download href="${esc(a.zip)}" data-cal-zip>${icono("download")} Descargar para DaVinci</a>` : ""}
        <a class="btn-forge-outline-sm" hx-boost="false" download href="${esc(a.mp4)}" data-cal-mp4>${icono("download")} Descargar .mp4</a>
        ${a.al_dia ? borde('data-cal-paso="armar"', "Armarlo de nuevo") : ""}
      </div>
      <video class="w-full max-w-2xl rounded-lg border border-forge-border" controls preload="metadata" src="${esc(a.mp4)}"></video>
      ${pista(`Dura ${segundos(a.segundos)}. El paquete para DaVinci trae el proyecto para importar, las tomas, la voz aparte y un LEEME con los pasos.`)}`);
    if (faltaOtra) partes.push(`<p class="border-t border-forge-border pt-4"><a class="text-forge-accent hover:underline underline-offset-4" href="${esc(P().datos.base)}/video/${otra}">Ahora, el ${otra} →</a></p>`);
    return partes.join("");
  }

  function pintar() {
    const caja = V().$("[data-cal-pantalla]");
    if (!caja) return;
    const v = datos();
    if (!sePuede(v, P().paso)) P().paso = v.situacion.paso;
    caja.innerHTML = `${barra(v)}
      <section class="bg-forge-surface border border-forge-border p-6 flex flex-col gap-5" data-cal-abierto="${P().paso}" aria-label="${PASOS[P().paso - 1]}">
        ${[paso1, paso2, paso3, paso4][P().paso - 1](v)}
      </section>`;
    const area = V().$("[data-calabaza]", caja);
    if (area) alto(area);
    V().icons();
  }

  function alto(area) {
    area.style.height = "auto";
    area.style.height = `${area.scrollHeight + 4}px`;
  }

  /** Abre un paso; el 3, en la primera frase sin elegir. */
  function ir(paso) {
    P().paso = paso;
    P().lista = -1;
    if (paso === 3) P().frase = Math.max(0, proximaSinElegir(datos().tramos, -1));
    pintar();
    V().$("main").scrollTo({ top: 0 });
  }

  /** Vuelve a pedir en qué anda. `sigue`: abre el paso que sigue. */
  async function cargar(sigue) {
    const pagina = P();
    const resp = await fetch(`${API}/generated-narratives/${pagina.narrativeId}/calabaza`);
    if (!resp.ok || P() !== pagina) return;
    pagina.datos.calabaza = await resp.json();
    if (sigue) ir(datos().situacion.paso);
    else pintar();
  }

  const aviso = (tipo, texto) => window.ForgeGuardado.status(tipo, texto);

  function abrirModal(job) {
    const paso = (job.params || {}).paso;
    const [titulo, detalle] = TITULOS[paso] || TITULOS.tomas;
    window.ForgeIaModal.open(job, {
      titulo,
      detalle,
      etapas: ETAPAS,
      salir: { texto: "Salir y volver más tarde", href: "/video" },
      // «Otra toma» se queda en su frase; lo demás abre el paso que sigue.
      onDone: () => cargar(paso !== "toma"),
      onFail: () => cargar(false),
    });
  }

  async function lanzar(paso, tramo) {
    // Lo escrito se guarda antes: si no, la voz salía con el texto anterior.
    if (!(await V().flushAll())) return;
    const resp = await fetch(`${API}/stories/${P().storyId}/jobs`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kind: "calabaza_video", narrative_id: P().narrativeId, cual: NOMBRE(), paso, tramo: tramo || null }),
    });
    if (resp.status === 202) return abrirModal(await resp.json());
    if (resp.status === 409) return aviso("error", "Ya hay algo trabajando en esta historia: esperá que termine");
    const err = await resp.json().catch(() => ({}));
    aviso("error", typeof err.detail === "string" ? err.detail : "No se pudo empezar. Probá de nuevo.");
  }

  async function hacerLaVoz() {
    if (!(await V().flushAll())) return;
    await cargar(false); // con lo recién guardado: ¿la voz es de este texto?
    const v = datos();
    if (!v.hay_texto) return aviso("error", "Primero escribí lo que dice la Calabaza");
    if (v.texto_al_dia) return ir(2);
    await lanzar("voz");
  }

  async function pedirPaso(paso) {
    if (paso === "tomas") {
      const ok = await window.ForgeConfirm.ask({
        title: `¿Hacer las tomas del ${NOMBRE()}?`,
        message: `Tarda ${tarda(datos().estimado.tomas)}. Mientras tanto la compu de los videos no puede hacer miniaturas.`,
        confirmLabel: "Hacer las tomas",
        icon: "escribir",
        note: "Podés cerrar la página: sigue sola y las tomas quedan acá.",
      });
      if (!ok) return;
    }
    await lanzar(paso);
  }

  async function otraToma() {
    const ok = await window.ForgeConfirm.ask({
      title: `¿Otra toma para la frase ${P().frase + 1}?`,
      message: `Tarda ${tarda(datos().estimado.toma)}. Las tomas que ya tiene se quedan.`,
      confirmLabel: "Hacer otra",
      icon: "escribir",
    });
    if (ok) await lanzar("toma", datos().tramos[P().frase].n);
  }

  async function elegir(semilla) {
    const pagina = P();
    const cual = NOMBRE();
    const faltaban = datos().faltan_elegir;
    const resp = await fetch(`${API}/generated-narratives/${pagina.narrativeId}/calabaza/${cual}/tramos/${datos().tramos[pagina.frase].n}/elegida`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ semilla }),
    });
    if (P() !== pagina) return;
    if (!resp.ok) return aviso("error", resp.status === 409 ? "Esperá que termine lo que se está haciendo" : "No se pudo elegir. Probá de nuevo.");
    pagina.datos.calabaza[cual] = await resp.json();
    aviso("ok", "Guardado");
    const v = datos();
    const sigue = proximaSinElegir(v.tramos, pagina.frase);
    if (faltaban && sigue >= 0) pagina.frase = sigue;
    // La última que faltaba: al video. Si solo cambió una ya elegida, se queda mirando esa.
    if (faltaban && sigue < 0 && puedeArmar(v)) return ir(4);
    pintar();
  }

  /** «Cambiar»: otro movimiento para la frase. Las tomas del de antes no se borran. */
  async function cambiarMovimiento(i, clave) {
    const pagina = P();
    const cual = NOMBRE();
    const resp = await fetch(`${API}/generated-narratives/${pagina.narrativeId}/calabaza/${cual}/tramos/${datos().tramos[i].n}/movimiento`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ movimiento: clave }),
    });
    if (P() !== pagina) return;
    if (!resp.ok) {
      aviso("error", resp.status === 409 ? "Esperá que termine lo que se está haciendo" : "No se pudo cambiar. Probá de nuevo.");
      return pintar();
    }
    pagina.datos.calabaza[cual] = await resp.json();
    pagina.lista = -1;
    aviso("ok", "Guardado");
    pintar();
    const boton = V().$(`[data-cal-cambiar="${i}"]`);
    if (boton) boton.focus({ preventScroll: true });
  }

  /** Pasa al otro outro. Si lo había cambiado a mano, pregunta: eso se pierde. */
  async function elegirVersion(clave) {
    const c = V().S().calabaza;
    if (c.outro.trim() && !versionPuesta(c)) {
      const ok = await window.ForgeConfirm.ask({
        title: "¿Poner este outro?",
        message: "Se pierde lo que cambiaste a mano.",
        confirmLabel: "Poner este",
      });
      if (!ok) return pintar();
    }
    c.outro = c.outros[clave];
    V().guardar("calabaza-outro", "/presenter", { outro: c.outro });
    // Con otro texto, la voz de antes ya no va: hasta guardar, el botón dice lo que toca hacer.
    if (await V().flushAll()) await cargar(false);
    const radio = V().$(`[data-cal-version][value="${clave}"]`);
    if (radio) radio.focus({ preventScroll: true });
  }

  function abrirLista(i) {
    P().lista = P().lista === i ? -1 : i;
    pintar();
    const foco = V().$(P().lista === i ? `[data-cal-lista="${i}"] input:checked` : `[data-cal-cambiar="${i}"]`);
    if (foco) foco.focus({ preventScroll: true });
  }

  async function reenganchar() {
    const pagina = P();
    const resp = await fetch(`${API}/stories/${pagina.storyId}/jobs/active`);
    if (!resp.ok || P() !== pagina) return;
    const job = await resp.json();
    const p = (job && job.params) || {};
    if (job && job.kind === "calabaza_video" && p.narrative_id === pagina.narrativeId && p.cual === pagina.cual) abrirModal(job);
  }

  function click(e) {
    const b = e.target.closest("button");
    if (!b || b.disabled) return;
    const d = b.dataset;
    if (d.calIr) return ir(Number(d.calIr));
    if (d.calVoz !== undefined) return hacerLaVoz();
    if (d.calPaso) return pedirPaso(d.calPaso);
    if (d.calOtra !== undefined) return otraToma();
    if (d.calCambiar) return abrirLista(Number(d.calCambiar));
    if (d.calElegir) return elegir(Number(d.calElegir));
    if (d.calCopiar !== undefined) return V().copiar(V().S().calabaza[NOMBRE()], b);
    if (d.calFrase) {
      P().frase = Number(d.calFrase);
      P().lista = -1;
      pintar();
    }
  }

  function input(t, d) {
    if (d.calMovimiento) return cambiarMovimiento(Number(d.calMovimiento), t.value);
    if (d.calVersion !== undefined) return elegirVersion(t.value);
    if (!d.calabaza) return;
    V().S().calabaza[d.calabaza] = t.value;
    alto(t);
    V().$("[data-calabaza-dato]").textContent = cuentaTexto(t.value);
    V().$("[data-cal-largo]").innerHTML = avisoLargo(t.value);
    const puesta = versionPuesta(V().S().calabaza);
    document.querySelectorAll("[data-cal-version]").forEach((r) => (r.checked = r.value === puesta));
    V().icons();
    V().$("[data-cal-voz]").textContent = "Está bien, hacer la voz";
    V().guardar(`calabaza-${d.calabaza}`, "/presenter", { [d.calabaza]: t.value });
  }

  function iniciar() {
    P().cual = P().root.dataset.piezaAbierta;
    P().frase = 0;
    ir(datos().situacion.paso);
    reenganchar();
  }

  return {
    modulo: { iniciar, click, input },
    puro: { quedoLargo, versionPuesta, hayMovimientos, paraElegir, puedeArmar, sePuede, hecho, proximaSinElegir, faltanTomas, tarda, segundos },
  };
});
