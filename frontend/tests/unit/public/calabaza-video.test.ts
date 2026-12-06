/**
 * Spec-830: el video de la Calabaza en «La calabaza» (lo guía Lucas). Las decisiones de la
 * pantalla, sin DOM: el estado del chip, qué dice el botón de las tomas y cuándo se puede armar.
 */
import { describe, expect, it } from "vitest";
// eslint-disable-next-line @typescript-eslint/no-require-imports
const C = require("../../../public/js/calabaza-video.js");

const tramo = (n: number, tomas = 2, elegida: number | null = null) => ({
  n,
  texto: `Frase ${n}`,
  plano: n === 1 ? "medio" : "cerca",
  pose: "quieto",
  dura: 3,
  elegida,
  tomas: Array.from({ length: tomas }, (_, i) => ({ semilla: 11 + i, url: "/x.mp4", sirve: true, escala: 1 })),
});

const vista = (extra: Record<string, unknown> = {}) => ({
  cual: "intro",
  hay_texto: true,
  hay_voz: true,
  texto_al_dia: true,
  voz: "/voz.wav",
  voz_segundos: 27.8,
  tramos: [tramo(1), tramo(2)],
  tramos_sin_tomas: 0,
  faltan_tomas: 0,
  faltan_elegir: 2,
  tomas_hechas: 4,
  armado: null,
  estimado: { voz: 60, tomas: 1500, toma: 240, armar: 60 },
  ...extra,
});

describe("calabaza-video", () => {
  it("el chip dice en qué anda", () => {
    expect(C.estado(vista({ hay_texto: false }))[0]).toBe("Sin texto");
    expect(C.estado(vista({ hay_voz: false, texto_al_dia: false, tramos: [] }))[0]).toBe("Sin hacer");
    expect(C.estado(vista({ texto_al_dia: false }))[0]).toBe("Cambió el texto");
    expect(C.estado(vista({ faltan_tomas: 1 }))[0]).toBe("Faltan tomas");
    expect(C.estado(vista())[0]).toBe("Falta elegir 2");
    expect(C.estado(vista({ faltan_elegir: 0 }))[0]).toBe("Listo para armar");
    expect(C.estado(vista({ armado: { al_dia: true } }))).toEqual(["Listo para descargar", "cumple"]);
    expect(C.estado(vista({ armado: { al_dia: false } }))[0]).toBe("Desactualizado");
  });

  it("el botón de las tomas: armar, seguir o de nuevo; nada si ya están", () => {
    expect(C.botonTomas(vista({ hay_voz: false, texto_al_dia: false, tramos: [] }))).toBe("Armar las tomas");
    expect(C.botonTomas(vista({ tramos: [tramo(1, 0), tramo(2, 0)], faltan_tomas: 2 }))).toBe("Armar las tomas");
    expect(C.botonTomas(vista({ tramos: [tramo(1), tramo(2, 0)], faltan_tomas: 1 }))).toBe("Seguir armando las tomas");
    expect(C.botonTomas(vista({ texto_al_dia: false }))).toBe("Armar las tomas de nuevo");
    expect(C.botonTomas(vista())).toBeNull();
  });

  it("se arma solo con una toma elegida en cada tramo", () => {
    expect(C.puedeArmar(vista())).toBe(false);
    expect(C.puedeArmar(vista({ faltan_elegir: 0 }))).toBe(true);
    expect(C.puedeArmar(vista({ faltan_elegir: 0, texto_al_dia: false }))).toBe(false);
    expect(C.puedeArmar(vista({ faltan_elegir: 0, tramos_sin_tomas: 1 }))).toBe(false);
  });

  it("los tiempos en criollo", () => {
    expect(C.tarda(1500)).toBe("≈ 25 min");
    expect(C.tarda(20)).toBe("menos de un minuto");
    expect(C.segundos(27.84)).toBe("27,8 s");
  });
});
