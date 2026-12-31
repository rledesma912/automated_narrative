# SPEC-870: «Para el video» en el menú

**Fecha:** 2026-12-05
**Tipo:** SDD: cambio de navegación en el sitio (frontend + un endpoint de lectura), sin IA nueva
**Estado:** IMPLEMENTADA en dev (2026-12-05; sin deploy)
**Rama:** `feat/spec-870-para-el-video-en-el-menu` (desde `development`, 2026-12-05)
**Usa:** Spec-610 (el paquete para el video: guion, la calabaza, mapa; job `video_script`; estados `al_dia` / `cambio_el_texto` / `cambiaron_parrafos`), Spec-790 (la sección «Miniaturas», el modelo a copiar), Spec-740 / 750 (largo con la IA apagada), Spec-660 (confirmar donde se toca el botón).
**Cambia:** Spec-830 §5 («Sin pasos ni pantallas nuevas»): el intro y el outro siguen viviendo en «Para el video» → «La calabaza», pero se llega también desde esta entrada del menú.
**Cambiada por:** Spec-900 (2026-12-30): el menú dice «Videos» y la lista son filas en dos grupos.

---

## ASSUMPTIONS

1. Lo pidió el usuario (2026-12-05): así como hay un menú para las miniaturas, que haya uno para el guion y para el intro y el outro de la calabaza, **solo cuando existe lo que hace falta para armarlos** (sobre todo, un relato).
2. **Una sola entrada, «Para el video»**, y no dos: el texto de la calabaza sale del paquete del guion (Spec-610), así que sin guion no hay intro ni outro. Lo aceptó el usuario.
3. Es **navegación**, no un paso nuevo del asistente («Tu idea → Preguntas → Los actos → El relato» no cambia). Las páginas a las que lleva ya existen.
4. El guion y la calabaza son **de una versión del relato**; la miniatura, de la historia. La entrada elige la versión por la historia (§2.2); para elegir otra versión sigue estando «El relato».
5. Sin cambio de esquema y sin IA nueva: el único job que se puede lanzar desde acá es el `video_script` que ya existe, con su modal y su confirmación.
6. Va a **prod** (no es del tablero): el guion ya está en prod. Se puede desplegar antes que la 830.
7. La calabaza (Spec-830) todavía no existe: esta spec deja el lugar y la 830 suma su estado cuando se construya (§2.4).

## OBJECTIVE

Que Yael, Lucas o el usuario lleguen en un clic al material del video de cualquier historia, y que vean de un vistazo **qué historias ya tienen relato, cuáles tienen guion y si el guion quedó viejo**, sin entrar historia por historia a «El relato».

**Éxito:**
- «Para el video» aparece en el menú lateral (prod y dev), con su ícono, también colapsado.
- `/video` lista solo las historias con al menos una versión del relato; con ninguna, una nota que dice cómo se consigue una.
- Cada tarjeta dice el estado del guion con un chip y lleva a la página correcta en un clic.
- Desde una tarjeta sin guion se puede armar (mismo job, misma confirmación), y no se ofrece si la IA de ese largo está apagada.
- `GET /stories` y la galería no cambian; los tests de siempre siguen en verde (`sin-jerga`, gramática visual, colores, `no-native-dialogs`).

## 1. Lo que hay hoy

- El paquete (Spec-610) se arma y se abre desde **las acciones de cada versión** en «El relato» (`partials/relato_acciones.ejs`): «Armar el guion para el video» (`data-armar-guion`, manejado por `public/js/relatos.js` con `ia-modal.js`) o «Para el video» → `/historia/:id/relatos/:rid/video`.
- La galería ya muestra «Para el video» cuando la historia tiene paquete (`video_narrative_id` en `GET /stories`, que sale de `SQLVideoScriptRepository.latest_by_story()`: la versión más nueva **con** paquete).
- «Miniaturas» (`/miniaturas`, `miniaturas.controller.ts`): lista todas las historias con un chip «Con miniaturas / Sin miniatura» y lleva a `/miniaturas/:id`.
- No hay forma de ver qué historias tienen relato sin abrir cada una.

## 2. Qué se construye

### 2.1 La entrada del menú

- `partials/sidebar.ejs`: `{ page: 'video', href: '/video', icon: 'clapperboard', label: 'Para el video' }`, **antes de «Miniaturas»** (el orden del trabajo: primero el guion, después la miniatura).
- `activePage: 'video'` también en `/historia/:id/relatos/:rid/video`, para que el menú marque dónde estás.

### 2.2 La página `/video`

Como «Miniaturas»: título, una pista de una línea y una grilla de tarjetas, de la historia más nueva a la más vieja.

- **Qué historias entran:** las que tienen al menos una versión del relato (`generated_narrative`). Las otras no aparecen. Si ninguna entra: nota de info «Todavía no hay relatos. Cuando escribas uno en «El relato», aparece acá.»
- **La versión que se mira:** la más nueva **con guion**; si ninguna tiene, la más nueva.
- **Cada tarjeta:** el título; el chip del largo como en la galería («Corto», «Larga»; la media sin chip); y el chip del guion:

| Estado | Chip | Al tocar la tarjeta |
|---|---|---|
| Sin guion | `--info` «Sin guion» | botón «Armar el guion» (§2.3) |
| Guion al día (`al_dia`) | `--cumple` «Con guion» | va a `/historia/:id/relatos/:rid/video` |
| El relato cambió (`cambio_el_texto` / `cambiaron_parrafos`) | `--parcial` «El relato cambió» | va a la misma página, que ya explica qué cambió |

- Si hay **una versión más nueva sin guion** que la que tiene guion: una línea de pista en la tarjeta, «Hay una versión más nueva del relato, sin guion», con el botón «Armar el guion de la versión nueva» (§2.3, sobre esa versión; D3). No se arma solo: lo decide la persona con el botón y su confirmación.
- Con un job activo en la historia, la tarjeta lo dice (chip `--info` «La IA está trabajando») y el botón queda apagado, como los demás `[data-generation-trigger]`.

### 2.3 Armar el guion desde la tarjeta

- El mismo botón que en «El relato» (`data-armar-guion`, `data-story-id`, `data-detalle` con el tiempo estimado de `estimateLabels.video_script`), sobre la versión de §2.2 o, en la pista de la versión nueva, sobre la más nueva (`nueva_sin_guion_id`). Se saca el manejo del clic de `relatos.js` a un archivo propio (`public/js/armar-guion.js`) para usarlo en las dos páginas, sin cambiar lo que hace: confirmación con `ForgeConfirm`, `POST /stories/{id}/jobs {kind: video_script, narrative_id}`, modal de la IA y, al terminar, a «Para el video».
- Con la IA del largo apagada (`ia_disponible === false`, Spec-740): el botón con `data-ia-apagada disabled`, como en «El relato».

### 2.4 Lo que suma la 830 después (no en esta spec)

Cuando exista el intro y el outro, la tarjeta suma un segundo chip («Intro y outro: sin hacer / hechos / desactualizados») y la 830 corrige su §5 para nombrar esta entrada. Esta spec solo deja el lugar: la tarjeta recibe una lista de chips, no un chip fijo.

### 2.5 De dónde salen los datos

Un endpoint de solo lectura en el Core, para no pedir las versiones historia por historia:

`GET /api/v1/video/historias` →
```json
[{ "story_id": "…", "title": "…", "structure": "corto",
   "narrative_id": "…", "con_guion": true, "estado": "al_dia",
   "nueva_sin_guion_id": null, "ia_disponible": true }]
```
- Una consulta por `generated_narrative` + `video_script` (como `latest_by_story`), y el estado de cada guion con `video/state.py` (lo que ya calcula `GET …/video-script`).
- Ordenado por la versión más nueva; solo historias con relato.
- Sin GET que arranque trabajo (regla de la Spec-460).

## 3. Lo que no cambia

- El asistente, «El relato», la página «Para el video» y la galería (sigue con su botón «Para el video»).
- «Miniaturas» sigue listando todas las historias (la miniatura no necesita relato).
- Ninguna IA nueva; ningún cambio de esquema.

## Commands

```bash
make test                                        # Core: el endpoint nuevo
cd frontend && npm test                          # Vitest: vista, menú, sin-jerga, gramática visual
cd frontend && npx playwright test video-menu    # E2E en Firefox (Core propio con DB sembrada)
make dev-status                                  # cierre del checkpoint en storymaker.test
```

## Project Structure

```
src/presentation/routers/video_router.py         → GET /video/historias
src/infrastructure/database/repositories/…video… → consulta de historias con relato y su guion
frontend/src/controllers/video.controller.ts     → videoIndexPage (nuevo; como miniaturas.controller.ts)
frontend/src/routes/index.ts                     → GET /video
frontend/src/views/video/index.ejs               → la grilla de tarjetas
frontend/src/views/partials/sidebar.ejs          → la entrada del menú
frontend/public/js/armar-guion.js                → el botón, compartido con relatos.js
config/core_messages.yaml / textos de la vista   → textos visibles (Spec-620)
```

## Code Style

Igual que «Miniaturas»: controlador fino que pide al Core y renderiza; tarjeta `card-forge`, chips `chip-forge--*`, pista `pista-forge`, nota `nota-forge--info`. Tono coloquial, sin jerga («guion» sí; «paquete», «narrative», «job» no).

## Testing Strategy

- **Core (pytest):** `GET /video/historias` con historias sin relato (no salen), con relato sin guion, con guion al día, con guion viejo (`cambiaron_parrafos`), con versión nueva sin guion y con el largo apagado.
- **Vitest:** la pista de la versión nueva trae el botón con su `narrative_id`; la vista con cada estado (chip y destino correctos); el menú trae «Para el video» y marca `activePage`; `sin-jerga`, gramática visual, `no-hardcoded-colors` pasan; `armar-guion.js` (UMD) arma el pedido correcto.
- **E2E (Firefox):** desde el menú, tarjeta sin guion → «Armar el guion» → modal → «Para el video» (LLM mock); tarjeta con guion → la página del video.

## Boundaries

- **Siempre:** textos en `config/` o en la vista, nunca en Python (Spec-620); la IA solo con el botón y su confirmación; tests y `make dev-status` en verde al cerrar cada checkpoint.
- **Preguntar antes:** cambiar el orden del menú distinto de §2.1; mostrar historias sin relato; tocar `GET /stories`.
- **Nunca:** armar el guion solo al abrir la página; elegir por la persona otra versión que la de §2.2; un paso nuevo en el asistente.

## Success Criteria

1. Menú con «Para el video» en prod y dev, marcado en `/video` y en la página del video.
2. `/video` muestra solo historias con relato, con el chip del guion correcto en los tres estados.
3. Un clic lleva a la página del video (con guion) o arma el guion con la confirmación de siempre (sin guion, o de la versión más nueva cuando la que tiene guion es vieja).
4. Con el largo apagado, el botón no se puede usar.
5. Tests en verde y dev mostrando el cambio en `https://storymaker.test/video`.

## Decisiones (usuario, 2026-12-05)

- **D1. El nombre:** «Para el video», igual que la página y el botón de la galería.
- **D2. Historias sin relato:** no aparecen; la lista es de lo que se puede trabajar.
- **D3. Versión más nueva sin guion:** la tarjeta ofrece armar el guion de esa versión ahí mismo (con la confirmación de siempre), además de la pista.

## Plan (fase PLAN, 2026-12-05)

Cuatro checkpoints. Cada uno cierra con sus tests en verde y `make dev-status` (Spec-540 §2.5); la URL para mirar va al usuario.

### C1. El dato del Core: `GET /api/v1/video/historias`

- **Repositorio** (`video_script_repository.py`): `historias_con_relato()`, una sola consulta: cada `generated_narrative` con su historia (título, `structure`), su `created_at` y si tiene `video_script` (`LEFT JOIN`). Devuelve filas; la elección va en el servicio, no en SQL.
- **Elección** (función pura, `src/application/services/video/historias.py`): por historia, la versión que se mira = la más nueva con guion, o la más nueva si ninguna tiene (§2.2); `nueva_sin_guion_id` = la más nueva si es más nueva que la que tiene guion y no tiene (D3). Orden: por la versión más nueva de cada historia, de la más nueva a la más vieja.
- **Estado del guion:** para la versión con guion, `state(script, narrative.content)` de `video/state.py` (lo mismo que `GET …/video-script`); `null` sin guion. Se cargan solo los paquetes de las versiones elegidas.
- **IA:** `ia_disponible` con `ia_de(story.structure)` (Spec-740 C6), como `GET /stories/{id}`.
- **Router:** `video_router.py`, `GET /video/historias`, solo lectura. Lista vacía si no hay relatos.
- **Tests (pytest):** la función pura con los seis casos de la Testing Strategy (sin relato, sin guion, al día, `cambiaron_parrafos`, versión nueva sin guion, largo apagado) y un test de integración del endpoint con la DB de prueba.

### C2. La página `/video` y el menú

- `frontend/src/controllers/video.controller.ts`: `videoIndexPage` pide `GET /video/historias` (timeout 5 s; si el Core no responde, lista vacía como «Miniaturas»), `loadEstimates` para el tiempo de `video_script`, renderiza `video/index`.
- `frontend/src/routes/index.ts`: `GET /video` con `loadEstimates`.
- `frontend/src/views/video/index.ejs`: título «Para el video», pista, grilla de `card-forge` (como `miniaturas/index.ejs`): título, chip del largo, **lista de chips** (§2.4; hoy solo el del guion), destino según §2.2 (link a la página del video, o el botón de §2.3) y la pista de la versión nueva con su botón (D3). Sin relatos: `nota-forge--info`.
- `partials/sidebar.ejs`: la entrada antes de «Miniaturas»; `relatos.controller.ts` → `videoPage` pasa `activePage: "video"`.
- Los textos visibles van en la vista (Spec-620), sin jerga.
- **Tests (Vitest):** la vista con los tres chips y sus destinos, la pista de la versión nueva, la nota vacía y la IA apagada; el menú marca `activePage`; corren `sin-jerga`, `gramatica-visual`, `no-hardcoded-colors`.

### C3. El botón compartido: `public/js/armar-guion.js`

- Se mueve `armarGuion` de `relatos.js` a `armar-guion.js` (UMD como `escribir-relato.js`: `window.ForgeArmarGuion` + `module.exports` para Vitest), con su propio listener delegado `[data-armar-guion]` y su flag contra handlers repetidos bajo `hx-boost`. Lo que hace no cambia: `ForgeConfirm.ask`, `POST …/jobs {kind: video_script, narrative_id}`, 409 → el mensaje de siempre, `ForgeIaModal.open` y al terminar → la página del video.
- `relatos.js` deja de manejar ese clic; `relatos.ejs` y `video/index.ejs` cargan `armar-guion.js`. El lugar del error (`data-guion-error`) sigue igual en «El relato» y la tarjeta trae el suyo.
- Los botones llevan `data-generation-trigger` (se apagan con la IA trabajando en la historia, `generation-guard.js`) y `data-ia-apagada disabled` con el largo apagado.
- **Tests (Vitest):** `armar-guion.js` arma el pedido correcto, no hace nada si se cancela y muestra el error en 409; los tests de `relatos.view` y `largo-apagado.view` siguen pasando.

### C4. E2E y cierre

- `frontend/tests/e2e/video-menu.spec.ts` (Firefox, Core propio con LLM mock): desde el menú, tarjeta sin guion → «Armar el guion» → confirmación → modal → la página del video; tarjeta con guion → la página del video; el menú marcado en las dos. Se corren también `paquete-video` y `relatos` (el botón se mudó de archivo).
- `make test`, `npm test`, `make dev-status`; al usuario: `https://storymaker.test/video` y qué mirar.
- CLAUDE.md: una línea en «Del relato al video» y el endpoint en `video_router`.

### Riesgos

- **El botón mudado:** si `relatos.js` y `armar-guion.js` escuchan el mismo clic, el guion se pide dos veces. Se saca de `relatos.js` en el mismo commit y lo cubre el E2E de `paquete-video`.
- **El estado de muchos guiones:** `state()` recorre el texto de cada versión elegida; con decenas de historias está bien. Si algún día pesa, se guarda el estado al armar el paquete (fuera de esta spec).

## Tasks (fase TASKS, 2026-12-05)

Cada tarea: primero el test que falla, después el código. Un commit por checkpoint.

### C1. El Core
- [x] **T1.1** Tests de la función pura `elegir(filas)` (`tests/unit/test_video_historias.py`): sin relato no sale; una versión sin guion → esa, `con_guion` false; la vieja con guion y una nueva sin guion → la vieja + `nueva_sin_guion_id` de la nueva; la nueva con guion y una vieja sin guion → la nueva, sin `nueva_sin_guion_id`; orden por la versión más nueva.
- [x] **T1.2** `src/application/services/video/historias.py`: `elegir()` (dataclass de salida, sin I/O).
- [x] **T1.3** `SQLVideoScriptRepository.historias_con_relato()`: `generated_narrative` + `story` + `LEFT JOIN video_script` (id, story_id, title, structure, created_at, con_guion).
- [x] **T1.4** Test de integración (`tests/integration/test_video_historias_api.py`): DB con 4 historias (sin relato; sin guion; guion al día; guion con párrafos cambiados) + una con versión nueva sin guion + un largo apagado (`settings.structure_enabled` parcheado) → el JSON de §2.5.
- [x] **T1.5** `GET /video/historias` en `video_router.py`: repo → `elegir` → `state()` de los paquetes elegidos → `ia_de(structure)`.
- [x] **T1.6** `make test` y `make lint` en verde; `curl` a dev.

### C2. La página y el menú
- [x] **T2.1** Tests de la vista (`frontend/tests/unit/views/video-index.view.test.ts`): chips «Sin guion» / «Con guion» / «El relato cambió» con su destino; la pista y el botón de la versión nueva; la nota sin relatos; con el largo apagado `data-ia-apagada disabled`; los chips como lista.
- [x] **T2.2** Test del menú: «Para el video» antes de «Miniaturas», marcado con `activePage: "video"`.
- [x] **T2.3** `video.controller.ts` (`videoIndexPage`), la ruta `GET /video` con `loadEstimates`, `views/video/index.ejs`.
- [x] **T2.4** La entrada en `sidebar.ejs`; `videoPage` con `activePage: "video"`.
- [x] **T2.5** `npm test` en verde (con `sin-jerga`, `gramatica-visual`, `no-hardcoded-colors`).

### C3. El botón compartido
- [x] **T3.1** Tests de `armar-guion.js` (`frontend/tests/unit/armar-guion.test.ts`, con `ForgeConfirm`, `fetch` y `ForgeIaModal` de mentira): el pedido correcto; cancelar no pide nada; 409 y otro error muestran su mensaje; al terminar va a la página del video.
- [x] **T3.2** `public/js/armar-guion.js` (UMD, listener delegado con flag); sacar `armarGuion` y su rama del listener de `relatos.js`.
- [x] **T3.3** Cargar el script en `relatos.ejs` y `video/index.ejs`; `data-generation-trigger` en el botón de la tarjeta.
- [x] **T3.4** `npm test` en verde (`relatos.view`, `largo-apagado.view`).

### C4. E2E y cierre
- [x] **T4.1** `frontend/tests/e2e/video-menu.spec.ts`: menú → tarjeta sin guion → armar (mock) → la página del video; tarjeta con guion → la página del video; el menú marcado.
- [x] **T4.2** Correr `video-menu`, `paquete-video`, `relatos`, `largo-apagado` en Firefox.
- [x] **T4.3** CLAUDE.md («Del relato al video», `video_router`) y el estado de la spec.
- [x] **T4.4** `make test`, `npm test`, `make dev-status`; al usuario la URL y qué mirar.

### Notas de la implementación

- `GET /video/historias` suma `trabajando` (jobs activos con una consulta, `list_active`): la tarjeta dice «La IA está trabajando» y apaga el botón. El botón no lleva `data-generation-trigger` (el guard lo bloquearía al tocarlo, antes de la confirmación).
- `armar-guion.js` se carga en el layout (una vez por pestaña, como `escribir-relato.js`) y no en cada página.
