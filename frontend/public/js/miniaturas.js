/**
 * Spec-790 §10.7: la página de la miniatura de una historia.
 *
 * - Autoguardado: cada campo `[data-campo]` hace PUT /api/v1/stories/{id}/thumbnail (los
 *   textos, medio segundo después de dejar de escribir). Cambiar el color o el tono con una
 *   tanda armada la recolorea en el Core y se recarga la página para verla.
 * - Bocetos: `[data-subir-boceto]` sube el archivo (PNG o JPG) y muestra la vista previa.
 * - «Armar las miniaturas»: confirma, lanza el job `thumbnail_build` y abre el modal de la IA; al
 *   terminar recarga. Si al entrar hay un job de miniatura en curso, se reengancha.
 * - Spec-970: la maqueta de «La escena» (se elige el encuadre; «Ver cómo queda ahora» la rehace con
 *   lo que ella corrigió, sin pedir otra lectura desde cero).
 * - Spec-960: «Que la IA la lea» (job `thumbnail_scene`; pregunta si pisa lo que ella corrigió) y
 *   «Hacer una más clara» (job `thumbnail_light`), con el mismo modal.
 */
(function () {
  "use strict";

  const root = () => document.querySelector("[data-miniatura]");
  const api = () => `/api/v1/stories/${root().dataset.storyId}/thumbnail`;
  const timers = {};
  const pendientes = {}; // textos escritos que todavía no se guardaron

  /** Guarda lo pendiente antes de recargar (si no, lo último que se escribió se pierde). */
  async function flush() {
    const campos = Object.keys(pendientes);
    for (const campo of campos) {
      clearTimeout(timers[campo]);
      const valor = pendientes[campo];
      delete pendientes[campo];
      await guardar(campo, valor);
    }
  }

  async function guardar(campo, valor) {
    if (campo === "title_text" && textoLargo(valor)) return null;
    const resp = await fetch(api(), {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ [campo]: valor }),
    });
    if (!resp.ok) return null;
    const vista = await resp.json();
    if (campo === "title_text" && root()) pintarPalabras(vista);
    // Spec-970: si lo que cambió es de la escena, la maqueta que se ve es la de antes
    const vieja = root() && root().querySelector("[data-maqueta-vieja]");
    if (vieja) vieja.classList.toggle("hidden", !(vista.mockup && vista.mockup.viejo));
    return vista;
  }

  // ── Spec-850: el texto ──────────────────────────────────────────────────────
  const limpio = (t) => t.trim().split(/\s+/).filter(Boolean).join(" ");

  /** El tope se avisa (no se corta lo que pegó): lo largo no se guarda. */
  function textoLargo(valor) {
    const caja = root().querySelector("[data-titulo]");
    const maximo = Number(caja.dataset.maximo);
    const largo = valor.trim().length > maximo;
    const error = caja.querySelector("[data-texto-error]");
    error.textContent = largo ? `Entran hasta ${maximo} letras: acortalo para que se guarde.` : "";
    error.classList.toggle("hidden", !largo);
    caja.querySelector("[data-poner-texto]").disabled =
      largo || !limpio(valor) || !caja.querySelector("[data-hay-tanda='1']");
    return largo;
  }

  /** Las palabras de la frase para tocar, después de guardarla. */
  function pintarPalabras(vista) {
    const caja = root().querySelector("[data-titulo]");
    const { palabras, acento } = vista.titulo;
    const destino = caja.querySelector("[data-palabras]");
    destino.replaceChildren(...palabras.map((p, k) => {
      const label = document.createElement("label");
      label.className = "opcion-forge opcion-forge--compacta opcion-forge--check";
      const input = document.createElement("input");
      input.type = "checkbox";
      input.value = String(k);
      input.className = "peer sr-only";
      input.setAttribute("data-palabra", "");
      input.checked = acento.includes(k);
      const span = document.createElement("span");
      span.className = "opcion-forge__caja";
      span.textContent = p;
      label.append(input, span);
      return label;
    }));
    caja.querySelector("[data-titulo-opciones]").classList.toggle("hidden", !palabras.length);
    caja.querySelector("[data-texto-largo]").classList.toggle("hidden", palabras.length < 6);
    const cambio = caja.querySelector("[data-cambio-texto]");
    const intentado = cambio.dataset.intentado;
    cambio.classList.toggle("hidden", !intentado || intentado === palabras.join(" "));
  }

  function recargarEnElTexto() {
    try { sessionStorage.setItem("forge:miniatura-texto", "1"); } catch (e) { /* sin memoria */ }
    location.reload();
  }

  function volverAlTexto() {
    try {
      if (!sessionStorage.getItem("forge:miniatura-texto")) return;
      sessionStorage.removeItem("forge:miniatura-texto");
    } catch (e) { return; }
    const caja = root() && root().querySelector("[data-titulo]");
    if (caja) requestAnimationFrame(() => caja.scrollIntoView());
  }

  /** Las palabras en color o el color: se guardan y, si el texto ya está puesto, se rehace. */
  async function cambiarTexto(campo, valor) {
    await flush();
    const vista = await guardar(campo, valor);
    const tanda = vista && vista.batches[vista.batches.length - 1];
    if (tanda && tanda.titles && tanda.titles.length) recargarEnElTexto();
  }

  async function pedirTexto(ruta, boton) {
    const error = root().querySelector("[data-titulo-error]");
    error.classList.add("hidden");
    boton.disabled = true;
    await flush();
    let msg = "No se pudo poner el texto. Probá de nuevo.";
    try {
      const resp = await fetch(`${api()}/titles${ruta}`, { method: "POST" });
      if (resp.ok) { recargarEnElTexto(); return; }
      const detalle = (await resp.json()).detail;
      if (typeof detalle === "string") msg = detalle;
    } catch (e) { /* sin Core o sin detalle */ }
    boton.disabled = false;
    error.textContent = msg;
    error.classList.remove("hidden");
  }

  async function onCampo(el) {
    const campo = el.name;
    // Spec-840: la casilla «Lo dibujé en el lugar donde va» se guarda como sí/no
    const valor = el.type === "checkbox" ? el.checked : el.value;
    if (campo === "color") {
      const tono = root().querySelector("[data-tono]");
      if (tono) tono.classList.toggle("hidden", valor === "byn");
    }
    await flush();
    const vista = await guardar(campo, valor);
    // con una tanda armada, el color y el tono se rehacen en el Core: recargar para verlas
    if (vista && vista.batches && vista.batches.length && ["color", "tone", "place_description"].includes(campo)) {
      location.reload();
    }
  }

  async function subir(input) {
    const tipo = input.dataset.subirBoceto;
    const error = root().querySelector(`[data-boceto-error="${tipo}"]`);
    const file = input.files && input.files[0];
    if (!file) return;
    await flush();
    if (error) error.classList.add("hidden");
    const form = new FormData();
    form.append("file", file);
    const resp = await fetch(`${api()}/sketches/${tipo}`, { method: "POST", body: form });
    if (!resp.ok) {
      let msg = "No se pudo subir el boceto.";
      try { msg = (await resp.json()).detail || msg; } catch (e) { /* sin detalle */ }
      if (error) { error.textContent = msg; error.classList.remove("hidden"); }
      return;
    }
    location.reload();
  }

  const MODALES = {
    thumbnail_build: ["Armando las miniaturas…", "La IA lee la escena, la compu termina tu personaje, lo acomoda en el lugar y saca las 4 fotos."],
    thumbnail_scene: ["Leyendo la escena…", "La IA mira tus dos bocetos, lee lo que escribiste y la historia, y te dice qué entendió. Después la compu lo acomoda en una maqueta."],
    thumbnail_light: ["Haciendo la más clara…", "Es la misma foto con más luz, para que la uses al editar."],
  };

  function abrirModal(job) {
    const [titulo, detalle] = MODALES[job.kind];
    window.ForgeIaModal.open(job, {
      titulo,
      detalle,
      onDone: () => location.reload(),
      etapas: {
        escena: "Leyendo la escena que querés contar…",
        esperando_gpu: "Esperando que se libere la compu que hace las imágenes…",
        personaje: "Paso 1: el personaje desde tu boceto",
        escenario: "Paso 2: acomodar al personaje en el lugar",
        componiendo: "Paso 3: la foto {n} de {total}",
      },
    });
  }

  async function armar(button) {
    const ok = await window.ForgeConfirm.ask({
      title: "¿Armar las miniaturas?",
      message: button.dataset.detalle,
      confirmLabel: "Armar",
    });
    if (ok) await lanzar({ kind: "thumbnail_build" }, "[data-armar-error]");
  }

  /** Spec-960: la IA lee la escena de nuevo; si ella la corrigió, pregunta antes de pisarla. */
  async function leerEscena(button) {
    if (button.dataset.corregida || "scene_text" in pendientes) {
      const ok = await window.ForgeConfirm.ask({
        title: "¿Que la IA lea la escena de nuevo?",
        message: "Lo que escribiste en «La escena» se reemplaza por lo que entienda la IA.",
        confirmLabel: "Leer de nuevo",
      });
      if (!ok) return;
    }
    await lanzar({ kind: "thumbnail_scene" }, "[data-escena-error]");
  }

  async function lanzar(pedido, dondeError) {
    const error = root().querySelector(dondeError);
    await flush();
    if (error) error.classList.add("hidden");
    const storyId = root().dataset.storyId;
    const resp = await fetch(`/api/v1/stories/${storyId}/jobs`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(pedido),
    });
    if (resp.status !== 202) {
      let msg = resp.status === 409
        ? "Ya hay algo armándose para esta historia: esperá a que termine."
        : "No se pudo empezar. Probá de nuevo.";
      if (resp.status === 422) {
        try { msg = (await resp.json()).detail || msg; } catch (e) { /* sin detalle */ }
      }
      if (error) { error.textContent = msg; error.classList.remove("hidden"); }
      return;
    }
    abrirModal(await resp.json());
  }

  async function reenganchar() {
    const r = root();
    if (!r || r.dataset.enganchado) return;
    r.dataset.enganchado = "1";
    try {
      const resp = await fetch(`/api/v1/stories/${r.dataset.storyId}/jobs/active`);
      if (!resp.ok) return;
      const job = await resp.json();
      if (MODALES[job.kind] && window.ForgeIaModal) abrirModal(job);
    } catch (e) { /* sin Core: nada que reenganchar */ }
  }

  if (!window.__miniaturasBound) {
    window.__miniaturasBound = true;
    document.addEventListener("change", (e) => {
      if (!root()) return;
      const el = e.target;
      if (el.matches("[data-subir-boceto]")) subir(el);
      else if (el.matches("[data-palabra]")) {
        const elegidas = [...root().querySelectorAll("[data-palabra]:checked")].map((x) => Number(x.value));
        cambiarTexto("title_accent", elegidas);
      } else if (el.matches("[data-color-texto]")) cambiarTexto("title_color", el.value);
      else if (el.matches("[data-campo]") && el.type !== "textarea") onCampo(el);
    });
    document.addEventListener("input", (e) => {
      if (!root()) return;
      const el = e.target;
      if (!el.matches("textarea[data-campo]")) return;
      clearTimeout(timers[el.name]);
      pendientes[el.name] = el.value;
      if (el.name === "title_text") textoLargo(el.value);
      timers[el.name] = setTimeout(() => {
        delete pendientes[el.name];
        guardar(el.name, el.value);
      }, 600);
    });
    document.addEventListener("focusout", (e) => {
      if (!root()) return;
      const el = e.target;
      if (el.matches("textarea[data-campo]") && el.name === "place_description") {
        clearTimeout(timers[el.name]);
        delete pendientes[el.name];
        onCampo(el);
      }
    });
    document.addEventListener("click", (e) => {
      if (!root()) return;
      const b = e.target.closest("[data-armar]");
      if (b && !b.disabled) armar(b);
      const leer = e.target.closest("[data-leer-escena]");
      if (leer && !leer.disabled) leerEscena(leer);
      const ver = e.target.closest("[data-ver-como-queda]");
      if (ver) lanzar({ kind: "thumbnail_scene", conservar: true }, "[data-escena-error]");
      const aclarar = e.target.closest("[data-aclarar]");
      if (aclarar && !aclarar.disabled) lanzar({ kind: "thumbnail_light", opcion: aclarar.dataset.aclarar }, "[data-armar-error]");
      const poner = e.target.closest("[data-poner-texto]");
      if (poner && !poner.disabled) pedirTexto("", poner);
      const otro = e.target.closest("[data-otro-lugar]");
      if (otro && !otro.disabled) pedirTexto(`/${otro.dataset.otroLugar}/next`, otro);
    });
    document.addEventListener("htmx:load", reenganchar);
    document.addEventListener("htmx:load", volverAlTexto);
    // irse de la página justo después de escribir: se guarda igual (keepalive)
    window.addEventListener("pagehide", () => {
      if (!root()) return;
      for (const [campo, valor] of Object.entries(pendientes)) {
        fetch(api(), {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ [campo]: valor }),
          keepalive: true,
        });
      }
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => { reenganchar(); volverAlTexto(); });
  else { reenganchar(); volverAlTexto(); }
})();
