import { describe, expect, it } from "vitest";
import ejs from "ejs";
import path from "path";
import { situacion } from "../../../src/utils/situacion";

/** Spec-900 §3.3: la historia, qué querés hacer. */
const vista = path.join(process.cwd(), "src/views/video/historia.ejs");
const s = (clave: string, paso = 1, faltan = 0) => ({ situacion: { clave, paso, faltan }, voz_segundos: null });
const render = (over: Record<string, unknown> = {}) =>
  ejs.renderFile(vista, {
    story: { id: "s1", title: "El monte prohibido" },
    relato: { id: "r1" },
    script: { calabaza: { intro: "uno ".repeat(50), outro: "dos ".repeat(100) }, momentos: [1, 2, 3], estado: { estado: "al_dia" } },
    actos: [],
    lectura: { palabras_por_minuto: 150 },
    calabaza: { trabajo: null, intro: s("sin_empezar"), outro: s("sin_empezar") },
    base: "/historia/s1/relatos/r1",
    versionNueva: null,
    situacion,
    ...over,
  });
const pagina = (html: string) => html.split('id="ia-modal"')[0];
const llenos = (html: string) => [...pagina(html).matchAll(/class="btn-forge-sm[^"]*"[^>]*>([^<]*)</g)].map((m) => m[1].trim());

describe("la historia: qué querés hacer", () => {
  it("un solo botón lleno, el de la pieza que sigue", async () => {
    expect(llenos(await render())).toEqual(["Hacer el intro"]);
    const conIntro = { trabajo: null, intro: s("listo", 4), outro: s("falta_elegir", 3, 5) };
    const html = await render({ calabaza: conIntro });
    expect(llenos(html)).toEqual(["Elegir las tomas"]);
    expect(html).toContain("Falta elegir 5");
  });

  it("con todo listo no hay ninguno lleno", async () => {
    expect(llenos(await render({ calabaza: { trabajo: null, intro: s("listo", 4), outro: s("listo", 4) } }))).toEqual([]);
  });

  it("mientras trabaja lo dice en su pieza y ofrece ver cómo va", async () => {
    const html = await render({
      calabaza: { trabajo: { kind: "calabaza_video", cual: "outro", paso: "tomas" }, intro: s("listo", 4), outro: s("faltan_tomas", 2) },
    });
    expect(html).toMatch(/data-pieza="outro"[\s\S]*Haciendo las tomas del outro[\s\S]*Ver cómo va/);
    expect(llenos(html)).toEqual([]);
  });

  it("cuánto duran: la voz si ya está; si no, la cuenta de palabras", async () => {
    const html = await render({
      calabaza: { trabajo: null, intro: { ...s("listo", 4), voz_segundos: 27.8 }, outro: s("sin_empezar") },
    });
    expect(html).toContain("Dura 28 segundos.");
    expect(html).toContain("Unos 40 segundos.");
  });

  it("lo demás sigue estando, con menos protagonismo", async () => {
    const html = await render();
    for (const href of ["/video/intro", "/video/outro", "/video/imagenes", "/video/lectura", "/corregir"]) {
      expect(html).toContain(`href="/historia/s1/relatos/r1${href}"`);
    }
    const opciones = html.slice(html.indexOf("data-mas-opciones"));
    expect(opciones).toContain("data-rearmar");
    expect(opciones).toContain("calabaza.txt");
  });

  it("una versión más nueva del relato se ofrece con su botón", async () => {
    expect(await render()).not.toContain("data-version-nueva");
    expect(await render({ versionNueva: "r2" })).toMatch(/data-armar-guion="r2" data-story-id="s1"/);
  });

  it("con la IA del largo apagada no se puede volver a empezar", async () => {
    const html = await render({ story: { id: "s1", title: "x", ia_disponible: false, ia_nota: "No hay." } });
    expect(html).toMatch(/data-ia-apagada disabled[^>]*data-rearmar/);
    expect(html).not.toContain("data-rearmar-detalle");
  });
});
