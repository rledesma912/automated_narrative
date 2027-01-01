import { describe, it, expect } from "vitest";
import ejs from "ejs";
import path from "path";

/** Spec-980: las vistas de «Ideas». */
const vista = (v: string) => path.join(process.cwd(), `src/views/ideas/${v}.ejs`);
const base = {
  preguntas: [{ id: "quien", texto: "¿A quién le pasa?" }, { id: "raro", texto: "¿Qué es lo raro?" }],
  niveles: [{ id: "ya", nombre: "Para contar ya" }, { id: "algo", nombre: "Tiene algo" }, { id: "verde", nombre: "Está verde" }],
  topes: { texto: 2000, respuesta: 2000, sinopsis: 20000 },
};
const idea = (id: string, extra: Record<string, unknown> = {}) => ({
  id, texto: `Idea ${id}`, respuestas: {}, respondidas: 0, sinopsis: "", nivel: "verde", story_id: null, story_title: null, ...extra,
});

describe("ideas: la lista", () => {
  const render = (ideas: unknown[], sinDatos = false) => ejs.renderFile(vista("index"), { ...base, ideas, sinDatos });

  it("tres columnas; cada idea en la suya, escapada, con cuánto respondió", async () => {
    const html = await render([idea("a", { nivel: "ya", respondidas: 1 }), idea("b", { texto: "<b>hola</b>", sinopsis: "s" })]);
    expect(html.match(/data-nivel="/g)).toHaveLength(3);
    const ya = html.slice(html.indexOf('data-nivel="ya"'), html.indexOf('data-nivel="algo"'));
    expect(ya).toContain('data-idea="a"');
    expect(ya).toContain("1 de 2");
    expect(html).toContain("&lt;b&gt;hola&lt;/b&gt;");
    expect(html).toContain("Con sinopsis");
    expect(html).not.toContain("data-ya-relatos");
  });

  it("las que ya son relatos salen de las columnas y quedan abajo con su link", async () => {
    const html = await render([idea("a", { story_id: "h1", story_title: "El faro" })]);
    expect(html).not.toContain('data-idea="a"');
    expect(html).toContain("Ya son relatos (1)");
    expect(html).toContain('href="/asistente/h1/escaleta"');
  });

  it("si no se pudieron traer, lo dice en vez de mostrar una lista vacía", async () => {
    const html = await render([], true);
    expect(html).toContain("Están guardadas");
    expect(html).not.toContain("data-idea-nueva");
  });
});

describe("ideas: una idea por dentro", () => {
  const sin = { parecidas: [], muy_usado: [] };
  const render = (i: unknown, pistas: unknown = sin) =>
    ejs.renderFile(vista("_panel"), { ...base, idea: i, pistas, historias: [{ id: "h1", title: "El faro" }] });

  it("las preguntas, y «Empezar el relato» apagado sin sinopsis", async () => {
    expect(await render(idea("a", { respuestas: { quien: "A ella" } }))).toMatch(/data-campo="respuesta:quien"[^>]*>A ella</);
    expect(await render(idea("a"))).toMatch(/data-idea-empezar disabled/);
    expect(await render(idea("a", { sinopsis: "s" }))).not.toMatch(/data-idea-empezar disabled/);
  });

  it("las pistas dicen qué comparten; sin pistas no dice nada", async () => {
    const html = await render(idea("a"), {
      parecidas: [{ tipo: "historia", id: "h1", titulo: "El faro", palabras: ["isla", "luz"] }],
      muy_usado: ["huellas enormes"],
    });
    expect(html).toContain("isla, luz");
    expect(html).toContain("Esto ya se usó mucho: huellas enormes.");
    expect(await render(idea("a"))).not.toContain("Se parece a");
  });

  it("si ya es un relato: el link y «Volver a la lista», sin volver a empezarlo", async () => {
    const html = await render(idea("a", { story_id: "h1", story_title: "El faro", sinopsis: "s" }));
    expect(html).toContain("data-idea-soltar");
    expect(html).not.toContain("data-idea-empezar");
    expect(html).toContain("data-idea-borrar");
  });
});
