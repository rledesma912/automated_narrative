import { describe, expect, it } from "vitest";
import fs from "fs";
import path from "path";
import { situacion } from "../../../src/utils/situacion";

/** Spec-900 §4: un solo rótulo por situación en todas las pantallas del video. */
describe("situacion", () => {
  it("tiene un rótulo para cada clave que manda el Core", () => {
    const py = fs.readFileSync(path.join(process.cwd(), "../src/application/services/calabaza/situacion.py"), "utf8");
    const claves = [...py.match(/Clave = Literal\[([\s\S]*?)\]/)![1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
    expect([...situacion.CLAVES].sort()).toEqual(claves.sort());
  });

  it("dice cuántas faltan elegir; sin situación, sin empezar", () => {
    expect(situacion.chip({ clave: "falta_elegir", paso: 3, faltan: 8 }).texto).toBe("Falta elegir 8");
    expect(situacion.chip(null).texto).toBe("Sin empezar");
  });

  it("la pieza que sigue: la primera sin terminar", () => {
    const listo = { clave: "listo", paso: 4, faltan: 0 };
    const falta = { clave: "faltan_tomas", paso: 2, faltan: 0 };
    expect(situacion.siguiente({ intro: falta, outro: falta })).toBe("intro");
    expect(situacion.siguiente({ intro: listo, outro: falta })).toBe("outro");
    expect(situacion.siguiente({ intro: listo, outro: listo })).toBeNull();
  });
});
