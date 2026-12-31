/**
 * Los videos (Spec-870, Spec-900).
 *   GET /video                                   → «Videos»: elegir la historia
 *   GET /historia/:id/relatos/:rid/video         → la historia: qué querés hacer
 *   GET /historia/:id/relatos/:rid/video/:pieza  → una pieza (intro, outro, imagenes, lectura)
 */
import { Request, Response } from "express";
import axios from "axios";
import { renderPage } from "../utils/render";
import { splitActs } from "../utils/actos";
import { Situacion, Trabajo } from "../utils/situacion";
import { getReadingSettings, getRelatosForStory, getStoryById, getVideoScript, Relato } from "../services/story.service";

const CORE_API_URL = process.env.CORE_API_URL ?? "http://localhost:8010";

export async function videoIndexPage(_req: Request, res: Response): Promise<void> {
  let historias: Array<Record<string, unknown>> = [];
  try {
    const r = await axios.get(`${CORE_API_URL}/api/v1/video/historias`, { timeout: 5000 });
    historias = Array.isArray(r.data) ? r.data : [];
  } catch {
    // Backend offline: lista vacía, como «Miniaturas»
  }
  res.setHeader("Cache-Control", "no-store");
  await renderPage(res, "video/index", {
    title: "Videos",
    activePage: "video",
    historias,
  });
}

type Pieza = { situacion: Situacion; voz_segundos: number | null } & Record<string, unknown>;
type Calabaza = { trabajo: Trabajo | null; intro: Pieza; outro: Pieza };

/** Las piezas con página propia y la vista de cada una. */
const PIEZAS: Record<string, { vista: string; titulo: string }> = {
  intro: { vista: "video/calabaza", titulo: "El intro de la Calabaza" },
  outro: { vista: "video/calabaza", titulo: "El outro de la Calabaza" },
  imagenes: { vista: "video/imagenes", titulo: "Las imágenes del video" },
  lectura: { vista: "video/lectura", titulo: "El texto para leer" },
};

async function getCalabaza(narrativeId: string): Promise<Calabaza> {
  const r = await axios.get<Calabaza>(`${CORE_API_URL}/api/v1/generated-narratives/${narrativeId}/calabaza`, { timeout: 5000 });
  return r.data;
}

/** La versión más nueva del relato, si es más nueva que esta y todavía no tiene su video. */
function versionNueva(relatos: Relato[], actual: Relato): string | null {
  const ultima = [...relatos].sort((a, b) => (b.created_at || "").localeCompare(a.created_at || ""))[0];
  return ultima && ultima.id !== actual.id && !ultima.hasVideoScript ? ultima.id : null;
}

export async function videoPage(req: Request, res: Response): Promise<unknown> {
  const storyId = req.params.storyId as string;
  const narrativeId = req.params.narrativeId as string;
  const pieza = req.params.pieza as string | undefined;
  if (pieza && !Object.prototype.hasOwnProperty.call(PIEZAS, pieza)) return res.status(404).send("No encontramos esa página.");
  try {
    const story = await getStoryById(storyId);
    if (!story) return res.status(404).send("Historia no encontrada.");
    const relatos = await getRelatosForStory(storyId);
    const relato = relatos.find((r) => r.id === narrativeId);
    if (!relato) return res.status(404).send("Relato no encontrado.");
    const script = await getVideoScript(narrativeId);
    if (!script) return res.redirect("/video");
    const actos = splitActs(relato.content).map((a) => ({
      number: a.number,
      name: a.name,
      parrafos: a.text.split(/\n[ \t]*\n+/).map((p) => p.trim()).filter(Boolean),
    }));
    const lectura = await getReadingSettings(actos.length, relato.structure); // Spec-650/750: según el largo
    const calabaza = await getCalabaza(narrativeId);
    const base = `/historia/${storyId}/relatos/${narrativeId}`;
    const titulo = story.title || "Sin título";
    const elegida = pieza ? PIEZAS[pieza] : null;
    res.setHeader("Cache-Control", "no-store");
    await renderPage(res, elegida ? elegida.vista : "video/historia", {
      title: elegida ? `${elegida.titulo}: «${titulo}»` : `El video de «${titulo}»`,
      activePage: "video",
      story,
      relato,
      script,
      actos,
      lectura,
      calabaza,
      base,
      pieza: pieza || "historia",
      tituloPieza: elegida ? elegida.titulo : titulo,
      versionNueva: versionNueva(relatos, relato),
    });
  } catch (error) {
    console.error(`Error al abrir el video de ${narrativeId}:`, error);
    res.status(500).send("No se pudo abrir el video.");
  }
}
