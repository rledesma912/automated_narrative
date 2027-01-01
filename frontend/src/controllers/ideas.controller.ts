/**
 * Spec-980: «Ideas», el anotador de las autoras. Sin IA.
 *   GET /ideas            → anotar, las tres columnas y las que ya son relatos
 *   GET /ideas/:id/panel  → una idea por dentro (fragmento, lo pide /js/ideas.js)
 */
import { Request, Response } from "express";
import axios from "axios";
import ejs from "ejs";
import path from "path";
import { renderPage } from "../utils/render";

const CORE_API_URL = process.env.CORE_API_URL ?? "http://localhost:8010";
const PANEL = path.join(__dirname, "..", "views", "ideas", "_panel.ejs");

interface Idea {
  id: string;
  [k: string]: unknown;
}

async function leer<T>(ruta: string): Promise<T> {
  return (await axios.get<T>(`${CORE_API_URL}/api/v1${ruta}`, { timeout: 5000 })).data;
}

const IDEAS_VACIAS = { ideas: [] as Idea[], preguntas: [], niveles: [], topes: {} };

export async function ideasPage(_req: Request, res: Response): Promise<void> {
  let datos = IDEAS_VACIAS;
  let sinDatos = false;
  try {
    datos = await leer<typeof IDEAS_VACIAS>("/ideas");
  } catch {
    sinDatos = true; // se dice: una lista vacía haría creer que se perdieron
  }
  res.setHeader("Cache-Control", "no-store");
  await renderPage(res, "ideas/index", { title: "Ideas", activePage: "ideas", ...datos, sinDatos });
}

export async function ideaPanel(req: Request, res: Response): Promise<void> {
  const id = String(req.params["id"]);
  try {
    const [datos, pistas, historias] = await Promise.all([
      leer<typeof IDEAS_VACIAS>("/ideas"),
      leer<unknown>(`/ideas/${encodeURIComponent(id)}/pistas`),
      leer<unknown[]>("/stories"),
    ]);
    const idea = datos.ideas.find((i) => i.id === id);
    if (!idea) throw new Error("no está");
    const html = await ejs.renderFile(PANEL, { ...(res.app?.locals ?? {}), ...datos, idea, pistas, historias });
    res.setHeader("Cache-Control", "no-store");
    res.send(html);
  } catch {
    res.status(404).send("");
  }
}
