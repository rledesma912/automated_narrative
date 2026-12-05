import { describe, it, expect } from "vitest";
import ejs from "ejs";
import path from "path";

/** Spec-870: «Para el video» en el menú y su lista de historias. */
const vista = path.join(process.cwd(), "src/views/video/index.ejs");
const sidebar = path.join(process.cwd(), "src/views/partials/sidebar.ejs");

const tarjeta = (extra: Record<string, unknown> = {}) => ({
  story_id: "s1",
  title: "El monte prohibido",
  structure: "medio",
  narrative_id: "n1",
  con_guion: false,
  estado: null,
  nueva_sin_guion_id: null,
  trabajando: false,
  ia_disponible: true,
  ia_nota: null,
  ...extra,
});
const render = (historias: unknown[], estimateLabels: Record<string, string> = {}) =>
  ejs.renderFile(vista, { historias, estimateLabels });

describe("Para el video: la lista", () => {
  it("sin relatos: la nota dice cómo se consigue uno", async () => {
    const html = await render([]);
    expect(html).toContain("nota-forge--info");
    expect(html).toContain("Todavía no hay relatos.");
  });

  it("sin guion: chip «Sin guion» y el botón para armarlo con su tiempo", async () => {
    const html = await render([tarjeta()], { video_script: "≈ 2 min" });
    expect(html).toContain("chip-forge--info");
    expect(html).toContain("Sin guion");
    expect(html).toMatch(/data-armar-guion="n1"[^>]*data-story-id="s1"/);
    expect(html).toContain("Tarda ≈ 2 min.");
    expect(html).toContain('data-guion-error="n1"');
    expect(html).not.toContain('href="/historia/s1/relatos/n1/video"');
  });

  it("guion al día: chip «Con guion» y va a la página del video", async () => {
    const html = await render([tarjeta({ con_guion: true, estado: "al_dia" })]);
    expect(html).toContain("chip-forge--cumple");
    expect(html).toContain("Con guion");
    expect(html).toContain('href="/historia/s1/relatos/n1/video"');
    expect(html).not.toContain("data-armar-guion");
  });

  it.each(["cambio_el_texto", "cambiaron_parrafos"])("guion viejo (%s): «El relato cambió» y va a la misma página", async (estado) => {
    const html = await render([tarjeta({ con_guion: true, estado })]);
    expect(html).toContain("chip-forge--parcial");
    expect(html).toContain("El relato cambió");
    expect(html).toContain('href="/historia/s1/relatos/n1/video"');
  });

  it("versión nueva sin guion: la pista y el botón sobre esa versión (D3)", async () => {
    const html = await render([tarjeta({ con_guion: true, estado: "al_dia", nueva_sin_guion_id: "n2" })]);
    expect(html).toContain("Hay una versión más nueva del relato, sin guion");
    expect(html).toMatch(/data-armar-guion="n2"[^>]*data-story-id="s1"/);
    expect(html).toContain("Armar el guion de la versión nueva");
    expect(html).toContain('data-guion-error="n2"');
  });

  it("con la IA del largo apagada: el botón no se puede usar", async () => {
    const html = await render([tarjeta({ ia_disponible: false, ia_nota: "Por ahora no se pueden escribir historias medias" })]);
    expect(html).toMatch(/data-ia-apagada disabled[^>]*data-armar-guion="n1"/);
  });

  it("con la IA trabajando: lo dice y el botón queda apagado", async () => {
    const html = await render([tarjeta({ trabajando: true })]);
    expect(html).toContain("La IA está trabajando");
    expect(html).toMatch(/disabled[^>]*data-armar-guion="n1"/);
  });

  it("el largo como en la galería: «Corto» y «Larga»; la media sin chip", async () => {
    const html = await render([
      tarjeta({ story_id: "c", structure: "corto" }),
      tarjeta({ story_id: "l", structure: "largo" }),
      tarjeta({ story_id: "m" }),
    ]);
    expect(html).toContain("data-corto");
    expect(html).toContain("data-larga");
    expect(html.match(/data-corto|data-larga/g)).toHaveLength(2);
  });

  it("los chips de cada tarjeta van en una lista (la calabaza suma el suyo después)", async () => {
    const html = await render([tarjeta()]);
    expect(html).toContain("data-video-chips");
  });

  it("el botón compartido se carga una vez, en el layout (como «Escribir el relato»)", async () => {
    const layout = await import("fs").then((fs) =>
      fs.readFileSync(path.join(process.cwd(), "src/views/partials/layout.ejs"), "utf8")
    );
    expect(layout).toContain("/js/armar-guion.js");
    expect(await render([tarjeta()])).toContain("/js/ia-modal.js");
  });
});

describe("Para el video: el menú", () => {
  const menu = (activePage: string) => ejs.renderFile(sidebar, { activePage });

  it("está antes de «Miniaturas»", async () => {
    const html = await menu("home");
    expect(html).toContain('href="/video"');
    expect(html.indexOf('href="/video"')).toBeLessThan(html.indexOf('href="/miniaturas"'));
    expect(html).toContain("Para el video");
  });

  it("se marca en /video y en la página del video", async () => {
    const html = await menu("video");
    expect(html).toMatch(/href="\/video" class="nav-link-forge nav-link-forge-active"/);
  });
});
