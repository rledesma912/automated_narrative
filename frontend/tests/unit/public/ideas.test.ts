import { createRequire } from "module";
import path from "path";
import { describe, it, expect } from "vitest";

/** Spec-980: public/js/ideas.js (UMD; en Node solo las funciones puras). */
const require = createRequire(import.meta.url);
const ideas = require(path.join(process.cwd(), "public/js/ideas.js"));

describe("paraCopiar", () => {
  it("lleva la idea y solo las preguntas respondidas", () => {
    const r = [
      { pregunta: "¿A quién le pasa?", respuesta: " A la hija del farero " },
      { pregunta: "¿Qué es lo raro?", respuesta: "  " },
    ];
    expect(ideas.paraCopiar(" Un faro ", r)).toBe("Un faro\n\n¿A quién le pasa?\nA la hija del farero");
    expect(ideas.paraCopiar("Un faro", [])).toBe("Un faro");
  });
});

describe("cuerpo", () => {
  it("junta las respuestas y manda solo lo que cambió", () => {
    expect(ideas.cuerpo({ "respuesta:quien": "a", "respuesta:raro": "", sinopsis: "s" })).toEqual({
      respuestas: { quien: "a", raro: "" },
      sinopsis: "s",
    });
    expect(ideas.cuerpo({ texto: "t" })).toEqual({ texto: "t" });
  });
});

describe("lugarAlSoltar", () => {
  const cajas = [{ top: 0, height: 100 }, { top: 110, height: 100 }];
  it("antes de la tarjeta cuya mitad está más abajo; si no, al final", () => {
    expect(ideas.lugarAlSoltar(10, cajas)).toBe(0);
    expect(ideas.lugarAlSoltar(70, cajas)).toBe(1);
    expect(ideas.lugarAlSoltar(500, cajas)).toBe(2);
    expect(ideas.lugarAlSoltar(10, [])).toBe(0);
  });
});
