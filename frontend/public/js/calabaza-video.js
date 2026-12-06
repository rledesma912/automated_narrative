/**
 * El video de la Calabaza (Spec-830): debajo de cada texto de «La calabaza», todo lo que hace
 * Lucas sin nadie más: escuchar la voz, armar las tomas, mirar cada tramo, quedarse con una,
 * pedir otra, armar el video y descargarlo (MP4 y el paquete para DaVinci).
 *
 * Lo dibuja `paquete-video.js` llamando a `ForgeCalabazaVideo.render()` (cada vez que se muestra
 * la pestaña). Los pasos largos son jobs (`calabaza_video`) con el modal de la IA; se reengancha
 * a un job en curso al recargar. Las funciones puras van en `ForgeCalabazaVideo.puro` (Vitest).
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api.puro;
  else root.ForgeCalabazaVideo = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const API = "/api/v1";
  const NOMBRE = { intro: "intro", outro: "outro" };
  const PLANO = { medio: "Plano medio", cerca: "Primer plano" };
  const ETAPAS = {
    calabaza_voz: "Pidiendo la voz de la Calabaza…",
    esperando_gpu: "Esperando que se libere la compu de los videos…",
    calabaza_tomas: "Haciendo las tomas del tramo {n} de {total}…",
    calabaza_armando: "Armando el video y el paquete para DaVinci…",
  };

  // ── puras ──────────────────────────────────────────────────────────────

  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  function segundos(s) {
    return `${(Math.round(s * 10) / 10).toLocaleString("es-AR")} s`;
  }

  function tarda(s) {
    if (!s) return "";
    const min = Math.round(s / 60);
    return min >= 1 ? `≈ ${min} min` : "menos de un minuto";
  }

  const letra = (i) => String.fromCharCode(65 + i);

  /** En qué anda el video: [texto del chip, variante]. */
  function estado(v) {
    if (!v.hay_texto) return ["Sin texto", "falta"];
    if (v.armado && v.armado.al_dia) return ["Listo para descargar", "cumple"];
    if (v.armado) return ["Desactualizado", "parcial"];
    if (!v.texto_al_dia) return v.hay_voz ? ["Cambió el texto", "parcial"] : ["Sin hacer", "falta"];
    if (v.faltan_tomas > 0 || v.tramos_sin_tomas > 0) return ["Faltan tomas", "parcial"];
    if (v.faltan_elegir > 0) return [`Falta elegir ${v.faltan_elegir}`, "parcial"];
    return ["Listo para armar", "info"];
  }

  /** El botón de las tomas: null si no hace falta. */
  function botonTomas(v) {
    if (!v.hay_texto) return null;
    const hechas = v.texto_al_dia && v.tramos.some((t) => t.tomas.length);
    if (!v.texto_al_dia) return v.hay_voz ? "Armar las tomas de nuevo" : "Armar las tomas";
    if (v.faltan_tomas > 0 || v.tramos_sin_tomas > 0) return hechas ? "Seguir armando las tomas" : "Armar las tomas";
    return null;
  }

  function puedeArmar(v) {
    return v.texto_al_dia && v.tramos.length > 0 && v.faltan_elegir === 0 && v.tramos_sin_tomas === 0;
  }

  // ── la página ──────────────────────────────────────────────────────────

  let page = null; // { storyId, narrativeId, datos, cargando }
  const $ = (sel, root = document) => root.querySelector(sel);

  function tramoHtml(cual, t) {
    const tomas = t.tomas
      .map((x, i) => {
        const elegida = t.elegida === x.semilla;
        return `<figure class="flex flex-col gap-2 rounded-lg border ${elegida ? "border-forge-accent" : "border-forge-border"} p-2">
          <video class="w-full rounded" controls preload="metadata" src="${esc(x.url)}"></video>
          <figcaption class="flex flex-wrap items-center justify-between gap-2 text-sm">
            <span class="font-medium">Toma ${letra(i)}</span>
            ${elegida ? '<span class="chip-forge chip-forge--cumple">La elegida</span>' : `<button type="button" class="btn-forge-outline-sm" data-cal-elegir="${cual}" data-tramo="${t.n}" data-semilla="${x.semilla}"><i data-lucide="check" class="w-4 h-4"></i> Me quedo con esta</button>`}
          </figcaption>
          ${x.sirve ? "" : '<p class="pista-forge"><i data-lucide="info"></i><span>La cámara se acerca o la Calabaza se corre. Mirala igual: si no va, pedí otra.</span></p>'}
        </figure>`;
      })
      .join("");
    return `<article class="flex flex-col gap-3 border-t border-forge-border pt-4" data-cal-tramo="${t.n}">
      <div class="flex flex-wrap items-baseline justify-between gap-2">
        <h5 class="font-medium">Tramo ${t.n} · ${PLANO[t.plano] || t.plano} · ${segundos(t.dura)}</h5>
        ${t.elegida == null && t.tomas.length ? '<span class="chip-forge chip-forge--parcial">Sin elegir</span>' : ""}
      </div>
      <p class="prose-forge text-forge-muted">«${esc(t.texto)}»</p>
      ${t.tomas.length ? `<div class="grid gap-3 sm:grid-cols-2">${tomas}</div>` : '<p class="pista-forge"><i data-lucide="info"></i><span>Todavía no tiene tomas.</span></p>'}
      ${t.tomas.length ? `<div><button type="button" class="btn-forge-outline-sm" data-cal-otra="${cual}" data-tramo="${t.n}"><i data-lucide="refresh-cw" class="w-4 h-4"></i> Otra toma</button></div>` : ""}
    </article>`;
  }

  function cajaHtml(cual, v) {
    const [chip, variante] = estado(v);
    const partes = [];
    if (!v.hay_texto) {
      partes.push('<p class="nota-forge nota-forge--warning"><i data-lucide="alert-triangle" class="nota-forge__icono"></i><span>Escribí arriba lo que dice la Calabaza.</span></p>');
    } else if (!v.texto_al_dia && v.hay_voz) {
      partes.push('<p class="nota-forge nota-forge--warning"><i data-lucide="alert-triangle" class="nota-forge__icono"></i><span>Cambiaste lo que dice la Calabaza. Al armar las tomas de nuevo se rehacen solo las de las frases que cambiaron; las demás se quedan como estaban, con la que elegiste.</span></p>');
    }

    // 1. La voz
    if (v.texto_al_dia && v.voz) {
      partes.push(`<div class="flex flex-wrap items-center gap-3"><audio controls preload="none" src="${esc(v.voz)}" class="max-w-full"></audio><span class="text-sm text-forge-muted">La voz dura ${segundos(v.voz_segundos)}</span></div>`);
    } else if (v.hay_texto) {
      partes.push(`<div><button type="button" class="btn-forge-outline-sm" data-cal-paso="voz" data-cual="${cual}"><i data-lucide="volume-2" class="w-4 h-4"></i> Escuchar la voz</button> <span class="text-xs text-forge-muted">Tarda ${tarda(v.estimado.voz)}.</span></div>`);
    }

    // 2. Las tomas
    const tomas = botonTomas(v);
    if (tomas) {
      partes.push(`<div class="flex flex-wrap items-center gap-3"><button type="button" class="btn-forge-sm" data-cal-paso="tomas" data-cual="${cual}"><i data-lucide="clapperboard" class="w-4 h-4"></i> ${tomas}</button><span class="text-xs text-forge-muted">Tarda ${tarda(v.estimado.tomas)}. Podés cerrar la página: sigue sola.</span></div>`);
    }
    if (v.texto_al_dia && v.tramos.length) {
      partes.push(`<p class="pista-forge"><i data-lucide="info"></i><span>Mirá las tomas de cada tramo con su voz y quedate con una. Si ninguna va, pedí otra: no se pierde ninguna.</span></p>`);
      partes.push(`<div class="flex flex-col gap-4">${v.tramos.map((t) => tramoHtml(cual, t)).join("")}</div>`);
    }

    // 3. El armado
    if (v.texto_al_dia && v.tramos.length) {
      const listo = puedeArmar(v);
      const label = v.armado ? (v.armado.al_dia ? "Armar de nuevo" : "Armar con lo que elegiste ahora") : "Armar para DaVinci";
      const falta = !listo && v.faltan_elegir > 0 ? `Falta elegir la toma de ${v.faltan_elegir} ${v.faltan_elegir === 1 ? "tramo" : "tramos"}.` : "";
      partes.push(`<div class="flex flex-wrap items-center gap-3 border-t border-forge-border pt-4">
        <button type="button" class="${v.armado && v.armado.al_dia ? "btn-forge-outline-sm" : "btn-forge-sm"}" data-cal-paso="armar" data-cual="${cual}" ${listo ? "" : "disabled"}><i data-lucide="film" class="w-4 h-4"></i> ${label}</button>
        <span class="text-xs text-forge-muted">${falta || `Tarda ${tarda(v.estimado.armar)}.`}</span>
      </div>`);
    }
    if (v.armado) {
      if (!v.armado.al_dia) {
        partes.push('<p class="nota-forge nota-forge--warning"><i data-lucide="alert-triangle" class="nota-forge__icono"></i><span>Cambiaste algo desde que lo armaste: este es el de antes. Armalo de nuevo para que tenga lo de ahora.</span></p>');
      }
      partes.push(`<div class="flex flex-col gap-3">
        <video class="w-full max-w-2xl rounded-lg border border-forge-border" controls preload="metadata" src="${esc(v.armado.mp4)}"></video>
        <div class="flex flex-wrap gap-2">
          <a class="btn-forge-sm" hx-boost="false" download href="${esc(v.armado.zip)}" data-cal-zip><i data-lucide="download" class="w-4 h-4"></i> Descargar para DaVinci</a>
          <a class="btn-forge-outline-sm" hx-boost="false" download href="${esc(v.armado.mp4)}" data-cal-mp4><i data-lucide="download" class="w-4 h-4"></i> Descargar .mp4</a>
        </div>
        <p class="text-xs text-forge-muted">Dura ${segundos(v.armado.segundos)}. El paquete trae el proyecto para importar en DaVinci, las tomas, la voz aparte y un LEEME con los pasos.</p>
      </div>`);
    }

    return `<section class="flex flex-col gap-4 rounded-lg border border-forge-border bg-forge-bg p-4" aria-label="El video del ${NOMBRE[cual]}">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h4 class="font-serif text-lg">El video de la Calabaza</h4>
        <span class="chip-forge chip-forge--${variante}" data-cal-estado="${cual}">${chip}</span>
      </div>
      ${partes.join("")}
    </section>`;
  }

  function pintar() {
    if (!page || !page.datos) return;
    ["intro", "outro"].forEach((cual) => {
      const caja = $(`[data-calabaza-video="${cual}"]`);
      if (caja) caja.innerHTML = cajaHtml(cual, page.datos[cual]);
    });
    if (window.lucide) window.lucide.createIcons();
  }

  async function cargar() {
    if (!page) return;
    const resp = await fetch(`${API}/generated-narratives/${page.narrativeId}/calabaza`);
    if (!resp.ok) return;
    page.datos = await resp.json();
    pintar();
  }

  function aviso(tipo, texto) {
    if (window.ForgeGuardado) window.ForgeGuardado.status(tipo, texto);
  }

  const TITULOS = {
    voz: ["Haciendo la voz…", "La compu de la voz lee lo que dice la Calabaza, frase por frase."],
    tomas: ["Armando las tomas…", "Dos tomas por tramo. Podés cerrar la página: cuando vuelvas, están acá."],
    toma: ["Haciendo otra toma…", "Una toma nueva para el tramo. Las otras no se tocan."],
    armar: ["Armando el video…", "Junta las tomas que elegiste con la voz, el título y el glitch."],
  };

  function abrirModal(job) {
    const [titulo, detalle] = TITULOS[(job.params || {}).paso] || TITULOS.tomas;
    window.ForgeIaModal.open(job, { titulo, detalle, etapas: ETAPAS, onDone: cargar, onFail: cargar });
  }

  async function lanzar(cual, paso, tramo) {
    const resp = await fetch(`${API}/stories/${page.storyId}/jobs`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kind: "calabaza_video", narrative_id: page.narrativeId, cual, paso, tramo: tramo || null }),
    });
    if (resp.status === 202) return abrirModal(await resp.json());
    if (resp.status === 409) return aviso("error", "Ya hay algo trabajando en esta historia: esperá que termine");
    const err = await resp.json().catch(() => ({}));
    aviso("error", typeof err.detail === "string" ? err.detail : "No se pudo empezar");
  }

  async function pedirPaso(boton) {
    const cual = boton.dataset.cual;
    const paso = boton.dataset.calPaso;
    const v = page.datos[cual];
    if (paso === "tomas") {
      const ok = await window.ForgeConfirm.ask({
        title: `¿Armar las tomas del ${NOMBRE[cual]}?`,
        message: `Tarda ${tarda(v.estimado.tomas)}. Mientras tanto la compu de los videos no puede hacer miniaturas.`,
        confirmLabel: "Armar las tomas",
        icon: "escribir",
        note: "Podés cerrar la página: sigue sola y las tomas quedan acá.",
      });
      if (!ok) return;
    }
    await lanzar(cual, paso);
  }

  async function otra(boton) {
    const cual = boton.dataset.calOtra;
    const n = Number(boton.dataset.tramo);
    const ok = await window.ForgeConfirm.ask({
      title: `¿Otra toma para el tramo ${n}?`,
      message: `Tarda ${tarda(page.datos[cual].estimado.toma)}. Las tomas que ya tiene se quedan.`,
      confirmLabel: "Hacer otra",
      icon: "escribir",
    });
    if (ok) await lanzar(cual, "toma", n);
  }

  async function elegir(boton) {
    const cual = boton.dataset.calElegir;
    const resp = await fetch(`${API}/generated-narratives/${page.narrativeId}/calabaza/${cual}/tramos/${boton.dataset.tramo}/elegida`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ semilla: Number(boton.dataset.semilla) }),
    });
    if (!resp.ok) return aviso("error", resp.status === 409 ? "Esperá que termine lo que se está haciendo" : "No se pudo elegir");
    page.datos[cual] = await resp.json();
    aviso("ok", "Guardado");
    const y = window.scrollY;
    pintar();
    window.scrollTo(0, y);
  }

  async function reenganchar() {
    const resp = await fetch(`${API}/stories/${page.storyId}/jobs/active`);
    if (!resp.ok) return;
    const job = await resp.json();
    if (job.kind === "calabaza_video" && (job.params || {}).narrative_id === page.narrativeId) abrirModal(job);
  }

  let espera = null;
  const conDom = typeof document !== "undefined";
  if (conDom) document.addEventListener("input", (e) => {
    if (!page || !e.target.closest || !e.target.closest("[data-calabaza]")) return;
    clearTimeout(espera);
    espera = setTimeout(cargar, 2500); // después del guardado automático del texto
  });

  if (conDom) document.addEventListener("click", (e) => {
    if (!page || !e.target.closest) return;
    const paso = e.target.closest("[data-cal-paso]");
    const b = paso || e.target.closest("[data-cal-otra]") || e.target.closest("[data-cal-elegir]");
    if (!b || b.disabled) return;
    if (paso) pedirPaso(paso);
    else if (b.dataset.calOtra) otra(b);
    else elegir(b);
  });

  function render() {
    const raiz = $("[data-video]");
    if (!raiz) return;
    const nuevo = !page || page.narrativeId !== raiz.dataset.narrativeId;
    if (nuevo) {
      page = { storyId: raiz.dataset.storyId, narrativeId: raiz.dataset.narrativeId, datos: null };
      cargar();
      reenganchar();
    } else pintar();
  }

  return { render, puro: { estado, botonTomas, puedeArmar, tarda, segundos } };
});
