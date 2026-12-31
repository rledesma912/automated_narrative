/**
 * Spec-900: los rótulos de los chips de video, el mismo archivo que usa el navegador
 * (`public/js/situacion.js`). `src/` y `dist/` están a la misma altura que `public/`.
 */
import path from "path";

export type Situacion = { clave: string; paso: number; faltan: number };
export type Trabajo = { kind: string; cual?: string | null; paso?: string | null };

type Rotulos = {
  chip(s: Situacion | null | undefined): { texto: string; variante: string };
  haciendo(t: Trabajo | null | undefined): string;
  siguiente(piezas: { intro?: Situacion | null; outro?: Situacion | null }): "intro" | "outro" | null;
  CLAVES: string[];
};

// eslint-disable-next-line @typescript-eslint/no-require-imports
export const situacion: Rotulos = require(path.join(__dirname, "../../public/js/situacion.js"));
