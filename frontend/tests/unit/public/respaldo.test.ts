import { describe, expect, it } from "vitest";

// Spec-990 §4.1: qué nota de la copia va en el inicio, según lo que pasó y lo que hizo este navegador.
// eslint-disable-next-line @typescript-eslint/no-require-imports
const { nota, manana } = require("../../../public/js/respaldo.js");

const AHORA = new Date("2027-01-10T18:00:00").getTime();
const hecha = { clave: "hecha", id: "h1", pedido: "p1", texto: "ya la hizo alguien", texto_propio: "Listo" };
const toca = { clave: "toca", id: "toca", texto: "es hora", boton: "Hacer la copia" };

describe("la nota de la copia", () => {
  it("sin nada que decir, no aparece", () => {
    expect(nota(null, {}, AHORA)).toBeNull();
    expect(nota({ clave: "nada" }, {}, AHORA)).toBeNull();
  });
  it("es hora: se hace o se deja para mañana", () => {
    expect(nota(toca, {}, AHORA)).toMatchObject({ boton: "Hacer la copia", tarde: true });
    const hasta = manana(AHORA);
    expect(new Date(hasta).getDate()).toBe(11);
    expect(nota(toca, { hasta }, AHORA)).toBeNull();
    expect(nota(toca, { hasta }, hasta + 1)).not.toBeNull();
  });
  it("mientras se hace gira, aunque haya dicho «Más tarde»", () => {
    expect(nota({ clave: "en_curso", texto: "Juntando todo…" }, { hasta: AHORA + 1 }, AHORA)).toMatchObject({ gira: true });
  });
  it("a quien la pidió le dice «Listo»; al resto, que ya la hizo alguien", () => {
    expect(nota(hecha, { pedido: "p1" }, AHORA).texto).toBe("Listo");
    expect(nota(hecha, { pedido: "otro" }, AHORA).texto).toBe("ya la hizo alguien");
    expect(nota(hecha, {}, AHORA).texto).toBe("ya la hizo alguien");
    expect(nota(hecha, { cerrada: "h1" }, AHORA)).toBeNull();
  });
  it("la que nadie pidió se cuenta solo a quien estaba viendo el aviso", () => {
    expect(nota({ ...hecha, pedido: "", de_fondo: true }, {}, AHORA)).toBeNull();
    expect(nota({ ...hecha, pedido: "", de_fondo: true }, { veia: true }, AHORA)).not.toBeNull();
  });
  it("si falló, se puede probar de nuevo", () => {
    expect(nota({ clave: "fallo", id: "f", texto: "x", boton: "Probar de nuevo" }, {}, AHORA)).toMatchObject({ tono: "error", boton: "Probar de nuevo" });
  });
});
