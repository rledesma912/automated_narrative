/**
 * Spec-980: «Ideas», el anotador de las autoras. Sin IA.
 *
 * - Anotar: con el botón. Mover: arrastrando o con los controles de la tarjeta (en el celular
 *   no se arrastra). Después de cada cambio se reemplaza la lista con la de la página.
 * - Abrir una idea: un <dialog> con sus campos, que se guardan solos (de a un pedido por vez, en
 *   orden). Cerrar, copiar o empezar el relato esperan lo que falta guardar.
 *
 * UMD: en Node (Vitest) exporta las funciones puras; en el browser se engancha solo. Con
 * hx-boost el script corre en cada visita: los listeners se ponen una sola vez.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else {
    root.ForgeIdeas = api;
    api.enganchar(root.document);
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const API = "/api/v1/ideas";
  const ESPERA_MS = 600;

  /** Lo que se lleva afuera: la idea y las preguntas que respondió. Nada que no haya escrito ella. */
  function paraCopiar(texto, respuestas) {
    const partes = [(texto || "").trim()];
    for (const { pregunta, respuesta } of respuestas || []) {
      const r = (respuesta || "").trim();
      if (r) partes.push(`${pregunta}\n${r}`);
    }
    return partes.filter(Boolean).join("\n\n");
  }

  /** {"texto": "a", "respuesta:quien": "b"} → {texto: "a", respuestas: {quien: "b"}}. */
  function cuerpo(pendientes) {
    const out = {};
    for (const [campo, valor] of Object.entries(pendientes)) {
      if (campo.startsWith("respuesta:")) (out.respuestas = out.respuestas || {})[campo.slice(10)] = valor;
      else out[campo] = valor;
    }
    return out;
  }

  /** En qué lugar cae al soltarla en `y`: antes de la primera tarjeta cuya mitad está más abajo. */
  function lugarAlSoltar(y, cajas) {
    const i = cajas.findIndex((c) => y < c.top + c.height / 2);
    return i === -1 ? cajas.length : i;
  }

  function enganchar(doc) {
    if (!doc || doc.__forgeIdeas) return;
    doc.__forgeIdeas = true;

    const win = doc.defaultView;
    const pagina = () => doc.querySelector("[data-ideas]");
    const dialogo = () => doc.querySelector("[data-idea-dialogo]");
    const abierta = () => doc.querySelector("[data-idea-abierta]");
    const avisar = (tipo, texto) => win.ForgeGuardado && win.ForgeGuardado.status(tipo, texto);
    const iconos = () => win.lucide && win.lucide.createIcons();

    /** Un pedido a la API. Tira un Error con el motivo para mostrar. */
    async function pedir(metodo, ruta, datos, extra) {
      let r;
      try {
        r = await fetch(API + ruta, {
          method: metodo,
          headers: { "Content-Type": "application/json" },
          body: datos === undefined ? undefined : JSON.stringify(datos),
          ...extra,
        });
      } catch {
        throw new Error("No se pudo guardar: revisá la conexión.");
      }
      const json = r.status === 204 ? null : await r.json().catch(() => null);
      if (!r.ok) throw new Error(json && typeof json.detail === "string" ? json.detail : "No se pudo guardar. Probá de nuevo.");
      return json;
    }

    async function refrescar() {
      const r = await fetch("/ideas", { headers: { "Cache-Control": "no-store" } });
      const nueva = new DOMParser().parseFromString(await r.text(), "text/html").querySelector("[data-ideas-lista]");
      const vieja = doc.querySelector("[data-ideas-lista]");
      if (!nueva || !vieja) return;
      const plegada = vieja.querySelector("[data-ya-relatos]");
      const otra = nueva.querySelector("[data-ya-relatos]");
      if (plegada && otra) otra.open = plegada.open;
      vieja.replaceWith(doc.importNode(nueva, true));
      iconos();
    }

    /** Hace algo, refresca la lista y avisa si falla. Devuelve si salió bien. */
    async function hacer(accion, listo) {
      try {
        await accion();
        await refrescar();
        if (listo) avisar("ok", listo);
        return true;
      } catch (e) {
        avisar("error", e.message);
        return false;
      }
    }

    // ── mover ──
    async function mover(id, nivel, posicion, foco) {
      await hacer(() => pedir("PUT", `/${id}/lugar`, { nivel, posicion }));
      const tarjeta = foco && doc.querySelector(`[data-idea="${CSS.escape(id)}"]`);
      if (!tarjeta) return;
      tarjeta.scrollIntoView({ block: "nearest" });
      const control = tarjeta.querySelector(foco);
      (control && !control.disabled ? control : tarjeta.querySelector("[data-mover-nivel]")).focus({ preventScroll: true });
    }

    let arrastrada = null;
    const marca = doc.createElement("li");
    marca.className = "idea-forge__marca";
    marca.setAttribute("aria-hidden", "true");

    function soltarMarca() {
      marca.remove();
      if (arrastrada) arrastrada.classList.remove("idea-forge--arrastrada");
      arrastrada = null;
    }

    doc.addEventListener("dragstart", (e) => {
      const t = pagina() && e.target.closest && e.target.closest("[data-idea]");
      if (!t) return;
      arrastrada = t;
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", t.dataset.idea); // Firefox no arrastra sin datos
      t.classList.add("idea-forge--arrastrada");
    });
    doc.addEventListener("dragover", (e) => {
      const nivel = arrastrada && e.target.closest && e.target.closest("[data-nivel]");
      if (!nivel) return;
      e.preventDefault();
      const columna = nivel.querySelector("[data-columna]");
      const otras = [...columna.querySelectorAll("[data-idea]")].filter((t) => t !== arrastrada);
      const lugar = lugarAlSoltar(e.clientY, otras.map((t) => t.getBoundingClientRect()));
      columna.insertBefore(marca, otras[lugar] || null);
      marca.dataset.lugar = String(lugar);
    });
    doc.addEventListener("drop", (e) => {
      const nivel = arrastrada && e.target.closest && e.target.closest("[data-nivel]");
      if (!nivel) return;
      e.preventDefault();
      const id = arrastrada.dataset.idea;
      const lugar = Number(marca.dataset.lugar) || 0;
      soltarMarca();
      mover(id, nivel.dataset.nivel, lugar);
    });
    doc.addEventListener("dragend", soltarMarca);

    // ── la idea abierta: guardado solo ──
    let pendientes = {};
    let reloj = null;
    let cola = Promise.resolve(true);

    /** Guarda lo que falta. Devuelve si no quedó nada sin guardar. */
    function guardar() {
      clearTimeout(reloj);
      cola = cola.then(async () => {
        const panel = abierta();
        if (!panel || !Object.keys(pendientes).length) return true;
        const sobra = win.ForgeTope && win.ForgeTope.excedido(panel);
        if (sobra) return avisar("error", sobra), false;
        if ("texto" in pendientes && !pendientes.texto.trim()) return avisar("error", "La idea no puede quedar vacía."), false;
        const van = pendientes;
        pendientes = {};
        avisar("saving", "Guardando…");
        try {
          await pedir("PATCH", `/${panel.dataset.ideaAbierta}`, cuerpo(van));
        } catch (e) {
          pendientes = { ...van, ...pendientes };
          avisar("error", e.message);
          return false;
        }
        if (Object.keys(pendientes).length) avisar("pending");
        else avisar("ok", "Guardado");
        if (Object.keys(van).some((c) => c !== "sinopsis")) refrescarPistas(panel);
        return true;
      });
      return cola;
    }

    const traerPanel = async (id) => {
      const r = await fetch(`/ideas/${encodeURIComponent(id)}/panel`, { headers: { "Cache-Control": "no-store" } });
      return r.ok ? r.text() : "";
    };

    async function refrescarPistas(panel) {
      const html = await traerPanel(panel.dataset.ideaAbierta).catch(() => "");
      const nuevas = new DOMParser().parseFromString(html, "text/html").querySelector("[data-pistas]");
      if (!nuevas || abierta() !== panel) return;
      panel.querySelector("[data-pistas]").replaceWith(doc.importNode(nuevas, true));
      iconos();
    }

    async function abrir(id) {
      if (abierta() && !(await guardar())) return;
      const html = await traerPanel(id).catch(() => "");
      if (!html) {
        avisar("error", "No pudimos abrir esa idea. Recargá la página.");
        return;
      }
      const d = dialogo();
      // El aviso de guardado tiene que verse arriba del diálogo (que tapa todo lo de afuera).
      const aviso = doc.querySelector("[data-guardado]");
      d.innerHTML = html;
      if (aviso) d.append(aviso);
      pendientes = {};
      if (!d.open) d.showModal();
      d.scrollTop = 0;
      if (win.ForgeTope) win.ForgeTope.todos(d);
      iconos();
    }

    function sacarPanel() {
      const d = dialogo();
      const aviso = d.querySelector("[data-guardado]");
      if (aviso) d.after(aviso);
      const id = abierta() && abierta().dataset.ideaAbierta;
      pendientes = {};
      if (d.open) d.close();
      d.innerHTML = "";
      return id;
    }

    async function cerrar() {
      if (!(await guardar())) {
        const igual = await win.ForgeConfirm.ask({
          title: "Hay algo sin guardar",
          message: "Si cerrás ahora, se pierde el último cambio.",
          confirmLabel: "Cerrar igual",
        });
        if (!igual) return;
      }
      const id = sacarPanel();
      await refrescar().catch(() => {});
      const tarjeta = id && doc.querySelector(`[data-ideas-lista] [data-abrir-idea="${CSS.escape(id)}"]`);
      if (tarjeta) tarjeta.focus({ preventScroll: true });
    }

    async function copiarTexto(texto) {
      if (win.navigator.clipboard && win.isSecureContext) {
        try {
          await win.navigator.clipboard.writeText(texto);
          return true;
        } catch {
          // sigue con el modo viejo
        }
      }
      // Por http (la IP de la casa) el navegador no da el portapapeles. Adentro del diálogo: lo
      // de afuera no puede tomar el foco mientras está abierto.
      const t = doc.createElement("textarea");
      t.value = texto;
      t.className = "sr-only";
      dialogo().append(t);
      t.select();
      const ok = doc.execCommand("copy");
      t.remove();
      return ok;
    }

    async function copiar(boton) {
      const panel = abierta();
      const valor = (c) => panel.querySelector(`[data-campo="${c}"]`).value;
      const respuestas = [...panel.querySelectorAll("[data-pregunta]")].map((p) => ({
        pregunta: p.textContent.trim(),
        respuesta: valor(`respuesta:${p.dataset.pregunta}`),
      }));
      const ok = await copiarTexto(paraCopiar(valor("texto"), respuestas));
      const rotulo = boton.querySelector("[data-idea-copiar-texto]");
      rotulo.textContent = ok ? "¡Copiada!" : "No se pudo copiar";
      setTimeout(() => (rotulo.textContent = "Copiar la idea"), 2000);
      boton.focus();
    }

    async function empezar(boton) {
      boton.disabled = true;
      const id = abierta().dataset.ideaAbierta;
      try {
        if (!(await guardar())) return void (boton.disabled = false);
        const { story_id } = await pedir("POST", `/${id}/historia`);
        win.location.assign(`/asistente/${encodeURIComponent(story_id)}/direccion`);
      } catch (e) {
        avisar("error", e.message);
        boton.disabled = false;
      }
    }

    async function enlazar(storyId) {
      const id = abierta().dataset.ideaAbierta;
      if (!(await guardar())) return;
      if (await hacer(() => pedir("PUT", `/${id}/historia`, { story_id: storyId }), storyId ? "Pasó a «Ya son relatos»" : "Volvió a la lista")) sacarPanel();
    }

    async function borrar() {
      const id = abierta().dataset.ideaAbierta;
      const ok = await win.ForgeConfirm.ask({
        title: "¿Borrar esta idea?",
        message: "Se borra la idea con lo que contestaste. Si ya es un relato, el relato queda.",
        confirmLabel: "Borrar",
        icon: "borrar",
      });
      if (!ok) return;
      pendientes = {};
      if (await hacer(() => pedir("DELETE", `/${id}`), "Idea borrada")) sacarPanel();
    }

    // ── eventos ──
    doc.addEventListener("submit", async (e) => {
      const form = e.target.closest && e.target.closest("[data-idea-nueva]");
      if (!form) return;
      e.preventDefault();
      const campo = form.elements.texto;
      const boton = form.querySelector("[type=submit]");
      const sobra = win.ForgeTope && win.ForgeTope.excedido(form);
      if (sobra) return avisar("error", sobra);
      if (!campo.value.trim()) return campo.focus();
      if (boton.disabled) return;
      boton.disabled = true;
      const texto = campo.value;
      // Se vacía solo si se guardó: si falla, lo escrito sigue en el cuadro.
      try {
        await pedir("POST", "", { texto });
        campo.value = "";
        await refrescar().catch(() => {});
        avisar("ok", "Anotada");
      } catch (err) {
        avisar("error", err.message);
      }
      boton.disabled = false;
      campo.focus();
    });

    doc.addEventListener("click", (e) => {
      const t = e.target;
      if (!pagina() || !t.closest) return;
      const abrirla = t.closest("[data-abrir-idea]");
      if (abrirla) return void abrir(abrirla.dataset.abrirIdea);
      const flecha = t.closest("[data-mover]");
      if (flecha) {
        const tarjeta = flecha.closest("[data-idea]");
        const lugar = [...tarjeta.parentElement.querySelectorAll("[data-idea]")].indexOf(tarjeta);
        const paso = Number(flecha.dataset.mover);
        flecha.disabled = true;
        return void mover(tarjeta.dataset.idea, tarjeta.closest("[data-nivel]").dataset.nivel, lugar + paso, `[data-mover="${paso}"]`);
      }
      if (t.closest("[data-idea-cerrar]") || t === dialogo()) return void cerrar();
      const boton = (sel) => t.closest(sel);
      if (boton("[data-idea-copiar]")) copiar(boton("[data-idea-copiar]"));
      else if (boton("[data-idea-empezar]")) empezar(boton("[data-idea-empezar]"));
      else if (boton("[data-idea-borrar]")) borrar();
      else if (boton("[data-idea-soltar]")) enlazar(null);
      else if (boton("[data-idea-enlazar]")) {
        const elegida = doc.querySelector("[data-idea-historia]");
        if (elegida.value) enlazar(elegida.value);
        else elegida.focus();
      }
    });

    doc.addEventListener("change", (e) => {
      if (!e.target.matches || !e.target.matches("[data-mover-nivel]")) return;
      mover(e.target.closest("[data-idea]").dataset.idea, e.target.value, 0, "[data-mover-nivel]");
    });

    doc.addEventListener("input", (e) => {
      const campo = e.target.closest && e.target.closest("[data-idea-abierta] [data-campo]");
      if (!campo) return;
      pendientes[campo.dataset.campo] = campo.value;
      if (campo.dataset.campo === "sinopsis") doc.querySelector("[data-idea-empezar]").disabled = !campo.value.trim();
      avisar("pending");
      clearTimeout(reloj);
      reloj = setTimeout(guardar, ESPERA_MS);
    });

    // «Esc» también espera lo que falta guardar.
    doc.addEventListener("cancel", (e) => {
      if (e.target !== dialogo()) return;
      e.preventDefault();
      cerrar();
    }, true);

    win.addEventListener("pagehide", () => {
      const panel = pagina() && abierta();
      if (!panel || !Object.keys(pendientes).length) return;
      if (win.ForgeTope && win.ForgeTope.excedido(panel)) return;
      pedir("PATCH", `/${panel.dataset.ideaAbierta}`, cuerpo(pendientes), { keepalive: true }).catch(() => {});
      pendientes = {};
    });
  }

  return { paraCopiar, cuerpo, lugarAlSoltar, enganchar };
});
