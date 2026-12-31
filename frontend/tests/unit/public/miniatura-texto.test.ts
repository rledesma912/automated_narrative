import { describe, it, expect } from "vitest";
import path from "path";

/** Spec-950: las cuentas de «Acomodar». */
// eslint-disable-next-line @typescript-eslint/no-require-imports
const A = require(path.join(process.cwd(), "public/js/miniatura-texto.js"));
const CUADRO = [1280, 720];

describe("acomodar el texto", () => {
  it("no se sale del cuadro", () => {
    expect(A.adentro({ x: -5, y: 900 }, { w: 200, h: 100 }, CUADRO)).toEqual({ x: 0, y: 620 });
    expect(A.adentro({ x: 10.4, y: 10.6 }, { w: 200, h: 100 }, CUADRO)).toEqual({ x: 10, y: 11 });
    expect(A.adentro({ x: 50, y: 0 }, { w: 2000, h: 100 }, CUADRO)).toEqual({ x: 0, y: 0 });
  });
  it("la letra crece hasta que el bloque llena el cuadro o llega al tope", () => {
    expect(A.letraMaxima(100, { w: 640, h: 100 }, CUADRO, 260)).toBe(196);
    expect(A.letraMaxima(100, { w: 100, h: 100 }, CUADRO, 260)).toBe(260);
    expect(A.letraMaxima(100, { w: 2560, h: 100 }, CUADRO, 260)).toBe(49);
  });
  it("al cambiar de tamaño el centro no se mueve", () => {
    expect(A.centrado({ x: 100, y: 100 }, { w: 200, h: 100 }, { w: 100, h: 50 })).toEqual({ x: 150, y: 125 });
  });
});
