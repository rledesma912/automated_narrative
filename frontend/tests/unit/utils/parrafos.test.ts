import { describe, it, expect } from "vitest";
import fs from "fs";
import path from "path";
import { parrafosDe } from "../../../src/utils/actos";

/** Spec-930: los mismos casos que `narrative_acts.paragraphs` en el Core. */
const casos = JSON.parse(
  fs.readFileSync(path.join(process.cwd(), "../tests/fixtures/video/parrafos_casos.json"), "utf-8"),
) as { texto: string; parrafos: string[] }[];

describe("parrafosDe", () => {
  it.each(casos)("parte igual que el Core: $texto", ({ texto, parrafos }) => {
    expect(parrafosDe(texto)).toEqual(parrafos);
  });
});
