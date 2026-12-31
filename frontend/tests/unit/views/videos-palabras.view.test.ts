import fs from "fs";
import path from "path";
import { describe, expect, it } from "vitest";

/**
 * Spec-900 §4: en las pantallas del video, una palabra por cosa. Falla si vuelven las de antes
 * a lo que se lee (los ids, las clases y los comentarios pueden seguir diciendo «guion»).
 */
const ROOT = path.resolve(__dirname, "../../..");
const leer = (f: string) => fs.readFileSync(path.join(ROOT, f), "utf8");
const lista = (dir: string, re: RegExp) => fs.readdirSync(path.join(ROOT, dir)).filter((f) => re.test(f)).map((f) => `${dir}/${f}`);

const ARCHIVOS = [
  ...lista("src/views/video", /\.ejs$/),
  ...lista("public/js", /^(video-.*|calabaza-video|armar-guion|situacion)\.js$/),
  "src/views/home.ejs",
  "src/views/gallery.ejs",
  "src/views/relatos.ejs",
  "src/views/partials/sidebar.ejs",
  "src/views/partials/relato_acciones.ejs",
];

const VIEJAS: Array<[string, RegExp]> = [
  ["Para el video", /Para el video/],
  ["armar el guion", /\b(arm\w+|sin|con|del?|el|un) guion\b/i],
  ["ElevenLabs", /ElevenLabs/i],
  ["Mapa de producción", /mapa de producci[oó]n/i],
  ["Guion de lectura", /guion de lectura/i],
  ["prompt", /\bprompts?\b(?!_)/i],
  ["tramo", /(?<!-)\b[Tt]ramos? (?:\d|\$\{)|\b(?:el|la|los|de|cada|un) tramos?\b/i],
  ["armar las tomas", /arm\w+ las tomas/i],
];

const sinComentarios = (s: string) =>
  s
    .replace(/<%\/\*[\s\S]*?\*\/%>/g, "")
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .replace(/(^|\s)\/\/.*$/gm, "$1");

describe("las palabras del video", () => {
  it.each(ARCHIVOS)("%s no trae las de antes", (archivo) => {
    const texto = sinComentarios(leer(archivo));
    expect(VIEJAS.filter(([, re]) => re.test(texto)).map(([n]) => n)).toEqual([]);
  });

  it("los mensajes del Core tampoco", () => {
    const yaml = leer("../config/core_messages.yaml");
    const video = yaml.slice(yaml.indexOf("\nvideo:"), yaml.indexOf("  leeme: |"));
    expect(video.length).toBeGreaterThan(500);
    expect(VIEJAS.filter(([, re]) => re.test(video)).map(([n]) => n)).toEqual([]);
  });
});
