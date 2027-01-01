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
    expect(html).toMatch(/data-leer-escena[\s\S]*?Que la IA la lea y la acomode\s*</);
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

describe("la maqueta y los avisos (Spec-970)", () => {
  const mockup = { camino: "dibujo", hay_muneco: false, viejo: false, avisos: [{ tipo: "luz_de_tela", texto: "Va con la luz de atrás." }] };

  it("sin maqueta no hay nada que elegir", async () => {
    const html = await render({ scene: escena });
    expect(html).not.toMatch(/data-maqueta[\s>]/);
    expect(html).not.toContain('name="framing"');
  });

  it("muestra los dos encuadres, con los dos elegidos, y las notas de lo que choca", async () => {
    const html = await render({ scene: { ...escena, avisos: [{ tipo: "manos", texto: "Ninguna agarra la tela." }] }, mockup });
    expect(html).toContain("/mockup/1.png");
    expect(html).toContain("/mockup/2.png");
    expect(html).toMatch(/name="framing" value=""[^>]*checked/);
    expect(html).toContain("Ninguna agarra la tela.");
    expect(html).toContain("Va con la luz de atrás.");
    expect(html).not.toContain('name="pose"');
    expect(html).toMatch(/nota-forge--info hidden" data-maqueta-vieja/);
  });

  it("si cambió algo, ofrece verla de nuevo; con un muñeco posible, se elige la pose", async () => {
    const html = await render({ scene: escena, mockup: { ...mockup, viejo: true, hay_muneco: true } }, { framing: "2", pose: "dibujo" });
    expect(html).toMatch(/nota-forge--info " data-maqueta-vieja/);
    expect(html).toContain("data-ver-como-queda");
    expect(html).toMatch(/name="framing" value="2"[^>]*checked/);
    expect(html).toMatch(/name="pose" value="dibujo"[^>]*checked/);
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
    expect(vieja).not.toContain("data-revisar");
    expect(await render(tanda({ revisar: true }))).toContain("data-revisar"); // Spec-970 D6
  });
});
