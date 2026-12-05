import { describe, it, expect, vi } from "vitest";
import path from "path";

/** Spec-870 T3.1: «Armar el guion» es el mismo en «El relato» y en «Para el video». */
// eslint-disable-next-line @typescript-eslint/no-require-imports
const guion = require(path.join(process.cwd(), "public/js/armar-guion.js"));

const boton = () => ({ dataset: { armarGuion: "n-1", storyId: "s-1", detalle: "Tarda ≈ 2 min." } });

function deps(over: Record<string, unknown> = {}) {
  return {
    confirm: vi.fn(async () => true),
    fetch: vi.fn(async () => ({ status: 202, json: async () => ({ job_id: "j-1" }) })),
    modal: vi.fn(),
    go: vi.fn(),
    error: vi.fn(),
    clearError: vi.fn(),
    ...over,
  };
}

describe("armar-guion", () => {
  it("pregunta con el detalle del botón", async () => {
    const d = deps();
    await guion.run(boton(), d);
    expect(d.confirm).toHaveBeenCalledWith({
      title: "¿Armar el guion para el video?",
      message: "Tarda ≈ 2 min.",
      confirmLabel: "Armar el guion",
    });
  });

  it("cancelar no pide nada", async () => {
    const d = deps({ confirm: vi.fn(async () => false) });
    expect(await guion.run(boton(), d)).toBe("cancelado");
    expect(d.fetch).not.toHaveBeenCalled();
    expect(d.modal).not.toHaveBeenCalled();
  });

  it("pide el job video_script de esa versión y abre el modal; al terminar, a la página del video", async () => {
    const d = deps();
    expect(await guion.run(boton(), d)).toBe("lanzado");
    expect(d.fetch).toHaveBeenCalledWith("/api/v1/stories/s-1/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kind: "video_script", narrative_id: "n-1" }),
    });
    expect(d.clearError).toHaveBeenCalled();
    const [job, opciones] = d.modal.mock.calls[0];
    expect(job).toEqual({ job_id: "j-1" });
    expect(opciones.titulo).toBe("Armando el guion para el video…");
    opciones.onDone();
    expect(d.go).toHaveBeenCalledWith("/historia/s-1/relatos/n-1/video");
  });

  it("con la IA trabajando (409) lo dice", async () => {
    const d = deps({ fetch: vi.fn(async () => ({ status: 409, json: async () => ({}) })) });
    expect(await guion.run(boton(), d)).toBe("error");
    expect(d.error).toHaveBeenCalledWith("La IA ya está trabajando en esta historia: esperá a que termine.");
    expect(d.modal).not.toHaveBeenCalled();
  });

  it("otro error: probá de nuevo", async () => {
    const d = deps({ fetch: vi.fn(async () => ({ status: 500, json: async () => ({}) })) });
    expect(await guion.run(boton(), d)).toBe("error");
    expect(d.error).toHaveBeenCalledWith("No se pudo armar el guion. Probá de nuevo.");
  });
});
