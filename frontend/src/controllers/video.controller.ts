/**
 * Spec-870: «Para el video» en el menú.
 *   GET /video → las historias con relato, el estado de su guion y cómo seguir
 */
import { Request, Response } from "express";
import axios from "axios";
import { renderPage } from "../utils/render";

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
    title: "Para el video",
    activePage: "video",
    historias,
  });
}
