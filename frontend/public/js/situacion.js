/**
 * En qué anda el intro o el outro de la Calabaza, dicho con palabras (Spec-900 §4). El Core
 * decide la situación ({ clave, paso, faltan }); acá están los rótulos, uno solo para «Videos»,
 * la historia y los pasos. UMD: lo usan también las vistas (`app.locals.situacion`).
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.ForgeSituacion = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const CHIPS = {
    sin_texto: ["Sin texto", "falta"],
    sin_empezar: ["Sin empezar", "info"],
    faltan_tomas: ["Falta hacer las tomas", "parcial"],
    falta_elegir: ["Falta elegir", "parcial"],
    para_armar: ["Listo para armar", "info"],
    listo: ["Listo para descargar", "cumple"],
    cambio: ["Cambiaste algo", "parcial"],
  };

  /** El chip de una pieza: { texto, variante }. */
  function chip(s) {
    const [texto, variante] = CHIPS[(s && s.clave) || "sin_empezar"] || CHIPS.sin_empezar;
    return { texto: s && s.clave === "falta_elegir" ? `${texto} ${s.faltan}` : texto, variante };
  }

  const PASOS = {
    voz: "Haciendo la voz",
    tomas: "Haciendo las tomas",
    toma: "Haciendo otra toma",
    armar: "Armando el video",
  };

  /** Qué se está haciendo en la historia ({ kind, cual, paso }), o "" si nada. */
  function haciendo(trabajo) {
    if (!trabajo) return "";
    if (trabajo.kind === "calabaza_video") return `${PASOS[trabajo.paso] || "Trabajando"} del ${trabajo.cual}`;
    if (trabajo.kind === "video_script") return "Empezando el video";
    if (["thumbnail_build", "thumbnail_scene", "thumbnail_light"].includes(trabajo.kind)) return "Haciendo las miniaturas";
    return "La IA está trabajando";
  }

  /** La pieza que sigue: la primera sin terminar, o null con todo listo. */
  function siguiente(piezas) {
    return ["intro", "outro"].find((c) => !piezas[c] || piezas[c].clave !== "listo") || null;
  }

  return { chip, haciendo, siguiente, CLAVES: Object.keys(CHIPS) };
});
