/**
 * La copia de cada semana, en el inicio (Spec-990 §4.1).
 *
 * El Core decide qué hay para decir (`/api/v1/respaldo`) y manda los cambios por el canal global
 * (`forge:respaldo`). Acá se pinta la nota y se recuerda, en este navegador: qué copia pidió, qué
 * cerró y hasta cuándo dijo «Más tarde».
 *
 * Se carga en <head>: los listeners van una vez por pestaña.
 */
(function (root) {
  "use strict";

  /** Qué nota va, o null. `yo` = { pedido, cerrada, hasta, veia } de este navegador. */
  function nota(aviso, yo, ahora) {
    if (!aviso || aviso.clave === "nada") return null;
    if (aviso.clave === "en_curso") return { tono: "info", texto: aviso.texto, gira: true };
    if (yo.cerrada && yo.cerrada === aviso.id) return null;
    if (aviso.clave === "hecha") {
      const mia = !!aviso.pedido && aviso.pedido === yo.pedido;
      if (aviso.de_fondo && !yo.veia) return null;
      return { tono: "info", icono: "check", texto: mia ? aviso.texto_propio : aviso.texto, cerrar: "Entendido" };
    }
    if (aviso.clave === "toca") {
      if (yo.hasta && ahora < yo.hasta) return null;
      return { tono: "info", icono: "archive", texto: aviso.texto, boton: aviso.boton, tarde: !!aviso.boton };
    }
    return {
      tono: aviso.clave === "fallo" ? "error" : "warning",
      icono: "alert-triangle",
      texto: aviso.texto,
      boton: aviso.boton,
      cerrar: "Cerrar",
    };
  }

  /** «Más tarde» = mañana a las 0. */
  function manana(ahora) {
    const d = new Date(ahora);
    d.setHours(24, 0, 0, 0);
    return d.getTime();
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = { nota, manana };
    return;
  }
  if (root.ForgeRespaldo) return;
  root.ForgeRespaldo = { nota, manana };

  const CLAVE = "forge:respaldo";
  const URL = "/api/v1/respaldo";
  let aviso = null;
  let veia = false; // en esta pestaña ya se mostró algo

  function guardado() {
    try {
      return JSON.parse(localStorage.getItem(CLAVE)) || {};
    } catch {
      return {};
    }
  }
  function recordar(cambios) {
    try {
      localStorage.setItem(CLAVE, JSON.stringify({ ...guardado(), ...cambios }));
    } catch {
      /* sin almacenamiento: vuelve a preguntar */
    }
  }

  function boton(texto, clase, alTocar) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = clase;
    b.textContent = texto;
    b.addEventListener("click", alTocar);
    return b;
  }

  function pintar() {
    const caja = document.querySelector("[data-respaldo]");
    if (!caja) return;
    const n = nota(aviso, { ...guardado(), veia }, Date.now());
    caja.replaceChildren();
    caja.hidden = !n;
    if (!n) return;
    veia = true;
    const div = document.createElement("div");
    div.className = `nota-forge nota-forge--${n.tono} items-center flex-wrap`;
    if (n.gira) {
      const s = document.createElement("span");
      s.className = "w-4 h-4 shrink-0 rounded-full border-2 border-forge-info/30 border-t-forge-info animate-spin";
      s.setAttribute("aria-hidden", "true");
      s.dataset.respaldoGira = "";
      div.append(s);
    } else {
      const i = document.createElement("i");
      i.dataset.lucide = n.icono;
      i.className = "nota-forge__icono";
      div.append(i);
    }
    const texto = document.createElement("span");
    texto.className = "flex-1 min-w-48";
    texto.textContent = n.texto;
    div.append(texto);
    if (n.boton) div.append(boton(n.boton, "btn-forge-outline-sm", pedir));
    if (n.tarde) {
      div.append(boton("Más tarde", "nota-forge__accion", () => {
        recordar({ hasta: manana(Date.now()) });
        pintar();
      }));
    }
    if (n.cerrar) {
      div.append(boton(n.cerrar, "nota-forge__accion", () => {
        recordar({ cerrada: aviso.id });
        pintar();
      }));
    }
    caja.append(div);
    if (root.lucide) root.lucide.createIcons();
  }

  function mostrar(nuevo) {
    aviso = nuevo;
    pintar();
  }

  async function traer() {
    if (!document.querySelector("[data-respaldo]")) return;
    try {
      const r = await fetch(URL);
      if (r.ok) mostrar(await r.json());
    } catch {
      /* sin respuesta: el inicio se ve como siempre */
    }
  }

  async function pedir(e) {
    e.currentTarget.disabled = true;
    try {
      const r = await fetch(URL, { method: "POST" });
      const cuerpo = await r.json();
      if (!r.ok) throw new Error(cuerpo.detail);
      // Solo si la pidió este navegador: si ya la había hecho otra persona, se lo cuenta.
      if (cuerpo.clave === "en_curso" && cuerpo.pedido) recordar({ pedido: cuerpo.pedido });
      if (cuerpo.clave === "hecha") recordar({ cerrada: "" });
      mostrar(cuerpo);
    } catch (err) {
      mostrar({ clave: "fallo", id: "pedir", boton: "Probar de nuevo", texto: err.message || "No se pudo pedir la copia." });
    }
  }

  document.addEventListener("forge:respaldo", (e) => mostrar(e.detail));
  document.addEventListener("forge:snapshot", traer); // al reconectar
  document.addEventListener("htmx:afterSwap", () => {
    if (aviso) pintar();
    traer();
  });
  traer();
})(typeof window !== "undefined" ? window : globalThis);
