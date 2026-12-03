/**
 * El visor de imágenes (tablero, Spec-795; miniaturas, Spec-840): tocar un [data-visor-item] lo
 * abre grande en el <dialog> [data-visor]; ← → pasan, Esc, la «×» o tocar afuera cierran.
 *
 * UMD: en Node (Vitest) exporta las funciones puras; en el browser se engancha solo.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else {
    root.ForgeVisor = api;
    api.enganchar(root.document);
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  /** El índice siguiente (o anterior), dando la vuelta. */
  function mover(i, paso, total) {
    if (!total) return 0;
    return (((i + paso) % total) + total) % total;
  }

  function enganchar(doc) {
    if (!doc || doc.__forgeVisor) return;
    doc.__forgeVisor = true;
    let actual = 0;
    const visor = () => doc.querySelector("[data-visor]");
    const items = () => Array.from(doc.querySelectorAll("[data-visor-item]"));

    function mostrar(i) {
      const lista = items();
      const v = visor();
      if (!lista.length || !v) return;
      actual = mover(i, 0, lista.length);
      const it = lista[actual];
      const img = v.querySelector("[data-visor-img]");
      img.src = it.dataset.src;
      img.alt = it.dataset.leyenda || "";
      v.querySelector("[data-visor-leyenda]").textContent = it.dataset.leyenda || "";
      const varias = lista.length > 1;
      v.querySelector("[data-visor-anterior]").hidden = !varias;
      v.querySelector("[data-visor-siguiente]").hidden = !varias;
      if (!v.open) v.showModal();
    }

    doc.addEventListener("click", (e) => {
      const v = visor();
      if (!v) return;
      const t = e.target;
      const item = t.closest("[data-visor-item]");
      if (item) return mostrar(items().indexOf(item));
      if (t.closest("[data-visor-anterior]")) return mostrar(actual - 1);
      if (t.closest("[data-visor-siguiente]")) return mostrar(actual + 1);
      if (t === v || t.closest("[data-visor-cerrar]")) return v.close();
    });

    doc.addEventListener("keydown", (e) => {
      const v = visor();
      if (!v || !v.open) return;
      if (e.key === "ArrowLeft") mostrar(actual - 1);
      if (e.key === "ArrowRight") mostrar(actual + 1);
    });
  }

  return { mover, enganchar };
});
