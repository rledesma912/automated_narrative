import { describe, it, expect } from "vitest";
import ejs from "ejs";
import path from "path";

/** Spec-890: «¿De dónde viene la luz?» y las pistas sin niebla. */
const vista = path.join(process.cwd(), "src/views/miniaturas/historia.ejs");
const LUCES = [
  { id: "oscuro", nombre: "Casi a oscuras", ayuda: "La noche, sin luz a la vista" },
  { id: "luna", nombre: "La luna", ayuda: "Si querés verla, dibujala" },
  { id: "atras", nombre: "Desde atrás", ayuda: "La figura recortada contra la luz" },
  { id: "cerca", nombre: "Una luz cerca", ayuda: "Una vela, un farol, el fuego, una linterna: dibujala donde está" },
];
const render = (luz = "oscuro", batches: unknown[] = []) =>
  ejs.renderFile(vista, {
    story: { id: "s-1", title: "Los excursionistas" },
    thumb: {
      input: { figure: "entidad", figure_description: "", place_description: "", color: "desaturado", tone: "", light: luz },
      batches,
      tonos: [{ id: "gris_azul", nombre: "Gris frío azulado" }],
      plantillas: [
        { id: "A_der", nombre: "Figura a la derecha" },
        { id: "dibujo_1", nombre: "Como la dibujaste 1" },
        { id: "fiel", nombre: "Como la dibujaste" },
      ],
      luces: LUCES,
      luz_efectiva: luz,
      tono_propuesto: "gris_azul",
      comfy_disponible: true,
      texts: null,
    },
    bust: 1,
  });
const texto = (html: string) => html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");

describe("la luz de la miniatura (Spec-890)", () => {
  it("las 4 luces con su nombre y su ayuda, en el escenario, y se autoguardan", async () => {
    const html = await render();
    const t = texto(html);
    expect(t).toContain("¿De dónde viene la luz?");
    for (const l of LUCES) {
      expect(t).toContain(l.nombre);
      expect(t).toContain(l.ayuda);
    }
    expect(html.match(/<input type="radio" name="light"[^>]*data-campo/g)).toHaveLength(4);
    expect(html.indexOf("data-luces")).toBeGreaterThan(html.indexOf('data-boceto="escenario"'));
  });

  it("la elegida queda marcada", async () => {
    const html = await render("cerca");
    expect(html).toMatch(/value="cerca" class="peer sr-only" checked/);
    expect(html).not.toMatch(/value="oscuro" class="peer sr-only" checked/);
  });

  it("las pistas: qué la tapa, sin niebla", async () => {
    const t = texto(await render());
    expect(t).toContain("Si algo lo tapa (una tela, una pared, un árbol), contá qué es y qué parte del cuerpo se ve");
    expect(t).toContain("Siempre es de noche.");
    expect(t).not.toContain("con niebla.");
    expect(t).toContain("dos que parten de tu dibujo con otro encuadre y una mirada muy de cerca");
  });

  it("las opciones nuevas y las de antes, con su nombre", async () => {
    const nueva = { n: 2, color: "desaturado", tone: "gris_azul", images: [{ template: "dibujo_1" }] };
    expect(texto(await render("oscuro", [nueva]))).toContain("Como la dibujaste 1");
    const vieja = { n: 1, color: "desaturado", tone: "gris_azul", images: [{ template: "fiel" }] };
    expect(texto(await render("oscuro", [vieja]))).toContain("Como la dibujaste");
  });
});
