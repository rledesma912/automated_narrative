import { RequestHandler, Router } from "express";
import { homePage } from "../controllers/home.controller";
import { galleryPage } from "../controllers/gallery.controller";
import { debugPage } from "../controllers/debug.controller";
import { streamingRoomPage } from "../controllers/stream.controller";
import { historiaRedirect, generarDesdeHistoria, deleteStoryHandler } from "../controllers/historia.controller";
import { relatosPage, regenerarActoAction, relatoPanelFragment, corregirRelatoPage } from "../controllers/relatos.controller";
import { loadEstimates } from "../middleware/estimates.middleware";
import { nuevoPage, asistentePage, fragmentoAsistente } from "../controllers/asistente.controller";
import { editarHref } from "../utils/rutas";
import { miniaturasPage, miniaturaPage } from "../controllers/miniaturas.controller";
import { videoIndexPage, videoPage } from "../controllers/video.controller";
import { ideasPage, ideaPanel } from "../controllers/ideas.controller";
import { tableroPage, entregaPage } from "../controllers/tablero.controller";
import { tableroHabilitado } from "../utils/environment";

const router = Router();

// Spec-510: `loadEstimates` (≈ N min junto a lo que lanza un job) solo en las
// páginas que lo muestran: asistente, sala y relatos (la galería ya no lanza jobs).

router.get("/",            homePage);
router.get("/galeria",     galleryPage);
router.get("/debug",       debugPage);

// Spec-530: asistente de autoría («Nuevo relato»).
router.get("/nuevo",                          loadEstimates, nuevoPage);
router.get("/asistente/:storyId/:paso",       loadEstimates, asistentePage);
// Spec-630 S2: el contenido de un paso, para actualizar sin recargar.
router.get("/asistente/:storyId/fragmento/:paso", loadEstimates, fragmentoAsistente);

// Spec-530 S7: el wizard se retiró; las rutas viejas llevan al asistente.
router.get("/generar",                     (_req, res) => res.redirect(301, "/nuevo"));
// Spec-630 B1: editar abre siempre «Los actos».
router.get("/generar/cargar/:storyId",     (req, res) => res.redirect(301, editarHref(String(req.params["storyId"]))));

// Stream
router.get("/generar/stream/:storyId",      loadEstimates, streamingRoomPage);
// Spec-221 T0: rutas Express renombradas a /internal/* para liberar /api/* al proxy del backend.

// Historia: la ficha se fue (Spec-630 B12); quedan generar (desde la sala) y eliminar.
router.get("/historia/:storyId",            historiaRedirect);
router.post("/historia/:storyId/generar",   generarDesdeHistoria);
router.delete("/internal/historia/:storyId",          deleteStoryHandler);

// Nueva ruta de relatos (Spec-235)
router.get("/historia/:storyId/relatos", loadEstimates, relatosPage);
router.post(
  "/historia/:storyId/relatos/:narrativeId/actos/:actoNumero/regenerar",
  loadEstimates,
  regenerarActoAction
);
router.get("/historia/:storyId/relatos/:narrativeId/panel", loadEstimates, relatoPanelFragment);
// Spec-610: corregir el relato en la web.
router.get("/historia/:storyId/relatos/:narrativeId/corregir", loadEstimates, corregirRelatoPage);
// Spec-900: el video de una historia y la página de cada pieza (intro, outro, imagenes, lectura).
router.get("/historia/:storyId/relatos/:narrativeId/video", loadEstimates, videoPage);
router.get("/historia/:storyId/relatos/:narrativeId/video/:pieza", loadEstimates, videoPage);

// Spec-870 / Spec-900: «Videos», las historias con relato y en qué anda su video.
router.get("/video", loadEstimates, videoIndexPage);

// Spec-790: las miniaturas para YouTube.
router.get("/miniaturas", miniaturasPage);

// Spec-980: «Ideas», el anotador.
router.get("/ideas", ideasPage);
router.get("/ideas/:id/panel", ideaPanel);

router.get("/miniaturas/:storyId", loadEstimates, miniaturaPage);

// Spec-795: el tablero, la bitácora visual del proyecto.
// Solo en dev (prototipos y pruebas): en prod, 404.
const soloConTablero: RequestHandler = (_req, res, next) =>
  tableroHabilitado() ? next() : void res.status(404).send("No encontramos esa página.");
router.get("/tablero", soloConTablero, tableroPage);
router.get("/tablero/:id", soloConTablero, entregaPage);

export default router;
