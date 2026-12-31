# SPEC-900: «Videos», una UI que Lucas entienda sola

**Fecha:** 2026-12-30
**Tipo:** SDD: reorganizar pantallas, accesos, botones y textos (frontend + un dato de lectura en el Core). Sin IA nueva, sin cambio de esquema.
**Estado:** C0–C5 HECHOS en dev (2026-12-30), sin commit ni deploy. Falta C6: la prueba con Lucas.
**Rama:** `feat/spec-900-videos-para-lucas` (desde `main`)
**Cambia:** Spec-870 (la lista y el nombre del menú), Spec-610 §3.7.2 (las tres pestañas de «Para el video»), Spec-830 §5 (cómo se ven los pasos de la Calabaza; los pasos y los jobs no cambian).
**Recibe después:** Spec-880 (el reel), que hoy no está en `main` (§5).

## OBJECTIVE

Lucas hace el intro y el outro de la Calabaza, el reel y la edición. Dijo que no entiende la UI y que **no sabe qué tocar para empezar**.

**Éxito:** Lucas entra al sitio y, sin que nadie le explique, llega a escuchar la voz del intro de una historia nueva. En cada pantalla hay **un solo botón lleno**, y es lo que sigue.

## 1. Qué pasa hoy (verificado el 2026-12-30, en prod y en dev)

**El dato que lo confirma:** en prod hay 27 historias con relato y **ningún guion armado**. La Calabaza está en prod desde el 2026-12-06 y no se usó nunca: sin guion, su pantalla no existe.

| # | Problema | Dónde se ve |
|---|---|---|
| P1 | **La Calabaza está escondida detrás del guion.** `/video` muestra 27 tarjetas iguales, «Sin guion» + «Armar el guion». Nada dice «Calabaza», «intro», «outro» ni «reel», y «guion» parece trabajo de quien lee | `views/video/index.ejs` |
| P2 | **El inicio no le habla.** Los dos botones y los cuatro pasos son para escribir historias | `views/home.ejs` |
| P3 | **«Para el video» se abre en la pestaña de otra persona:** «Guion de lectura, para quien lee». La suya es la segunda | `paquete-video.js` (`init`) |
| P4 | **El botón que más se ve no es el que sigue.** En «La calabaza», el único botón lleno de la primera pantalla es «Descargar .txt», y le sigue «Copiar para ElevenLabs», que quedó de antes de tener voz propia | `renderCalabaza`, `cajaCalabaza` |
| P5 | **La pantalla es larguísima.** Con el intro hecho y el outro sin empezar mide unos 5 500 px: el video del intro empieza a los 1 000, su descarga está a los 4 500 y el outro, a los 5 200. Hay 31 botones y links a la vista | ídem |
| P6 | **Los pasos no se ven como pasos.** Texto, voz, tomas y armado van uno debajo del otro, sin número | `calabaza-video.js` (`cajaHtml`) |
| P7 | **«Armar» quiere decir cinco cosas:** el guion, las tomas, el video para DaVinci, todo de nuevo y la miniatura | todas |
| P8 | **Durante las tomas (≈ 28 min el intro, ≈ 45 el outro) el único botón es «Cancelar».** Se puede salir, pero eso va en letra chica | `partials/ia_modal.ejs` |
| P9 | **El reel no está.** Vive en la rama `feat/spec-880-reel` y en un stash; lo busque donde lo busque, no lo encuentra | git |

Además: «Volver a los relatos» saca de los videos aunque se haya entrado desde ahí; el título de la página es «Para el video» y no el de la historia; la ayuda del outro dice que termina en «Buenas noches», que dejó de ser obligatorio (Spec-830).

Capturas de hoy: `tmp/900/`.

## 2. Principios

1. **Primero la historia, después qué querés hacer, después un paso por vez.**
2. **Un solo botón lleno por pantalla:** lo que sigue. Lo demás va con borde o en «Más opciones».
3. **Se nombra lo que Lucas quiere** (intro, outro, reel), no lo que el sistema necesita (guion, paquete, mapa).
4. **Un verbo por acción** (§4).
5. **Nada se pierde:** todo lo que hoy se puede hacer se sigue pudiendo, con menos protagonismo.
6. **La IA sigue sin correr sola** (Spec-460): cada trabajo largo, con su botón y su tiempo.

## 3. Cómo queda

### 3.1 El menú y el inicio

```
ESCRIBIR                 Inicio:  ¿Qué vas a hacer hoy?
  Nuevo relato           ┌──────────────────┬──────────────────┬──────────────────┐
  Mis historias          │ Escribir         │ Hacer el video   │ Hacer la         │
EL VIDEO                 │ una historia     │ La Calabaza y lo │ miniatura        │
  Videos                 │                  │ que va en        │ La imagen de     │
  Miniaturas             │                  │ pantalla         │ tapa             │
                         │ [Empezar]        │ [Ir a Videos]    │ [Ir a Miniaturas]│
                         └──────────────────┴──────────────────┴──────────────────┘
```

- «Para el video» pasa a llamarse **«Videos»**. Los títulos de grupo no se ven con el menú colapsado.
- Los cuatro pasos de escribir bajan a una línea dentro de su tarjeta; el consejo se muda a «Tu idea». El inicio sigue entrando sin scroll a 1366×768.
- En el inicio, los tres botones pesan lo mismo: es una elección, la única excepción al principio 2.

### 3.2 «Videos» (`/video`): elegir la historia

```
Videos
Elegí la historia. Después hacés el intro, el outro y lo que va en pantalla.

SEGUÍ CON LO QUE EMPEZASTE
  El monte prohibido     Intro: listo · Outro: sin empezar          [Seguir]
ELEGÍ UNA PARA EMPEZAR
  Los regalos de navidad                                            [Empezar]
  La pasajera de Nochebuena                                         [Empezar]
```

- Filas en vez de tarjetas, de la más nueva a la más vieja. Arriba, las que ya tienen el video empezado. Si no hay ninguna, ese grupo no aparece.
- **«Empezar»** corre el job `video_script` de siempre (≈ 1 min) con su confirmación, dicha de otra manera: «La IA lee el relato y escribe lo que dice la Calabaza y lo que va en pantalla. El relato no cambia.» Al terminar abre la historia (§3.3). Así desaparece P1 sin que la IA corra sola.
- «Empezar» y «Seguir» van con borde: son una lista, ninguno es *el* siguiente.
- Con la IA trabajando en esa historia, la fila dice en qué anda («Haciendo las tomas del intro»).

### 3.3 La historia: ¿qué querés hacer?

La página de hoy (`/historia/:id/relatos/:rid/video`), sin pestañas:

```
← Videos
El monte prohibido

┌ El intro de la Calabaza ──────┐ ┌ El outro de la Calabaza ─────────┐
│ Presenta la historia. 28 s    │ │ La despedida. Unos 50 s          │
│ ● Listo para descargar        │ │ ● Sin empezar                    │
│ [Abrir]                       │ │ [Hacer el outro]  ← el lleno     │
└───────────────────────────────┘ └──────────────────────────────────┘
┌ El reel (cuando entre la 880) ┐
└───────────────────────────────┘
TAMBIÉN TENÉS
  Las imágenes del video   Qué va en pantalla, con los textos para pedirlas   [Abrir]
  El texto para leer       Para quien graba la voz, con pausas y PDF          [Abrir]
▸ Más opciones   Corregir el relato · Volver a empezar · Bajar los textos (.txt)
```

- El botón lleno es el de la primera pieza sin terminar, en orden intro → outro → reel. Con todo listo, no hay ninguno.
- Cada pieza abre **su propia página**: `…/video/intro`, `/outro`, `/imagenes`, `/lectura` (y `/reel`), con «← *título de la historia*» arriba. «Atrás» del navegador funciona.
- «Las imágenes del video» es el mapa de hoy y «El texto para leer», el guion de lectura: **mismo contenido, mismo guardado, mismos PDF**. «Quién lee» y la duración se mudan a «El texto para leer»; la cuenta de imágenes, a «Las imágenes».
- «El texto para leer» va segundo porque los chicos hoy leen un texto propio (Spec-880, D25).
- Los avisos de que el relato cambió o de que hay una versión más nueva siguen arriba de todo, con su botón.

### 3.4 El intro y el outro: cuatro pasos

La misma página para los dos. Un paso abierto por vez; los hechos quedan en una línea con «Cambiar».

```
← El monte prohibido
El intro de la Calabaza
 ✓ 1 Lo que dice    ✓ 2 La voz    ● 3 Las tomas    ○ 4 El video

 3. Elegí las tomas                                   Frase 4 de 11 · faltan 8
 «donde el café siempre está negro…»
 ┌─────────────┐  ┌─────────────┐
 │  ▶ toma A   │  │  ▶ toma B   │
 │[Me quedo con│  │[Me quedo con│
 │   esta]     │  │   esta]     │
 └─────────────┘  └─────────────┘
 ¿Ninguna te gusta?  [Hacer otra toma]  ≈ 3 min
 [← Anterior]   ✓ ✓ ✓ ④ 5 6 7 8 9 10 11   [Siguiente →]
```

| Paso | Qué se ve | El botón lleno | Queda hecho cuando |
|---|---|---|---|
| 1 Lo que dice | El texto, editable, con sus palabras y segundos | «Está bien, hacer la voz» | hay voz de ese texto |
| 2 La voz | El reproductor y «Cambiar lo que dice» | «Me gusta, hacer las tomas» (con su tiempo y confirmación) | todas las frases tienen tomas |
| 3 Las tomas | **Una frase por vez**, sus tomas lado a lado | «Me quedo con esta» en cada toma; al elegir pasa a la próxima sin elegir | todas elegidas |
| 4 El video | El video para mirar | «Armar el video»; ya armado, «Descargar para DaVinci» (al lado, con borde, «Descargar .mp4») | está armado y al día |

- La página **abre siempre en el paso que sigue**, que sale del estado guardado y no de la memoria del navegador.
- En el paso 3, las dos tomas llevan el botón lleno: es la misma acción. La elegida muestra su chip.
- Se puede volver a cualquier paso. Si cambia el texto, un aviso dice lo de hoy: se rehacen solo las frases que cambiaron.
- Si las tomas se cortaron por la mitad, el paso 3 ofrece «Seguir haciendo las tomas» (como hoy).
- **La espera (P8):** en los trabajos de la Calabaza el modal suma **«Salir y volver más tarde»**, lleno, que lleva a «Videos» sin cancelar. «Cancelar» queda con borde y pregunta antes. La página sigue bloqueada mientras trabaja.

## 4. Las palabras

| Hoy | Queda |
|---|---|
| Para el video (menú, galería, «El relato») | **Videos** (menú) / **El video** (botón de una historia) |
| Armar el guion / Armar el guion para el video | **Empezar el video** |
| Sin guion / Con guion | **Sin empezar** / el estado de cada pieza |
| La calabaza · intro y outro (pestaña) | **El intro de la Calabaza** / **El outro de la Calabaza** |
| Escuchar la voz (la hace) | **Hacer la voz** |
| Armar las tomas / Seguir armando las tomas | **Hacer las tomas** / **Seguir haciendo las tomas** |
| Tramo 3 · Primer plano · 5,8 s | **Frase 3 de 11** (el plano y los segundos, en gris) |
| Otra toma | **Hacer otra toma** |
| Armar para DaVinci / Armar con lo que elegiste ahora | **Armar el video** / **Armarlo de nuevo** |
| Armar de nuevo (el guion) | **Volver a empezar** (en «Más opciones», con lo que se pierde) |
| Mapa de producción | **Las imágenes del video** |
| Guion de lectura | **El texto para leer** |
| Prompt de la imagen / del movimiento | **Texto para pedir la imagen** / **el movimiento** |
| Copiar para ElevenLabs | **Copiar el texto** (con borde) |

«Armar» queda para una sola cosa del video: juntar las tomas. Chips, los mismos en las tres pantallas: Sin empezar · Falta hacer las tomas · Falta elegir N · Listo para armar · Listo para descargar · Cambiaste algo. Un test falla si vuelven las palabras viejas a estas vistas.

## 5. El reel (Spec-880)

Está construido en su rama hasta C4 y falta probarlo en DaVinci. **No se muestra hasta que funcione:** nada de tarjetas apagadas.

Propuesta: **primero esta spec, después la 880 entra encima** como una pieza más (`/video/reel`), con su pantalla ya rediseñada. Al revés habría que ubicarla dos veces. Choca en `video.ejs`, `paquete-video.js` y `calabaza-video.js`; el contenido del reel (`reel.js`, su router y sus servicios) no se toca. Antes de empezar, el stash se guarda como commit en su rama: hoy es la única copia completa de `reel.js` en git.

## 6. Lo que no cambia

El asistente y sus cuatro pasos, la pantalla de cada miniatura, los jobs, los prompts, los archivos que se bajan, la gramática visual (Spec-550) y las direcciones viejas: `…/video#calabaza`, `#guion` y `#mapa` llevan a donde corresponde.

**Fuera de esta spec:** usuarios o perfiles («entrar como Lucas»), avisos al celular, retocar las miniaturas.

## 7. PLAN

| # | Qué | Archivos | Se da por hecho cuando |
|---|---|---|---|
| **C1 El estado, en un solo lugar** | `situacion(estado, texto, titulo)` → la clave del chip y el paso que sigue. La usan `GET …/calabaza` y `GET /video/historias`, que suma `intro`, `outro` y en qué trabaja. La función `estado()` del JS se va | `calabaza/estado.py`, `calabaza_router.py`, `video_router.py` | pytest: una prueba por situación; una historia sin guion responde «sin empezar» |
| **C2 Menú, inicio y «Videos»** | §3.1 y §3.2 | `sidebar.ejs`, `home.ejs`, `video/index.ejs`, `armar-guion.js`, `gallery.ejs`, `relato_acciones.ejs` | Vitest; E2E `video-menu`, `inicio`, `sidebar` |
| **C3 La historia y sus páginas** | §3.3: `paquete-video.js` (617 líneas, tres pestañas) se parte en lo común, las imágenes y la lectura. Rutas nuevas y links viejos | `relatos.controller.ts`, `routes/index.ts`, `views/video/*`, `public/js/` | Vitest; E2E `paquete-video`: todo lo que se editaba y bajaba, sigue |
| **C4 Intro y outro por pasos** | §3.4 y la salida del modal | `calabaza-video.js`, `views/video/calabaza.ejs`, `ia_modal.ejs`, `ia-modal.js` | Vitest del paso que sigue; E2E con un `estado.json` sembrado (sin GPU): elegir, avanzar, descargar |
| **C5 Palabras y cierre** | §4 en vistas, JS y `core_messages.yaml`; el test de palabras; CLAUDE.md | — | `make test`, `make lint`, `npm test`, E2E, `make dev-status` en verde |
| **C6 La prueba con Lucas** | En dev, con una historia sin empezar y sin explicarle: «hacé el intro de esta». Se anota dónde se traba y se corrige eso | — | Llega a escuchar la voz sin ayuda |

C1 y C2 ya resuelven el «no sé por dónde empezar» y se pueden mostrar solos. A prod, con `make deploy`, después de C6.

**Riesgos**
- **Partir `paquete-video.js` puede perder un guardado.** Los E2E de hoy se corren sin tocar lo que afirman (solo cómo llegan a cada página) antes de cambiar textos.
- **`hx-boost` deja vivos los listeners** entre páginas: cada script nuevo revisa que su página esté presente, como hoy.
- **`GET /video/historias` lee un `estado.json` por pieza:** con 27 historias no pesa; solo se leen las que tienen guion.

**Siempre:** textos sin jerga, colores del tema, `ForgeConfirm`. **Preguntar antes:** sacar una función, sumar una dependencia. **Nunca:** que un GET arranque trabajo, dos botones llenos con acciones distintas, editar `src/` con tomas corriendo en dev.

## 8. Decisiones (usuario, 2026-12-30)

- **D1. El orden:** esta spec primero y el reel (Spec-880) después, como una pieza más (§5).
- **D2. «El texto para leer» va en segundo plano** (§3.3): hoy los chicos leen un texto propio.
- **D3. El inicio con tres puertas** (§3.1), para todos.

## 9. TASKS (2026-12-30)

En cada una, primero el test que falla y después el código. Cada corte cierra con sus tests en verde, `make dev-status` y la URL para mirar.

### C0 Preparar
- [x] **T0.1** Resguardar el reel: el stash `spec-880 reel: WIP` (con sus archivos sin seguimiento, `reel.js` entre ellos) pasa a un commit en `feat/spec-880-reel`, en un worktree aparte para no mover dev. Se compara el commit con el stash antes de soltarlo; el stash se borra solo si son iguales. Sin push.
- [x] **T0.2** Crear `feat/spec-900-videos-para-lucas` desde `main`.
- [x] **T0.3** Punto de partida: correr `make test`, `npm test` y los E2E `paquete-video`, `video-menu`, `inicio`, `sidebar`, `relatos`, `relato-corto` y `largo-apagado`; anotar lo que ya falle.

### C1 El estado, en un solo lugar
- [x] **T1.1** `calabaza/estado.py` → `situacion(...)`: función pura que devuelve `clave` (`sin_texto`, `sin_empezar`, `faltan_tomas`, `falta_elegir`, `para_armar`, `listo`, `cambio`), `paso` (1–4) y `faltan`. `tests/unit/test_calabaza_situacion.py`: un caso por clave, más «armado y después cambió una elección» y «armado y después cambió el texto».
- [x] **T1.2** `GET …/calabaza` suma `situacion` a cada pieza, sin sacar campos (`test_calabaza_api.py`).
- [x] **T1.3** `GET /video/historias` suma `intro`, `outro` (la situación; `null` sin guion) y `trabajo` (`{kind, cual, paso}` o `null`). `trabajando` se queda. Lee el `estado.json` solo de las que tienen guion (`test_video_historias_api.py`).

### C2 Menú, inicio y «Videos»
- [x] **T2.1** `sidebar.ejs`: grupos «Escribir» y «El video», «Videos» en vez de «Para el video»; colapsado, sin títulos. El Tablero, solo en dev, al final. E2E `sidebar`.
- [x] **T2.2** `home.ejs`: «¿Qué vas a hacer hoy?» con las tres puertas; el consejo se muda a `asistente/direccion.ejs`. E2E `inicio`: sigue entrando sin scroll.
- [x] **T2.3** `public/js/situacion.js` (UMD): de `clave` a texto y variante del chip (§4). Lo usan las tres pantallas; en la vista EJS, el mismo mapa desde `utils/situacion.ts`, con un test que compara los dos.
- [x] **T2.4** `video/index.ejs`: las filas en dos grupos (§3.2). Tests: solo nuevas, solo empezadas, las dos, ninguna, trabajando, IA del largo apagada, el relato cambió, versión más nueva.
- [x] **T2.5** `armar-guion.js`: los textos de «Empezar el video». El mismo botón en `relato_acciones.ejs`; en la galería, «El video» y el chip «Video sin empezar». Tests `armar-guion`, `relatos.view`, `gallery.view`; E2E `video-menu`.

**Para mirar:** `https://storymaker.test` y `https://storymaker.test/video`.

### C3 La historia y sus páginas
- [x] **T3.1** Rutas `…/video/intro|outro|imagenes|lectura` con una carga de datos común en `video.controller.ts` (`videoPage` se muda ahí). Una pieza que no existe → 404; sin guion → `/video`.
- [x] **T3.2** `paquete-video.js` se parte **sin cambiar textos ni lo que hace**: `video-comun.js` (datos, cuentas, guardado, avisos), `video-lectura.js` y `video-imagenes.js`. Los E2E de `paquete-video` cambian solo cómo llegan a cada página.
- [x] **T3.3** `video/historia.ejs`: las piezas con su chip, el botón lleno en la primera sin terminar, «También tenés», «Más opciones» (`<details>`) y los avisos. Test: nunca más de un botón lleno; ninguno con todo listo.
- [x] **T3.4** «Quién lee» y la duración pasan a la lectura; la cuenta de imágenes, a las imágenes.
- [x] **T3.5** Links viejos: `#calabaza` se queda en la historia, `#guion` va a `/lectura` y `#mapa` a `/imagenes`. «←» vuelve un nivel (pieza → historia → Videos).

**Para mirar:** la página de «El monte prohibido» en dev, que tiene el intro terminado.

### C4 Intro y outro por pasos
- [x] **T4.1** `video/calabaza.ejs` y `calabaza-video.js`: la barra de cuatro pasos, abierta en `situacion.paso`; los hechos, en una línea con «Cambiar». `botonTomas` y `puedeArmar` quedan; `estado()` se va.
- [x] **T4.2** Paso 1: guardar **antes** de pedir la voz. Hoy el pedido no espera al autoguardado (0,8 s) y puede salir con el texto anterior. Test con el guardado pendiente.
- [x] **T4.3** Paso 3: una frase por vez, con la tira de números. Funciones puras y sus tests: próxima sin elegir, anterior y siguiente, frase sin tomas. Al elegir avanza; con todas, pasa al paso 4. Sin reproducción automática.
- [x] **T4.4** Paso 4: armar, mirar, «Descargar para DaVinci» y «.mp4»; el armado viejo sigue bajándose con su aviso.
- [x] **T4.5** `ia-modal.js`: opción `salir: {texto, href}` y confirmación al cancelar, solo para los trabajos de la Calabaza. `ForgeConfirm` tiene que verse por encima del modal y no quedar `inert`. El guion y las miniaturas quedan igual.
- [x] **T4.6** El arnés E2E siembra un intro con tomas (videos de un segundo hechos con ffmpeg, `CALABAZA_DIR` descartable). `calabaza-pasos.spec.ts`: abre en el paso 3, elegir avanza, recargar vuelve al mismo paso, con el armado sembrado se descarga.

**Para mirar:** el intro (terminado) y el outro (sin empezar) de «El monte prohibido».

### C5 Palabras y cierre
- [x] **T5.1** El resto de §4 en vistas, JS y `core_messages.yaml`; la ayuda del outro sin «Buenas noches».
- [x] **T5.2** `videos-palabras.view.test.ts`: falla si vuelven las palabras de la columna «Hoy» a lo que se lee en estas pantallas.
- [x] **T5.3** Repaso a 1366×768 y en celular: capturas de las seis pantallas en `tmp/900/despues/`, contra las de hoy.
- [x] **T5.4** `CLAUDE.md`, el estado de esta spec y una nota en 610, 830 y 870. `make test`, `make lint`, `npm test`, E2E completos, `make dev-status`.

### C6 Lucas
- [ ] **T6.1** Lucas, en dev, con una historia sin empezar: «hacé el intro de esta», sin explicarle nada. El usuario anota dónde se traba.
- [ ] **T6.2** Se corrige eso y nada más. Commit, PR y `make deploy`, cada uno con el OK del usuario.

### Notas de la implementación (2026-12-30)

- **T0.1:** el reel quedó en el commit `3898918` de `feat/spec-880-reel` (local, sin push), idéntico al stash; el stash se borró.
- **Un error de antes, arreglado en C3:** con `hx-boost`, cada visita sumaba otra copia viva de `paquete-video.js`, y la vieja seguía guardando en su versión del relato. Ahora hay un solo juego de listeners (`video-comun.js`) y un E2E que cuenta los guardados. La rama del reel traía otro arreglo para lo mismo: al sumarla vale este, y `reel.js` se anota con `ForgeVideo.registrar`.
- **Los pasos hechos** se abren tocándolos en la barra; no hay una línea por paso con «Cambiar» (§3.4): repetía la barra.
- **Los rótulos** viven en un solo archivo (`public/js/situacion.js`) que usan el navegador y las vistas: no hay dos mapas que comparar (T2.3). El test compara sus claves con las del Core.
- **T4.6:** en vez de sembrar un `estado.json`, el arnés corre los jobs de verdad con la voz, las tomas y la biblioteca de mentira.
- El inicio suma «Seguir con una historia que ya empecé» (a «Mis historias»), que antes era un botón.
- «Descargar PDF» quedó como botón lleno en las imágenes y en el texto para leer: es la única acción principal de esas páginas.
- Los E2E se pueden correr en dos mitades a la vez (`E2E_CARRIL`).
