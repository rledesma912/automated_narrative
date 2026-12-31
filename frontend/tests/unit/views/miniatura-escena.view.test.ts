/**
 * Spec-960: «La escena» (lo que entendió la IA o lo que ella corrigió), el nombre de las miradas
 * propias y «Para editar» en cada foto.
 */
import { describe, it, expect } from "vitest";
import ejs from "ejs";
import path from "path";

const VISTA = path.join(__dirname, "../../../src/views/miniaturas/historia.ejs");

function render(extra: Record<string, unknown> = {}, input: Record<string, unknown> = {}): Promise<string> {
  return ejs.renderFile(VISTA, {
    story: { id: "s1", title: "La carpa" },
    bust: 1,
    thumb: {
      input: { figure: "entidad", figure_description: "", place_description: "", color: "desaturado", tone: "", ...input },
      batches: [], tonos: [], luces: [], plantillas: [{ id: "toma_1", nombre: "Otra mirada 1" }], comfy_disponible: true,
      ...extra,
    },
  });
}

const escena = { entendi: "Está entrando a la carpa.", miedo: "La tela es finita." };

describe("«La escena» (Spec-960)", () => {
  it("vacía, ofrece que la IA la lea", async () => {
    const html = await render();
    expect(html).toMatch(/data-leer-escena[\s\S]*?Que la IA la lea\s*</);
    expect(html).not.toContain("data-miedo");
  });

  it("muestra lo que entendió la IA y qué da miedo", async () => {
    const html = await render({ scene: escena });
    expect(html).toContain(">Está entrando a la carpa.</textarea>");
    expect(html).toContain("La tela es finita.");
    expect(html).toContain('data-corregida=""');
  });

  it("lo que ella corrigió manda", async () => {
    const html = await render({ scene: escena }, { scene_text: "Se asoma apenas." });
    expect(html).toContain(">Se asoma apenas.</textarea>");
    expect(html).toContain('data-corregida="1"');
    expect(html).not.toContain("La tela es finita.");
  });
});

describe("las fotos (Spec-960)", () => {
  const tanda = (img: Record<string, unknown>) =>
    ({ batches: [{ n: 2, color: "desaturado", tone: "x", images: [{ template: "toma_1", ...img }] }] });

  it("la mirada propia lleva su nombre y se puede pedir más clara", async () => {
    const html = await render(tanda({ nombre: "Desde abajo", sin_color: true, clara: false }));
    expect(html).toContain("Desde abajo");
    expect(html).toContain("/images/2/toma_1/sin_color.png");
    expect(html).toContain('data-aclarar="toma_1"');
  });

  it("con la más clara hecha, se descarga; una foto vieja sin nada para editar no la ofrece", async () => {
    const hecha = await render(tanda({ sin_color: true, clara: true }));
    expect(hecha).toContain("/images/2/toma_1/clara.jpg");
    expect(hecha).not.toContain("data-aclarar");
    const vieja = await render(tanda({}));
    expect(vieja).not.toContain("data-para-editar");
    expect(vieja).toContain("Otra mirada 1");
  });
});
