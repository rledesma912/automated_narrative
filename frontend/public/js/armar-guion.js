/**
 * «Armar el guion para el video» (Spec-610), el mismo botón en «El relato» y en
 * «Para el video» (Spec-870). Todo [data-armar-guion="<narrative_id>"] con data-story-id
 * y data-detalle:
 *   1. pregunta con ForgeConfirm;
 *   2. POST /api/v1/stories/{id}/jobs {kind: video_script, narrative_id};
 *   3. 202 → el modal de la IA (ForgeIaModal) y, al terminar, la página del video;
 *      409 u otro error → la nota [data-guion-error="<narrative_id>"].
 *
 * Se carga una vez por pestaña (en el layout): bajo hx-boost el listener sigue vivo.
 * UMD para testearlo en Vitest con `run(btn, deps)`.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.ForgeArmarGuion = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const OCUPADA = "La IA ya está trabajando en esta historia: esperá a que termine.";
  const FALLO = "No se pudo armar el guion. Probá de nuevo.";

  /** Corre el flujo para un botón; `deps` reemplaza al navegador en los tests. */
  async function run(btn, deps) {
    const narrativeId = btn.dataset.armarGuion;
    const storyId = btn.dataset.storyId;
    const ok = await deps.confirm({
      title: "¿Armar el guion para el video?",
      message: btn.dataset.detalle,
      confirmLabel: "Armar el guion",
    });
    if (!ok) return "cancelado";
    deps.clearError();
    const resp = await deps.fetch(`/api/v1/stories/${storyId}/jobs`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kind: "video_script", narrative_id: narrativeId }),
    });
    if (resp.status !== 202) {
      deps.error(resp.status === 409 ? OCUPADA : FALLO);
      return "error";
    }
    const job = await resp.json();
    deps.modal(job, {
      titulo: "Armando el guion para el video…",
      detalle: "Reparte el relato en bloques, escribe la intro y el outro de la calabaza y arma lo que va en pantalla.",
      onDone: () => deps.go(`/historia/${storyId}/relatos/${narrativeId}/video`),
    });
    return "lanzado";
  }

  /** El flujo con el navegador de verdad. */
  function start(btn) {
    const nota = () => document.querySelector(`[data-guion-error="${btn.dataset.armarGuion}"]`);
    return run(btn, {
      confirm: (o) => window.ForgeConfirm.ask(o),
      fetch: (url, init) => window.fetch(url, init),
      modal: (job, o) => window.ForgeIaModal.open(job, o),
      go: (url) => (window.location.href = url),
      error: (texto) => {
        const p = nota();
        if (!p) return;
        p.textContent = texto;
        p.classList.remove("hidden");
      },
      clearError: () => {
        const p = nota();
        if (p) p.classList.add("hidden");
      },
    });
  }

  if (typeof document !== "undefined") {
    document.addEventListener("click", (e) => {
      const btn = e.target.closest && e.target.closest("[data-armar-guion]");
      if (!btn || btn.disabled) return;
      start(btn);
    });
  }

  return { run, start };
});
