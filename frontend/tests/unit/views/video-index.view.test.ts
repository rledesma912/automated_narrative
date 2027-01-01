import { describe, it, expect } from "vitest";
import ejs from "ejs";
import path from "path";
import { situacion } from "../../../src/utils/situacion";

/** Spec-900 §3.1 y §3.2 (antes Spec-870): «Videos» en el menú y la lista para elegir historia. */
const vista = path.join(process.cwd(), "src/views/video/index.ejs");
const sidebar = path.join(process.cwd(), "src/views/partials/sidebar.ejs");
const inicio = path.join(process.cwd(), "src/views/home.ejs");

const sinEmpezar = { clave: "sin_empezar", paso: 1, faltan: 0 };
const fila = (extra: Record<string, unknown> = {}) => ({
  story_id: "s1",
  title: "El monte prohibido",
  structure: "medio",
  narrative_id: "n1",
  con_guion: false,
  estado: null,
  nueva_sin_guion_id: null,
  trabajando: false,
  trabajo: null,
  intro: null,
  outro: null,
  ia_disponible: true,
  ia_nota: null,
  ...extra,
});
const empezada = (extra: Record<string, unknown> = {}) =>
  fila({ con_guion: true, estado: "al_dia", intro: sinEmpezar, outro: sinEmpezar, ...extra });
const render = (historias: unknown[], estimateLabels: Record<string, string> = {}) =>
  ejs.renderFile(vista, { historias, estimateLabels, situacion });

describe("Videos: elegir la historia", () => {
  it("sin relatos: una nota y ningún grupo", async () => {
    const html = await render([]);
    expect(html).toContain("Todavía no hay relatos.");
    expect(html).not.toContain("data-grupo");
  });

  it("solo nuevas: «Empezar» con su tiempo, sin el grupo de las empezadas", async () => {
    const html = await render([fila()], { video_script: "≈ 2 min" });
    expect(html).toContain('data-grupo="nuevas"');
    expect(html).not.toContain('data-grupo="empezadas"');
    expect(html).toMatch(/data-armar-guion="n1"[^>]*data-story-id="s1"[^>]*>Empezar</);
    expect(html).toContain("Tarda ≈ 2 min.");
    expect(html).toContain('data-guion-error="n1"');
    expect(html).not.toContain('href="/historia/s1/relatos/n1/video"');
  });

  it("empezada: en qué andan el intro y el outro, y «Seguir» lleva a la historia", async () => {
    const html = await render([
      empezada({ intro: { clave: "listo", paso: 4, faltan: 0 }, outro: { clave: "falta_elegir", paso: 3, faltan: 4 } }),
    ]);
    expect(html).not.toContain('data-grupo="nuevas"');
    expect(html).toMatch(/Intro <span class="chip-forge chip-forge--cumple">Listo para descargar</);
    expect(html).toMatch(/Outro <span class="chip-forge chip-forge--parcial">Falta elegir 4</);
    expect(html).toMatch(/href="\/historia\/s1\/relatos\/n1\/video"[^>]*>Seguir</);
    expect(html).not.toContain("data-armar-guion");
  });

  it("las empezadas van primero, aunque sean más viejas", async () => {
    const html = await render([fila({ title: "La nueva" }), empezada({ title: "La empezada" })]);
    expect(html.indexOf("La empezada")).toBeLessThan(html.indexOf("La nueva"));
  });

  it("si el relato cambió, lo dice", async () => {
    expect(await render([empezada({ estado: "cambiaron_parrafos" })])).toContain("El relato cambió");
    expect(await render([empezada()])).not.toContain("El relato cambió");
  });

  it("versión más nueva: el botón sobre esa versión", async () => {
    const html = await render([empezada({ nueva_sin_guion_id: "n2" })]);
    expect(html).toContain("Hay una versión más nueva del relato");
    expect(html).toMatch(/data-armar-guion="n2"[^>]*>Empezar con la nueva</);
    expect(html).toContain('data-guion-error="n2"');
  });

  it("con la IA del largo apagada: el botón no se puede usar y dice por qué", async () => {
    const html = await render([fila({ ia_disponible: false, ia_nota: "Por ahora no se pueden escribir historias medias" })]);
    expect(html).toMatch(/data-ia-apagada disabled[^>]*data-armar-guion="n1"/);
    expect(html).toContain("Por ahora no se pueden escribir historias medias");
  });

  it("trabajando: dice qué está haciendo y no deja empezar otra cosa", async () => {
    const tomas = { trabajando: true, trabajo: { kind: "calabaza_video", cual: "intro", paso: "tomas" } };
    expect(await render([empezada(tomas)])).toContain("Haciendo las tomas del intro");
    const html = await render([fila({ trabajando: true, trabajo: { kind: "full_generation" } })]);
    expect(html).toContain("La IA está trabajando");
    expect(html).toMatch(/disabled[^>]*data-armar-guion="n1"/);
  });

  it("ningún botón lleno: es una lista, no hay uno que sea el que sigue", async () => {
    const html = (await render([fila(), empezada()])).split('id="ia-modal"')[0];
    expect(html).not.toMatch(/btn-forge-sm\b/);
  });

  it("no habla de guion", async () => {
    const texto = (await render([fila(), empezada()])).replace(/<[^>]+>/g, " ");
    expect(texto).not.toMatch(/gui[oó]n/i);
  });
});

describe("El menú y el inicio", () => {
  const menu = (activePage: string, extra = {}) => ejs.renderFile(sidebar, { activePage, ...extra });

  it("dos grupos: el que escribe y el que hace el video", async () => {
    const html = await menu("home");
    const orden = ["Escribir", "Ideas", "Nuevo relato", "Mis historias", "El video", "Videos", "Miniaturas"].map((t) => html.indexOf(`>${t}<`));
    expect(orden.every((x) => x > 0)).toBe(true);
    expect([...orden].sort((a, b) => a - b)).toEqual(orden);
    expect(html).not.toContain("Para el video");
    expect(html).not.toContain("Tablero");
    expect(await menu("home", { tablero: true })).toContain("Tablero");
  });

  it("se marca en «Videos»", async () => {
    expect(await menu("video")).toMatch(/href="\/video" class="nav-link-forge nav-link-forge-active"/);
  });

  it("el inicio tiene tres puertas del mismo peso", async () => {
    const html = await ejs.renderFile(inicio, {});
    for (const href of ["/nuevo", "/video", "/miniaturas"]) {
      expect(html).toMatch(new RegExp(`<a href="${href}" class="btn-forge-sm">`));
    }
  });
});
