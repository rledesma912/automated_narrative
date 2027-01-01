import { describe, it, expect } from "vitest";
import ejs from "ejs";
import path from "path";

/** Spec-850: el texto en la miniatura. */
const vista = path.join(process.cwd(), "src/views/miniaturas/historia.ejs");
const titulo = (palabras: string[], acento: number[] = []) => ({
  palabras, acento, color: "rojo", maximo: 60, cuadro: [1280, 720], duracion: [200, 100], aire: 30, letra: [24, 260], renglones: 4,
  colores: [{ id: "naranja", nombre: "Naranja" }, { id: "rojo", nombre: "Rojo" }],
  disenos: { grande: "Letra grande", sobrio: "Sobrio" },
});
const tanda = (titles: unknown[] = [], title_tried = "") => ({
  n: 2, color: "desaturado", tone: "gris_azul", images: [{ template: "fiel" }], titles, title_tried,
});
const render = (t: unknown, batches: unknown[] = []) =>
  ejs.renderFile(vista, {
    story: { id: "s-1", title: "El monte" },
    thumb: {
      input: { figure: "entidad", figure_description: "", place_description: "", color: "desaturado", tone: "" },
      batches, titulo: t, tonos: [], plantillas: [{ id: "fiel", nombre: "Como la dibujaste" }],
      tono_propuesto: "gris_azul", comfy_disponible: true, texts: null,
    },
    bust: 1,
  });

describe("el texto de la miniatura (Spec-850)", () => {
  it("sin tanda o sin frase no se puede poner", async () => {
    expect(await render(titulo([]))).toMatch(/data-poner-texto[^>]*disabled/);
    expect(await render(titulo(["No"]))).toMatch(/data-poner-texto[^>]*disabled/);
    expect(await render(titulo(["No"]), [tanda()])).not.toMatch(/data-poner-texto[^>]*disabled/);
  });

  it("las palabras se tocan y la de color viene marcada", async () => {
    const html = await render(titulo(["No", "abras"], [1]), [tanda()]);
    expect(html).toMatch(/value="1" class="peer sr-only" data-palabra checked/);
    expect(html).not.toMatch(/value="0" class="peer sr-only" data-palabra checked/);
    expect(html).toMatch(/value="rojo"[^>]*data-color-texto checked/);
  });

  it("las dos con texto se ven, se descargan y cambian de lugar", async () => {
    const puestos = [{ design: "grande", template: "fiel", lines: [2], cortes: { 1: [2] } }, { design: "sobrio", template: "fiel", revisar: true }];
    const html = await render(titulo(["No", "abras"], [1]), [tanda(puestos, "No abras")]);
    expect(html).toContain("titulo_grande.jpg");
    expect(html).toContain('data-otro-lugar="sobrio"');
    expect(html).toContain('download="miniatura_texto_grande.jpg"');
    expect(html).not.toContain("data-no-entra");
    // Spec-950: se acomoda a mano, y avisa si no había un lugar libre
    expect(html.match(/data-acomodar="/g)).toHaveLength(2);
    expect(html.match(/name="acomodar_renglones"/g)).toHaveLength(4);
    expect(html).toContain("data-revisar");
    expect(html).toMatch(/nota-forge--info hidden" data-cambio-texto/);
  });

  it("avisa si cambió el texto, si antes no entraba y si es largo", async () => {
    expect(await render(titulo(["Otra"]), [tanda([], "No abras")])).not.toMatch(/nota-forge--info hidden" data-cambio-texto/);
    expect(await render(titulo(["No", "abras"]), [tanda([], "No abras")])).toContain("Antes este texto no entraba");
    expect(await render(titulo("a b c d e f".split(" ")))).not.toMatch(/mt-2 hidden" data-texto-largo/);
  });
});
