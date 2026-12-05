import { describe, it, expect } from "vitest";

// eslint-disable-next-line @typescript-eslint/no-require-imports
const visor = require("../../../public/js/visor.js");

describe("el visor de imágenes", () => {
  it("da la vuelta en las dos puntas", () => {
    expect(visor.mover(2, 1, 3)).toBe(0);
    expect(visor.mover(0, -1, 3)).toBe(2);
    expect(visor.mover(1, 1, 3)).toBe(2);
    expect(visor.mover(0, 1, 0)).toBe(0);
  });
});
