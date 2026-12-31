/**
 * Spec-900 §3.4 (Spec-830): el intro o el outro en cuatro pasos. Las decisiones de la pantalla,
 * sin DOM: qué paso se puede abrir, cuál está hecho y a qué frase se pasa al elegir.
 */
import { describe, expect, it } from "vitest";
// eslint-disable-next-line @typescript-eslint/no-require-imports
const C = require("../../../public/js/calabaza-video.js");

const tramo = (n: number, tomas = 2, elegida: number | null = null) => ({
  n,
  texto: `Frase ${n}`,
  elegida,
  tomas: Array.from({ length: tomas }, (_, i) => ({ semilla: 11 + i, url: "/x.mp4", sirve: true, escala: 1 })),
});
const vista = (extra: Record<string, unknown> = {}) => ({
  situacion: { clave: "falta_elegir", paso: 3, faltan: 2 },
  hay_texto: true,
  hay_voz: true,
  texto_al_dia: true,
  tramos: [tramo(1), tramo(2)],
  tramos_sin_tomas: 0,
  faltan_tomas: 0,
  faltan_elegir: 2,
  armado: null,
  ...extra,
});
const abre = (v: unknown) => [1, 2, 3, 4].filter((p) => C.sePuede(v, p));

describe("calabaza-video", () => {
  it("se abren solo los pasos a los que ya se llegó", () => {
    expect(abre(vista({ hay_voz: false, texto_al_dia: false, tramos: [] }))).toEqual([1]);
    expect(abre(vista({ tramos: [tramo(1, 0), tramo(2, 0)], tramos_sin_tomas: 2 }))).toEqual([1, 2]);
    expect(abre(vista())).toEqual([1, 2, 3]);
    expect(abre(vista({ faltan_elegir: 0 }))).toEqual([1, 2, 3, 4]);
  });

  it("con el texto cambiado, el armado de antes se sigue pudiendo bajar", () => {
    expect(abre(vista({ texto_al_dia: false, tramos: [], armado: { al_dia: false } }))).toEqual([1, 4]);
  });

  it("los hechos son los de antes del que sigue; con todo listo, los cuatro", () => {
    const hechos = (v: unknown) => [1, 2, 3, 4].filter((p) => C.hecho(v, p));
    expect(hechos(vista())).toEqual([1, 2]);
    expect(hechos(vista({ situacion: { clave: "sin_empezar", paso: 1, faltan: 0 } }))).toEqual([]);
    expect(hechos(vista({ situacion: { clave: "listo", paso: 4, faltan: 0 } }))).toEqual([1, 2, 3, 4]);
  });

  it("al elegir se pasa a la próxima sin elegir, dando la vuelta", () => {
    const tramos = [tramo(1, 2, null), tramo(2, 2, 11), tramo(3, 2, 11), tramo(4, 2, null)];
    expect(C.proximaSinElegir(tramos, -1)).toBe(0);
    expect(C.proximaSinElegir(tramos, 0)).toBe(3);
    expect(C.proximaSinElegir(tramos, 3)).toBe(0);
    expect(C.proximaSinElegir([tramo(1, 2, 11)], 0)).toBe(-1);
  });

  it("se arma solo con una toma elegida en cada frase", () => {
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

  it("con los movimientos elegidos, «Las tomas» se abre antes de hacerlas (Spec-910)", () => {
    const m = (clave: string) => ({ clave, nombre: clave, vista: "/x.mp4" });
    const t = (n: number, clave: string) => ({ ...tramo(n, 0), movimiento: m(clave), posibles: ["dedo", "charla", "ola"] });
    const v = vista({ tramos: [t(1, "charla"), t(2, "dedo")], tramos_sin_tomas: 2, faltan_tomas: 2, movimientos: ["dedo", "garra", "charla", "ola"].map(m) });
    expect(abre(v)).toEqual([1, 2, 3]);
    // Primero el suyo, después los libres, al final el que ya usa otra; el que no entra, no.
    expect(C.paraElegir(v, 0).map((x: { clave: string; frase: number | null }) => [x.clave, x.frase])).toEqual([
      ["charla", null],
      ["ola", null],
      ["dedo", 2],
    ]);
  });

  it("con la voz hecha y sin frases, todavía faltan las tomas", () => {
    expect(C.faltanTomas(vista({ tramos: [] }))).toBe(true);
    expect(C.faltanTomas(vista())).toBe(false);
  });

  it("avisa cuando quedó largo, solo si hay un tope (Spec-920)", () => {
    expect(C.quedoLargo("uno dos  tres\ncuatro", 3)).toBe(true);
    expect(C.quedoLargo("uno dos tres ", 3)).toBe(false);
    expect(C.quedoLargo("uno dos tres", undefined)).toBe(false);
  });

  it("sabe cuál de los dos outros está puesto; si se cambió a mano, ninguno", () => {
    const outros = { publico: "Hola.", consejo: "Chau." };
    expect(C.versionPuesta({ outro: "Chau. ", outros })).toBe("consejo");
    expect(C.versionPuesta({ outro: "Chau, chau.", outros })).toBeNull();
    expect(C.versionPuesta({ outro: "De antes." })).toBeNull();
  });
});
