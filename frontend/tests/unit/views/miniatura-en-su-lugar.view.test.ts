import { describe, it, expect } from "vitest";
import ejs from "ejs";
import path from "path";

/** Spec-840: la casilla «Lo dibujé en el lugar donde va», «¿Qué está haciendo?» y las pistas. */
const vista = path.join(process.cwd(), "src/views/miniaturas/historia.ejs");
const render = (input: Record<string, unknown> = {}, batches: unknown[] = [], texts: unknown = null) =>
  ejs.renderFile(vista, {
    story: { id: "s-1", title: "El monte prohibido" },
    thumb: {
      input: { figure: "entidad", figure_description: "", place_description: "", color: "desaturado", tone: "", ...input },
      batches,
      tonos: [{ id: "gris_azul", nombre: "Gris frío azulado" }],
      plantillas: [
        { id: "A_der", nombre: "Figura a la derecha" },
        { id: "fiel", nombre: "Como la dibujaste" },
        { id: "parecida_pose", nombre: "Parecida: otra pose" },
      ],
      tono_propuesto: "gris_azul",
      comfy_disponible: true,
      texts,
    },
    bust: 1,
  });
const texto = (html: string) => html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");

describe("la composición de Yael (Spec-840)", () => {
  it("la casilla se autoguarda y refleja lo guardado", async () => {
    const sin = await render();
    expect(sin).toMatch(/<input type="checkbox" name="en_su_lugar" data-campo/);
    expect(sin).not.toMatch(/name="en_su_lugar"[^>]*checked/);
    expect(texto(sin)).toContain("Lo dibujé en el lugar donde va en el escenario");
    expect(texto(sin)).toContain("no lo movemos");
    expect(await render({ en_su_lugar: true })).toMatch(/name="en_su_lugar"[^>]*checked/);
  });

  it("«¿Qué está haciendo?» es un campo con lo guardado", async () => {
    const html = await render({ figure_action: "Está entrando por la ventana" });
    expect(html).toMatch(/<textarea id="m-accion" name="figure_action"[^>]*data-campo/);
    expect(html).toContain(">Está entrando por la ventana</textarea>");
  });

  it("las pistas ya no piden lo contrario (P4)", async () => {
    const t = texto(await render());
    expect(t).toContain("Lo que hace y dónde está va en «¿Qué está haciendo?»");
    // Spec-970 §6: entero y por separado; esconderlo es trabajo del sistema
    expect(t).toContain("Dibujalo solo, entero y sin fondo, aunque después quede medio escondido");
    expect(t).toContain("Contá cinco cosas: qué hace y hacia dónde mira, qué lo tapa");
    expect(t).toContain("nombrá lo que se pueda confundir: un cuadro, una ventana, un espejo");
    expect(t).not.toContain("no lo que hace");
  });

  it("las opciones de la casilla con su nombre, y sin la nota del tronco", async () => {
    const tanda = { n: 2, color: "desaturado", tone: "gris_azul", images: [{ template: "fiel" }, { template: "parecida_pose" }] };
    const html = await render({ en_su_lugar: true }, [tanda], { a_medio_ver: "mucho", relacion: "entra por la ventana" });
    expect(texto(html)).toContain("Como la dibujaste");
    expect(texto(html)).toContain("Parecida: otra pose");
    expect(html).not.toContain("data-a-medio-ver");
  });

  it("las 4 se abren grandes en el visor", async () => {
    const tanda = { n: 2, color: "desaturado", tone: "gris_azul", images: [{ template: "fiel" }, { template: "parecida_pose" }] };
    const html = await render({}, [tanda]);
    expect(html.match(/data-visor-item/g)).toHaveLength(2);
    expect(html).toContain('aria-label="Ver grande: Como la dibujaste"');
    expect(html).toContain("<dialog");
    expect(html).toContain("/js/visor.js");
  });
});
