# SPEC-830: La Calabaza presenta el episodio (el video del intro y el outro)

**Fecha:** 2026-11-30
**Tipo:** SDD: arnés de video (audiogen + ComfyUI + Python) dentro del sitio, spikes primero
**Estado:** CONSTRUIDA en dev (2026-12-06): C0–C5 hechos y probados de punta a punta con «El monte prohibido» (intro: voz, 15 tomas en 22 min, armado y descargas). Falta el pase a prod (`make deploy`, con el OK del usuario). Spikes S1–S4 cerrados.
**Rama:** `feat/spec-830-calabaza-presenta` (desde `development`)
**Usa:** Spec-610 (el paquete: el texto del intro y el outro, **sin cambios**), Spec-810 (lo aprendido de LTX-2.3), Spec-800 (el cuerpo de la Calabaza), Spec-790 (`ComfyClient`, la espera de GPU, D15), Spec-795 (el tablero), Spec-460 (jobs), `audiogen` (la voz `calabaza`, SDD 170).
**Aparte:** los reels de los relatos (otro apartado, seguramente sin la Calabaza).
**Cambiada por:** Spec-900 (2026-12-30): §5: el intro y el outro se hacen en cuatro pasos, cada uno en su página.

---

## ASSUMPTIONS

1. Lo pidió el usuario el 2026-11-30: **lo único que se genera solo, por ahora, es la Calabaza de la Cripta en el intro y el outro** de cada relato. La lectura la graban los chicos con su voz (decisión de la familia); el guion (Spec-610) queda como está.
2. Pidió también **desafiar lo construido** y pensarlo sin el sesgo de la 810. Y que este flujo sea **el modelo** para lo que viene: el proyecto de DaVinci Resolve, las imágenes con ComfyUI, etc. Por eso importa tanto el **patrón del arnés** como el video.
3. El texto ya existe y se edita en «Para el video» → «La calabaza» (`calabaza.intro`, 50–80 palabras; `calabaza.outro`, 100–140, termina en «Buenas noches»). `presentador.yaml` ya tiene un `cierre_fijo` (vacío).
4. La voz es la de `audiogen` **producción**, `[voice=calabaza-grave]` (D15; los spikes usaron `calabaza` de dev): grave, susurrada, lenta. La semilla de cada segmento sale del **hash de su texto** (SDD 170, P1): una oración que no cambió da el mismo audio.
5. **El diseño de la Calabaza está definido** (usuario, 2026-11-30): la figura grande de `scripts/research/790/insumos/calabaza/diseno_definido_2026-11-30.jpg` (camisa violeta, chaleco negro con cadena, capa negra con forro y vivos violetas y cuello alto, pantalón, botas, guantes, auriculares y micrófono). La biblioteca y las poses salen de ahí.
6. Todo local, en la RTX 3060 de 12 GB que comparten las miniaturas de Yael y `audiogen`.
7. **Respuestas del usuario (2026-11-30):**
   - **Nada de frases fijas:** cada relato puede cerrar distinto, así que no hay «Buenas noches» grabado una vez; se sintetiza todo el texto.
   - **Música no:** los videos se arman con la voz, efectos (FX) y sonidos.
   - **El estilo de Lucas:** usa DaVinci **gratis**, transiciones tipo **glitch** y textos animados tipo **máquina de escribir** (el usuario sugiere Blender).
   - **Pocos recursos y los eligen ellos:** el escenario, FX, la imagen de la Calabaza y las fuentes. Los comparten; no se generan sonidos con IA: **un banco, y ellos eligen qué va**.

## 1. Qué tenía de malo el flujo de la 810 (el desafío)

La 810 respondía «¿puede hablar?», no «¿cómo se produce un programa todas las semanas?». Hecho por episodio, ese flujo:
- **Tira los dados en cada toma:** las poses, el cuerpo y la cripta se regeneran en cada episodio; la Calabaza puede salir un poco distinta cada vez, y lo bueno de un episodio no queda para el siguiente.
- **Es caro:** ~0,85 min de GPU por segundo (dos tomas siempre) → **más de una hora por episodio**, la mayor parte en planos donde la boca casi no se ve.
- **Corregir una frase es rehacer todo.**
- **No se ve nada hasta el final:** una hora de GPU para saber si el corte quedó bien.
- **Termina en un MP4**, que DaVinci no puede reabrir como proyecto.

Un programa de TV con presentador no se hace así: tiene **cortinas fijas**, un **set y planos fijos**, y lo único que cambia cada semana es **lo que dice**. Se planifica (guion técnico) antes de grabar, se ve un borrador, se graba solo lo nuevo y se monta.

## 2. Los principios del arnés (los que se replican después)

1. **Lo fijo se hace una vez; por episodio solo lo que cambia.** El set (la cripta), las poses, los planos de escucha y los detalles son una **biblioteca** aprobada en el tablero; los FX y las fuentes salen del **banco**, elegidos por los chicos. Por episodio se genera solo lo que la Calabaza dice mirando a cámara. Frases fijas, ninguna: lo que dice cambia en cada relato.
2. **Primero el plan, después la GPU.** Python arma un **plan de tomas** (qué plano cubre cada frase) en segundos y un **borrador** (las fotos de cada toma con la voz real) para verlo antes de gastar GPU. Es la máxima del sitio: lo conceptual se resuelve antes; lo caro, después.
3. **El plan es una línea de tiempo.** Se guarda en un formato de montaje (OpenTimelineIO, que exporta FCPXML para DaVinci). El MP4 sale de esa línea de tiempo; DaVinci la puede abrir. Es el puente a la producción del episodio entero.
4. **Unidades chicas con su huella.** Cada toma se identifica por el hash de lo que la produjo (audio, pose, prompt, semilla). Cambiar una frase rehace **solo** las tomas de esa frase: la voz de las otras sale igual (semilla por texto) y sus tomas se reusan.
5. **Se chequea sin IA y nada se corrige solo.** Cada toma pasa chequeos (duración, cuadros negros, la cabeza igual a la de referencia, el violeta de los ojos); si falla, otra semilla, y si no, queda marcada para que una persona decida.
6. **Se elige donde la IA varía.** Para cada toma generada se puede pedir «otra toma»; nunca se reemplaza sola una que ya se aprobó.

## 3. El flujo

```
UNA VEZ (con el cuerpo de la 800, aprobado en el tablero)
  biblioteca (Claude, aprobada en el tablero): la cripta · las poses · planos de escucha · detalles
  banco (los chicos): FX · el escenario · fuentes · la imagen de la Calabaza

POR EPISODIO (intro y outro, por separado)
  texto ─► [1] voz: audiogen, una oración por segmento ─► WAV + tiempos de cada oración
         ─► [2] plan: Python reparte las oraciones en tomas ─► línea de tiempo (OTIO)
         ─► [3] borrador: las fotos de cada toma + la voz (ffmpeg, segundos) ─► se mira en la web
         ─► [4] tomas nuevas: LTX solo en los huecos «habla a cámara» (con hash; se reusan)
         ─► [5] montaje: Python arma el MP4 desde la línea de tiempo (cortes, cámara, color, ojos,
                FX elegidos, títulos tipo máquina de escribir, transiciones glitch)
         ─► MP4 + la línea de tiempo para DaVinci (FCPXML + los archivos)
```

### 3.1 Los pasos
- **[1] Voz.** Una oración por segmento en el DSL de `audiogen` (`[voice=calabaza-grave]`, D15). Vuelve el WAV y, como cada segmento es una oración, sus tiempos exactos (sin modelo de alineado). Se sintetiza **todo** el texto, el cierre también (cada relato puede cerrar distinto).
- **[2] Plan** (Python, determinístico, semilla por episodio). Reglas en `config/calabaza/plan.yaml`:
  - intro: la **cortina de entrada** (el título del relato tipo máquina de escribir sobre la cripta, con el FX elegido; sin GPU) → la primera oración en **plano medio hablando** (el que les gustó) → el resto en **primer plano hablando**, con detalles de la cripta o planos de escucha en los silencios largos;
  - outro: lo mismo y, al final, la **cortina de salida** (los ojos que se apagan y el texto que elijan);
  - entre bloques, la transición elegida (glitch o corte);
  - cortes cada 1,5–2,5 s en los silencios (lo de la 810), sin repetir la misma pose dos tomas seguidas, golpes de zoom en las palabras fuertes.
  - Cuántas tomas habladas en plano medio (las más caras y las que más se alejan) es un tope de la config.
- **[3] Borrador.** Cada hueco a generar se muestra con la foto de su pose; los de la biblioteca, con su clip. Se ve en la pestaña en segundos, con la voz real: si el ritmo o el reparto no van, se cambia el plan (otra semilla, o mover una toma) **antes** de gastar GPU.
- **[4] Tomas nuevas.** LTX-2.3 con el audio de ese tramo y la pose de la biblioteca, una toma por llamada (D15 de la 790). **Dos tomas por tramo, con semillas distintas, y las elige Lucas** (D13); el chequeo del principio 5 marca las que fallan en lo evidente, no las descarta. Primer plano a 512², plano medio a 832 × 448.
- **[5] Montaje.** Python resuelve la línea de tiempo: corta, aplica la cámara (mano, acercamientos), corrige el color de la cripta, devuelve el violeta de los ojos (siguiendo la cara cuadro a cuadro) y pone **siempre el audio de [1]**. Suma los FX elegidos en su lugar, los títulos y las transiciones. Exporta el MP4 (1280 × 720, H.264 + AAC) y el FCPXML con los archivos de cada toma.
- **Títulos y glitch como clips, no como efectos:** el FCPXML no lleva los efectos de Fusion de DaVinci, así que la máquina de escribir y el glitch se **renderizan como clips** (Python + ffmpeg: letra por letra con la fuente del banco; el glitch con cortes de color y desplazamientos de franjas) y van en su pista. Así salen iguales en el MP4 y en DaVinci, y Lucas los puede mover o cambiar. Blender queda para títulos en 3D si hacen falta (el MCP de Blender está disponible; se decide en S2 si Python alcanza).

### 3.2 Cuánto cuesta (a medir en S3)
Con la biblioteca, por episodio solo se generan los tramos en que habla a cámara. Estimado: el intro (~40 s con la voz lenta) ~10 min, el outro (~70 s) ~15 min: **~25 min por episodio contra ~75**. Una corrección de una oración: unos minutos.

## 4. El banco del canal (una vez, y para todos los flujos)
El canal no tiene recursos propios todavía y los videos **no llevan música**: se arman con la voz, FX y sonidos. Para el intro y el outro hacen falta pocos: **el escenario, FX, la imagen de la Calabaza y las fuentes** (usuario, 2026-11-30). El banco es de todo el canal: después lo usan el episodio en DaVinci y los reels.

- **Dónde:** `data/banco/` (fuera de git: pesa y es material de los chicos), **uno solo para dev y prod** (montado de solo lectura en los contenedores), con `escenario/`, `fx/`, `calabaza/` (la biblioteca de §4.1), `fuentes/` y `entrada/` (lo que llega sin registrar).
- **Cómo entra:** Lucas y Yael lo comparten, el usuario lo deja en `entrada/` y `uv run python -m src banco registrar` lo pasa a su carpeta con su ficha (pregunta lo que falta, no adivina). Lo que genera Claude pasa por el tablero y entra al aprobarse. **No se generan sonidos con IA.**
- **Ficha por pieza** (`data/banco/banco.yaml`): nombre, tipo, una etiqueta corta («puerta», «golpe», «viento»), de dónde salió (grabado · descargado · generado), link y autor, **licencia** (sirven CC0, la de Pixabay, la de la biblioteca de audio de YouTube y CC-BY con el crédito; **no** sirven NC, «sacado de otro video» ni sin licencia), crédito si hace falta, hash y si está aprobada.
- **Lo eligen ellos:** en «La calabaza» (§5) eligen del banco qué FX va en cada momento, la fuente y la transición; nada se elige solo. Lo último que eligieron queda como propuesta para el próximo episodio. Una pieza sin licencia que sirva o sin aprobar no aparece para elegir.
- **La lista de lo que hay que conseguir:** `specs/830_anexo_recursos_a_conseguir.md` y el doc «Recursos a conseguir para el canal».

### 4.1 La biblioteca de la Calabaza (la genera Claude)
- Se arma desde el diseño definido (la figura grande de la lámina) y se aprueba en el tablero de dev: **la cripta** (el set, sin la Calabaza, para las cortinas y los títulos; si los chicos traen su escenario, manda el de ellos), **los ojos que se encienden y se apagan** (2 clips cortos sin voz, para las cortinas), **planos de escucha** (2–3 loops de 4 s en medio y lateral, respirando, mirando), **detalles de la cripta** (velas, el micrófono, la mano con el guante, los auriculares), y las **poses** de inicio de las tomas habladas (6–8).
- Vive en `data/banco/calabaza/`; su ficha suma semilla, prompt y de qué se hizo. El sonido de las cortinas sale de los FX que eligen.
- Comando de Claude: `uv run python -m src calabaza biblioteca <pieza>` (genera candidatas y publica en el tablero) y `… elegir <pieza> <n>`.

## 5. En el sitio
- **«Para el video» → «La calabaza»**, que ya existe. Debajo de cada texto (intro y outro), en orden y con su estado:
  0. **«Lo que lleva»** (sin IA): del banco, qué FX va en la entrada, en la salida y en cada momento marcado del borrador; la fuente de los títulos; la transición (glitch o corte). Viene propuesto con lo del episodio anterior.
  1. **«Escuchar la voz»** (job corto, ~1 min) → el audio, y cuánto dura de verdad.
  2. **«Ver el borrador»** (sin GPU) → el borrador con la voz, los FX, los títulos y las transiciones ya puestos; «Otro reparto» si no va.
  3. **«Armar el video»** (job, con el tiempo estimado y la cola de GPU) → el video y, debajo, **las tomas una por una** (§5.2).
  4. **«Descargar .mp4»** y **«Descargar para DaVinci»** (zip con el FCPXML y las tomas).
- Si el texto cambia, cada paso dice qué quedó desactualizado y qué se reusa («cambiaron 2 oraciones: se rearman 3 tomas»).
- El resumen de arriba («Episodio ≈ 7 min 44 s, con la calabaza») usa la duración real de la voz cuando la hay.
- Sin pasos nuevos en el asistente: todo vive dentro de la pestaña. **Se llega también desde el menú** («Para el video», Spec-870): la tarjeta de cada historia suma un chip del intro y el outro («sin hacer» / «hechos» / «desactualizados»).

### 5.1 Lo que recibe Lucas para DaVinci («Descargar para DaVinci»)
Un zip con la línea de tiempo (FCPXML) y una carpeta con los archivos; en DaVinci gratis: Archivo → Importar → Línea de tiempo, y «Volver a vincular» la carpeta si pide.
- **Editable:** cada toma como clip suelto en su pista (Calabaza, cortinas, detalles), los cortes, cada FX en su pista, los títulos y el glitch como clips.
- **La voz en su propia pista, continua (D10):** el master de `audiogen` entero, debajo de los videos, con el adelanto de D7 ya aplicado; las tomas van **sin audio**. Así Lucas cambia o recorta una toma sin tocar la voz, y una toma rehecha en el sitio entra en su lugar sin mover nada. (El spike S2 llevaba la voz pegada en cada toma: hay que probar la pista aparte en su DaVinci.) Puede mover, recortar, borrar, cambiar un FX o un título, y sumar los suyos.
- **Ya horneado en cada toma:** el violeta de los ojos y el color de la cripta (el arreglo técnico, para que la toma se vea bien suelta). Los movimientos de cámara (zoom, mano): en S2 se ve si llegan como movimiento editable de DaVinci; si no, van horneados.
- **No es un `.drp`** (el proyecto propio de DaVinci, cerrado): es una línea de tiempo que DaVinci importa. Y es de ida: lo que Lucas cambia en DaVinci no vuelve al sitio.
- **Se arma con su configuración** (resolución y cuadros por segundo de sus proyectos), para que pegue en su línea de tiempo sin reescalar.

### 5.2 Las tomas una por una (D9, D13)
Debajo del video armado, cada tramo hablado con su número, su plano, la oración que cubre y **sus dos tomas** con su tramo de voz, para que Lucas las mire sueltas y elija (D13). En cada tramo:
- **«Otra toma»:** la misma toma con otra semilla (un gesto raro, se da vuelta, la boca no acompaña).
- **«Más boca» / «Menos boca»:** la rehace con el nivel de boca de al lado (§12, D8); muestra en cuál está.
- **«Me quedo con esta»:** la marca aprobada. **Nunca se reemplaza sola una toma aprobada** (principio 6); rehacer pregunta con `ForgeConfirm` y dice cuánto tarda (2 a 4 min).
- Rehacer una toma es un job chico de una toma (`calabaza_video {paso: toma, toma: n, nivel?}`), con la espera de GPU. Las otras no se tocan.
- **Con el audio no pasa nada:** la voz nunca se regenera; la duración de la toma la fija su tramo, así que la nueva dura lo mismo y el montaje no se corre; el adelanto de D7 se aplica al armar, no dentro de la toma; los cortes caen en los silencios entre oraciones. Lo único que puede cambiar es la pose con que termina la toma (el corte con la siguiente).
- Lo que no se cambia desde acá: **el texto**. Cambiar lo que dice la Calabaza es el paso de la voz; ahí se rehacen solo las tomas de las oraciones que cambiaron (principio 4).
- El chequeo sin IA (principio 5) solo saca lo evidente (cuadros negros, la cabeza que no es la de referencia, de espaldas). **Si la boca acompaña la voz lo decide Lucas mirando:** no hay un detector confiable para una boca de calabaza (los que hay son para caras humanas).
- **Lo que enseñó S3 v3 (2026-12-06):** con dos tomas por tramo Lucas eligió 17 de 20 a la primera; los 3 que no, todos por la pose de entrada («Divertido», boca tallada como una raya), no por la semilla. Así que: (1) **dos tomas alcanzan**; (2) **la pose de entrada tiene que tener la boca abierta** (dientes separados): es una condición de la biblioteca, no algo que Lucas tenga que arreglar; (3) lo que usó fue «esta va» y «ninguna va → otra»: nunca pidió más o menos boca.

## 6. Dónde vive
```
config/calabaza/{calabaza,plan}.yaml, prompts/{plano_medio,primer_plano,biblioteca_*}.md, workflows/ltx/
data/banco/ + banco.yaml          → el banco del canal (§4), uno para dev y prod
src/application/services/banco.py → leer el banco por rol, registrar, chequear licencia y hash
src/application/services/calabaza/
  voz.py (audiogen) · plan.py (el plan y la línea de tiempo, Python puro) · borrador.py
  tomas.py (LTX, hash, chequeos) · montaje.py (cortes, cámara, color, ojos, MP4, FCPXML)
src/infrastructure/adapters/audiogen/client.py
data/<env>/calabaza/<narrative_id>/{intro,outro}/   → voz, plan (.otio), tomas (por hash), MP4
```
- Job `calabaza_video` {narrative_id, cual: intro | outro, paso: voz | tomas} con la espera de GPU de las miniaturas.
- `video_script.data.calabaza.{intro,outro}`: lo que se guarda para saber si está al día (hash del texto, del plan y de cada toma). Sin tablas nuevas.
- OpenTimelineIO (Apache 2.0) como dependencia nueva, con su adaptador de FCPXML (se pregunta antes).

## 7. Spikes (antes de construir)
Scripts en `scripts/research/830/`, todo al tablero de dev.

| Spike | Pregunta | Pasa si |
|---|---|---|
| **S1 la voz** | ¿Una oración por segmento da tiempos exactos y la misma oración da el mismo audio (para reusar tomas)? Con el susurro, ¿LTX mueve la boca en primer plano? | Audio idéntico por oración; la Calabaza «habla» en el tablero |
| **S2 plan y borrador** | Con un intro y un outro reales: el plan, el borrador y el MP4 armado solo con fotos y la voz. ¿Python hace bien la máquina de escribir y el glitch (o hace falta Blender)? ¿DaVinci gratis abre el FCPXML con las tomas, los títulos y los FX en su lugar, y llegan los zooms como movimiento editable? | El borrador sirve para decidir; Lucas lo abre en su DaVinci y lo puede editar |
| **S3 punta a punta** | Una biblioteca mínima (con el busto de la 810) + las tomas nuevas + el montaje con ojos y color: tiempo real y si se ve de una pieza | «Esto va al canal»; tiempos para `estimated_seconds` |
| **S4 la biblioteca** | Con el diseño definido: la cripta, los ojos que se encienden y se apagan, escucha, detalles, poses | Aprobada en el tablero |

S1 y S2 no necesitan el cuerpo; S3 y S4 usan el diseño definido.

## 8. Testing (al construir)
- Unit: el plan (cortinas en su lugar, topes, sin repetir poses, cortes en silencios), la línea de tiempo (las duraciones suman la del audio), los hash (cambiar una oración invalida solo sus tomas), chequeos de toma, cliente de audiogen con un falso.
- Integración: el job punta a punta con `FakeComfy` y un audiogen falso; el MP4 dura lo que el audio y el FCPXML referencia todas las tomas.
- Vitest/E2E: la pestaña con sus tres pasos y los estados («desactualizado», «se reusan N tomas»).
- Rehacer una toma (§5.2): cambia solo esa toma (hash, semilla o nivel), conserva su duración, no toca la voz ni las otras; una aprobada no se reemplaza sin confirmar; el FCPXML apunta a la toma nueva y la voz sigue en su pista.

## 9. Boundaries
- **Siempre:** una tarea por llamada a ComfyUI; prompts en positivo; el audio del MP4 es el de audiogen; la IA solo con un botón; textos y prompts en `config/` (Spec-620); liberar la VRAM.
- **Preguntar antes:** bajar un modelo o sumar una dependencia; publicar fuera del tablero de dev; desplegar.
- **Nunca:** la nube; subir la Calabaza o su voz a un servicio externo; correr mientras hay una miniatura en curso.

## 10. Decisiones (usuario, 2026-11-30)
1. **Sin frases fijas** («Buenas noches» y el resto se sintetizan en cada relato). Las cortinas quedan, pero sin voz: título y ojos, con el FX que elijan.
2. **DaVinci gratis.** FCPXML (anda en la gratis); glitch y máquina de escribir como clips renderizados.
3. **Dónde se arma:** primero en dev (`storymaker.test`); pasa al sitio de los chicos (prod) con `make deploy` cuando lo aprueben.
4. **Los recursos los comparten los chicos**; son pocos (escenario, FX, la imagen de la Calabaza, fuentes).
5. **No se generan sonidos con IA:** un banco y ellos eligen.
6. **El guion ya no exige «Buenas noches»** (usuario, 2026-11-30): `presentador.yaml` → `outro.cierre` es una guía para la IA («la de siempre, pero puede ser otra») y `VideoScriptBuilder` ya no lo chequea. Hecho en esta rama.

## 11. Preguntas abiertas
Ninguna (la de la resolución de Lucas se respondió en D14).

---

## PLAN

Dos fases. **A: los spikes** (scripts en `scripts/research/830/`, sin tocar el sitio, cada uno al tablero con su checkpoint). **B: construir**, en cortes que se pueden ver uno por uno en «La calabaza». B arranca solo con S1 y S2 aprobados; S3 y S4 pueden ir en paralelo a B1–B3.

### A. Spikes

```
S1 la voz ──► S2 plan, borrador y DaVinci ──► S3 punta a punta
                                     S4 la biblioteca ──┘   (S4 necesita el escenario de los chicos o el que se genere)
```

| Spike | Qué se hace | Se apoya en | Checkpoint |
|---|---|---|---|
| **S1** | Un intro y un outro reales (de un relato de dev) → `audiogen`, una oración por segmento. Se mide: ¿la misma oración da el mismo audio (bit a bit, o casi)?, ¿suena de corrido o cortado entre oraciones?, los tiempos de cada oración. Después, 2 tomas de LTX en primer plano con ese audio: ¿la boca se mueve con el susurro? | `audiogen` (:8050), `arnes.py` de la 810 (`tramos`, `ClienteVideo`, `chequear`) | Tablero: el audio y las 2 tomas; «la voz sale igual» medido |
| **S2** | El plan (Python) con las reglas de §3.1, el borrador (fotos + voz + FX de prueba + títulos y glitch hechos con Python), el MP4 y el **FCPXML**. Se prueban dos escritores de FCPXML: OpenTimelineIO con su adaptador y uno propio chico (FCPXML 1.10, solo lo que usamos). **Lucas lo abre en su DaVinci.** | S1, la imagen de la Calabaza, FX de prueba (CC0) | Tablero: el borrador; Lucas: «lo abro y lo puedo editar»; se elige el escritor |
| **S4** | La biblioteca desde el diseño definido: la cripta (o el escenario de los chicos), los ojos que se encienden y se apagan, 2–3 planos de escucha, 4 detalles, 6–8 poses | Qwen-Edit, LTX (lo de la 800 y la 810) | Tablero: aprobada pieza por pieza |
| **S3** | Punta a punta con lo de S2 y S4: las tomas habladas de verdad, el montaje (cortes, cámara, ojos, color, FX, títulos, glitch), MP4 y FCPXML. Se mide el tiempo de GPU | S2, S4 | Tablero: «esto va al canal»; los tiempos para `estimated_seconds` |

### B. Construir (después de S1 y S2)

| Corte | Qué | Se ve en dev |
|---|---|---|
| **B1 el banco** | `src/domain/banco.py` (pieza, ficha, licencias que sirven), `src/application/services/banco.py` (leer por tipo y etiqueta, hash, chequeo de licencia y aprobación), CLI `banco registrar | lista`, `data/banco/` montado de solo lectura en los dos compose, `GET /banco` | `make dev-rebuild`; `uv run python -m src banco lista` |
| **B2 la voz** | `src/infrastructure/adapters/audiogen/client.py` (DSL, job, audio; falso para tests), `calabaza/voz.py`, job `calabaza_video {paso: voz}`, «Escuchar la voz» con la duración real | La pestaña «La calabaza» con el audio |
| **B3 lo que lleva, el plan y el borrador** | `config/calabaza/plan.yaml`, `calabaza/plan.py` (Python puro), `calabaza/titulos.py` (máquina de escribir y glitch como clips), `calabaza/borrador.py`; «Lo que lleva» (FX, fuente, transición del banco) y «Ver el borrador» / «Otro reparto» | El borrador con la voz, los FX y los títulos |
| **B4 las tomas** | `calabaza/tomas.py` (LTX una por llamada, hash, chequeos, hasta 2 semillas, el nivel de boca por toma), `video_script.data.calabaza`, la espera de GPU de las miniaturas, «Armar el video» y las tomas una por una (§5.2: «Otra toma», «Más boca / Menos boca», «Me quedo con esta») | Las tomas en la pestaña, «se reusan N tomas» |
| **B5 el montaje y las descargas** | `calabaza/montaje.py` (cortes, cámara, ojos, color, FX, títulos), el escritor de FCPXML elegido en S2, «Descargar .mp4» y «Descargar para DaVinci» (zip) con la resolución y los cuadros de Lucas | El MP4 y el zip; Lucas lo abre |
| **B6 cierre** | `estimated_seconds.calabaza_video` con lo medido, `CLAUDE.md`, `config/calabaza/README.md`, E2E de la pestaña | `make test`, `make lint`, `make dev-status` |

Cada corte cierra con sus tests (los de §8), dev reflejándolo y la URL para mirar (Spec-540 §2.5).

### Riesgos

| Riesgo | Qué hacemos |
|---|---|
| **Una oración por segmento suena cortada** (pausas raras entre oraciones) | S1 lo escucha. Plan B: segmentos de 2–3 oraciones y los tiempos por oración con la energía del audio (`tramos` de la 810) |
| **La misma oración no da el mismo audio** (la GPU no es del todo determinística) | Se compara por hash del texto y no del audio: si la oración no cambió, se reusa **el WAV guardado**, no se vuelve a pedir |
| **LTX no mueve la boca con el susurro** | S1 lo prueba primero. Plan B: más volumen solo en la pista que recibe LTX (la del MP4 sigue siendo la original) |
| **DaVinci gratis importa el FCPXML a medias** (zooms, pistas de audio, títulos) | S2 con Lucas, con su versión; lo que no llegue editable, va horneado en el clip |
| **La GPU compartida** (miniaturas de Yael, `audiogen`) | La espera de GPU de la 790; la voz va antes y libera; LTX nunca corre con una miniatura en curso |
| **`audiogen` en prod** (desde el contenedor, `host.docker.internal`) | B2 lo prueba en dev, que también corre en contenedor |
| **El banco vacío** hasta que los chicos compartan | S2 y S3 con FX CC0 de prueba (anotados como tales, no van al banco) |

### Necesito tu OK para

1. **Este PLAN.**
2. **Bajar `opentimelineio` y su adaptador de FCPXML solo para el spike S2** (con `uv run --with`, sin sumarlo al proyecto). La dependencia del proyecto se decide después de S2.
3. **Bajar 3 o 4 FX de prueba CC0 de Freesound o Pixabay** para S2 y S3. No entran al banco.

---

## Resultados de los spikes

### S1 la voz (2026-11-30) — PASA
Con el intro y el outro de «El monte prohibido» (dev), `[voice=calabaza]` en `audiogen` dev (:8050). Script: `scripts/research/830/s1_voz.py`; informe en `salidas/s1/informe.json`.
- **`audiogen` ya corta en oraciones** (pysbd, `TextSegmenter`) y deja un WAV por oración en `segments/`: mandar una oración por línea o todo el texto en un bloque da **los mismos segmentos y el mismo audio**. No hace falta preparar nada; «Les presento... El monte prohibido.» sale en dos segmentos (corta en el «...» seguido de mayúscula).
- **Los tiempos de cada oración son exactos:** el master es la suma de los segmentos con **0,3 s** entre cada uno (`punctuation_pause_ms` de `qwen3_clon`). Intro: 5 segmentos, 25,76 s + 4 × 0,3 = **26,96 s**; outro: 8 segmentos, **48,82 s**. Más cortos que lo estimado (~40 y ~70 s).
- **La misma oración da el mismo audio:** 7 de 13 segmentos idénticos bit a bit entre dos corridas; los otros 6 (los cortos) con el mismo largo, correlación 1,0 y una diferencia máxima de ~200/32 768 (−44 dB, inaudible: el redondeo de la GPU). Igual se reusa **el WAV guardado** por hash del texto (riesgo del PLAN).
- **Tiempo:** ~40 s el intro y ~72 s el outro, con el modelo ya cargado (el primero, ~60 s, lo carga).
- **Para B2:** el sitio no ve la carpeta de `audiogen` (otro proyecto, otro contenedor): `GET /jobs/{id}/audio` da solo el master. Opciones: pedir los tiempos por segmento a `audiogen` (un endpoint chico allá, en su SDD) o encontrar en el master los silencios de 0,3 s entre oraciones (sin depender de `audiogen`, pero frágil si una oración trae un silencio largo adentro). Se decide en TASKS; la primera es la sólida.

### S1 la boca (2026-11-30) — A MEDIAS, esperando el ojo de los chicos
Primer plano 512² con la receta `ltx` de la 810 (semilla 11, imagen de inicio `810/v3/salidas/cara_inicio_0.png`). Scripts: `s1_boca.py` y `s1_boca_fuerte.py`. Entrega: `/tablero/2026-11-30-calabaza-voz-y-boca`.
- **Con el susurro la boca se mueve mucho menos** que en la toma de la 810 que les gustó (que tenía la voz «eric», más fuerte). Movimiento medio de la boca con voz: 810 = 0,081; S1 = 0,015 (7,4 s) y 0,008 (3,4 s). La cabeza se inclina; la boca casi no acompaña.
- **Plan B, la voz comprimida y fuerte solo para LTX** (`acompressor` 8:1 + −12 LUFS; el MP4 conserva el audio original): 0,009 (semilla 11) y 0,021 (semilla 7). Mejora poco y depende de la semilla.
- **El chequeo de la 810 no sirve para el primer plano:** mide zonas fijas de la pose de cuerpo; con la cabeza que se inclina da falsos «la cabeza cambia» y correlaciones negativas. Para B4 hace falta seguir la boca cuadro a cuadro (`seguir` de la 810) antes de medir.
- **GPU:** 197 s para 7,4 s de audio y ~68 s para 3,4 s (~27 y ~20 s de GPU por segundo de toma, con el modelo cargado en la primera).
- **Si los chicos no ven que habla, opciones (a decidir con ellos):** (1) el prompt pide más la boca y menos la cabeza; (2) más semillas y elegir con el chequeo de la boca; (3) para LTX, la oración dicha con una voz no susurrada de `audiogen` (misma duración no garantizada: descartada salvo que se estire); (4) aceptar menos boca y apoyarse en los cortes, los ojos y los planos de escucha.

### S1 la boca, segunda vuelta (2026-12-03 a 05) — PASA con el nivel intermedio
Intro de «El monte prohibido», cinco tomas (medio, cerca, lado, cerca, medio), LTX 416 × 224 → ×2, semilla 11. Scripts `s1b_*` a `s1i_*`, investigación en `investigacion_lipsync.md`, todo en el tablero de dev (`2026-12-05-calabaza-*`).
- **El desfase:** la voz **0,12 s antes** que el video se ve mejor (prueba A). No hay un retraso fijo medible; la boca se mueve poco.
- **Lo que no sirvió:** otra guía de audio para LTX (casi sin cambio), la fuerza de la imagen 0,5 (poco cambio), la primera pasada a 544 × 288 (la cámara se acerca toda la toma y pierde definición: solo como recurso excepcional), la luz dentro de la boca (se lee cada apertura, pero muy marcada para Yael y Lucas; queda la opción de una luz mucho más tenue).
- **El sampler oficial** (`euler_ancestral_cfg_pp` / `euler_cfg_pp`) abre más la boca; con el prompt «abre grande, asiente, gesticula» **a la familia no le gustó**: abre demasiado y se mueve tanto que se ve el cuello humano.
- **Calma** (cuerpo quieto, boca chica) con el sampler de antes (`euler`): bien en primer plano, pero en el plano medio **la boca no se mueve nada**.
- **Elegido: el nivel intermedio** (usuario, 2026-12-05): cuerpo quieto y calmo, la boca «se abre a medias y se cierra en cada palabra», `euler`. Los prompts dicen lo que hace, en positivo (el «does not nod» se lee como «nod»).
- **El plano de costado es el que falla:** con la semilla 7 se acercó y salió borroso (12-03); con «calma» terminó de espaldas. Con «gira la cara hacia la cámara mientras habla» empieza de costado y termina de frente.
- **El cuello:** la imagen de partida deja un hueco oscuro entre la calabaza y la camisa abierta; cuando la cabeza se mueve, LTX lo rellena con un cuello humano. Moverse menos ayuda; arreglarlo sería retocar la imagen (subir el cuello de la capa), **descartado por ahora** (D11).
- **Tiempos:** ~100–270 s por toma con `euler` (la primera de la tanda carga el modelo); pico 11,5 GB de 12.

### S2 plan, borrador y DaVinci (2026-12-03 a 05) — EN CURSO
- **DaVinci abre nuestro FCPXML** (12-03, DaVinci 21.2.1 gratis en Linux, DNxHR + PCM): se ven y se escuchan las 5 tomas. Escritor propio (FCPXML 1.9, ~40 líneas), sin OpenTimelineIO.
- **Para Lucas (12-05, `s2b_para_lucas.py`):** 1920 × 1080 a 24, la voz `calabaza-grave` **en su propia pista** y las tomas sin audio (D10), tomas en H.264 (Windows lee H.264; en Linux harían falta DNxHR). Zip de 38,5 MB, en el tablero (`2026-12-05-calabaza-intro-para-davinci`, Spec-795 §12). **Espera que Lucas lo abra.**
- **Máquina de escribir y glitch con Python (12-05, `s2c_titulos.py`):** sí alcanza, sin Blender y sin GPU (24 s en total). La cortina: la cripta con un acercamiento lento, «La Calabaza de la Cripta presenta» y el título letra por letra con cursor y ritmo irregular; también sale **con transparencia** (MOV con PNG) para la pista de títulos. El glitch: ~0,4 s con colores separados, franjas corridas y líneas violetas, con el pico en el medio. El borrador entero (cortina → glitch → intro) en el tablero (`2026-12-05-calabaza-titulo-y-glitch`). Falta: que los chicos digan si es su estilo, la fuente de verdad y los FX (el banco está vacío).
- **El plan y el borrador (12-05, `s2d_plan.py`):** con la voz `calabaza-grave` del intro (8 tomas, 31,8 s con la cortina) y del outro (12 tomas, 54,9 s con el cierre). Sin GPU, ~1 min (casi todo la voz del outro en audiogen). En el tablero (`2026-12-05-calabaza-plan-y-borrador`), con la línea de tiempo en una imagen.
  - **Reglas probadas** (después, `config/calabaza/plan.yaml`): una toma por oración; si pasa de **6 s**, se corta en el silencio de adentro más cercano al medio (energía en ventanas de 20 ms, silencio ≥ 0,18 s), y el texto se parte en la puntuación más cercana; la primera en plano medio, **tope de 2 medios**; **de costado** solo con ≥ 2,5 s y uno cada 5 tomas (alternado cada dos, cansaba); el primer plano pesa doble; semilla por episodio.
  - **El texto de cada segmento:** audiogen guarda solo el principio (`text_preview`); el plan lo reconstruye desde el texto original, comparando sin espacios (audiogen escribe «presento ...»). Para B2 conviene que audiogen devuelva el texto entero de cada segmento.
  - **Con 3 fotos se repite el primer plano** (en el outro, 4 seguidos): la regla «sin repetir la misma pose» necesita las poses de la biblioteca (S4).
  - El outro cierra con «La Calabaza de la Cripta» y un fundido a negro (los ojos que se apagan son de S4).
  - Un ffmpeg con `apad` sin fin y `-shortest` da «No space left on device» (falso): el audio lleva `apad=whole_dur` y `-t`.
- **Falta de S2:** que Lucas abra el proyecto y que los chicos opinen del estilo, el reparto y los largos.

### S4 la biblioteca (2026-12-05, `s4_biblioteca.py`) — APROBADA
Sin lo de los chicos (escenario, FX, fuentes): la cripta es la de prueba (`s0v/cripta_11`) y todo se recompone sin GPU cuando llegue la de ellos (pedido del usuario: avanzar con imágenes de prueba).
- **Poses (8 × 2 semillas, ~31 min):** Qwen-Edit desde la figura de la lámina (`config/personajes/prompts/pose.md`), BiRefNet y compuestas en la cripta por el tamaño de la cabeza **medido en la pose sobre fondo gris** (en la cripta las velas también son naranjas y la caja de la cabeza ocupa todo el ancho). Diseño, ropa, cadena y capa se sostienen. Problemas: en «Secreto» y «Pensativo» **el micrófono tapa la boca** (no sirven para el lipsync); en «De costado» A el micrófono cambia de mano. Tablero `2026-12-05-calabaza-poses`.
- **Los ojos que se encienden y se apagan (Python, ~10 s):** el violeta solo dentro de la franja de los ojos de la cabeza (si no, se prenden el cuello y los vivos de la capa); la pose tiene que tener los dos ojos violetas (en «Secreto» uno casi no tiene).
- **Escucha (LTX con silencio, 2 × 4 s, ~3 min):** la boca queda cerrada; loop ida y vuelta de 8 s. De frente casi quieto; de costado gira la cabeza.
- **Detalles (~8 min):** las velas con Z-Image, bien. El micrófono y los auriculares con Qwen-Edit **no salen como detalle** (hace la cabeza entera y otra cripta, más clara): mejor recortarlos de las poses o de las tomas.
- Tablero `2026-12-05-calabaza-ojos-escucha-detalles` (también las 3 criptas de prueba).
- **Elegido en el tablero (2026-12-05, `s4_eleccion.yaml`):** una versión de cada pose (también «Secreto» y «Pensativo» con el micrófono delante de la boca, y «De costado» A con el micrófono en la otra mano), la **cripta 22** (las poses ya están recompuestas en `salidas/s4/elegidas/`; la escucha se rehace con LTX), las velas A, el micrófono B y los auriculares B, y los dos loops de escucha. **Los ojos: «No va» a los dos** («los ojos no son los de las imágenes»): les sumaba un brillo con halo y la cara quedaba al 55 %, y terminaban como anillos violetas. **Segunda vuelta:** se encienden con sus propios píxeles, sin nada encima, y el último cuadro es la imagen tal cual (`2026-12-05-calabaza-ojos-v2`). **Aprobados** («¡Excelentes!»). La escucha, rehecha con la cripta 22 (~5 min de GPU, `2026-12-05-calabaza-escucha-cripta22`). **S4 cerrada.**

### S3 punta a punta (2026-12-05, `s3_punta_a_punta.py`) — ESPERA LA OPINIÓN DE LA FAMILIA Y DE LUCAS
Todo lo aprobado junto con «El monte prohibido»: la voz y el plan de S2d, las poses elegidas de S4 (cripta 22; cada toma arranca de la siguiente pose de su plano, en ronda: nunca la misma dos veces seguidas), dos tomas por tramo (semillas 11 y 23, D13), la boca intermedia con euler, el costado girando a cámara, la voz 0,12 s antes (D7).
- **El intro (34,7 s):** los ojos se encienden → la cortina con el título → el glitch a la toma 1 → 8 tomas. **El outro (52,7 s):** 12 tomas → los ojos se apagan.
- **GPU medida:** 40 tomas en **64 min** (intro 24,4 min, outro 39,2 min): **~26 s de GPU por segundo de toma** (~13 por segundo de voz con una toma; el doble con A y B). La primera toma paga la carga del modelo (~2,5 min). Pico de VRAM 11,5 GB. Para `estimated_seconds`: `video_tomas ≈ 26 × segundos de voz × tomas por tramo + 90`.
- **El armado (sin GPU):** ~1 min cada uno. FCPXML con las A en V1, **las B en V2 con `enabled="0"`** encima de su A (falta saber si DaVinci respeta el apagado), la voz conectada en su pista y, en el intro, el título con transparencia aparte. Zips de 63 y 76 MB, en el tablero (`2026-12-05-calabaza-punta-a-punta`).
- Visto en los cuadros: en un primer plano LTX se acerca mucho a la cara. Lo demás, de una pieza (misma cripta, misma ropa).

- **No gustó (usuario, 2026-12-05):** en varios cortes la boca no se mueve; el costado no tiene sentido; en el intro pasa mucho tiempo, quieto, hasta que habla; el primerísimo primer plano no queda bien. Reglas nuevas D16–D19 (§12).
- **Medido (`s3b_medir_boca.py`, sin GPU; la caja de la cabeza desde la pose sobre gris):** de 40 tomas, **solo 15 tienen la boca que sigue a la voz** (correlación ≥ 0,15); en **5 de los 8 tramos del intro ninguna de las dos** pasa. «Secreto» y «Pensativo» (el micrófono delante de la boca) fallan más. Dos semillas no alcanzan: hace falta medir cada toma y rehacer la que no pasa.

### S3 v2, con D16–D19 (2026-12-05, `s3v2_reglas.py`) — ESPERA LA OPINIÓN DE LA FAMILIA
- Sin costado (pasa a primer plano), sin «Secreto» ni «Pensativo»; los primeros planos salen de las poses de plano medio compuestas más cerca (sin GPU), 5 poses en ronda. Prompt: «The camera stays at the same distance the whole time.»
- **El intro:** el título (0,6 s para leerlo después de la última letra) → el glitch → la Calabaza hablando a los **3,1 s** (S3: ~10 s).
- **Medición por toma** (`s3b_medir_boca.medir` + `escala`, la cabeza que crece: > 1,25 no pasa; en la práctica marca también cuando se corre de lugar, que tampoco va). Hasta 4 semillas (11, 23, 37, 53) hasta tener 2 que pasan; A = la mejor. Si ninguna pasa, primero las que no se corren ni se acercan.
- **Resultado:** 69 tomas, **93 min de GPU**; **17 de 20 tramos** con una toma que pasa (S3: 9). Sin ninguna: intro 2 (la más larga, 5,8 s), intro 3 y outro 11. Tablero `2026-12-05-calabaza-punta-a-punta-v2`.

- **«Muchas tomas sin que mueva la boca» (usuario, después de S3 v2):** la medición daba «pasa» en tomas donde no se ve hablar: mide movimiento en la zona de la boca, que también viene de la cabeza, la mano y el micrófono. No sirve para elegir sola.

### S3c la compuerta del audio (2026-12-05, `s3c_compuerta.py`)
- `AudioTimestepOverride` reescrito (20 líneas, MIT, crédito a Mickmumpitz) en `comfyUI/custom_nodes/narrative_audio_gate/`, sin el paquete (traía `ultralytics` y descargas). Receta `810/workflows/ltx_boca` (nodo 39 entre la LoRA y los guías, `escala_audio` 0,93). Confirmado en `comfy/model_base.process_timestep`: con la máscara del audio en 0, `a_timestep` = 0.
- 5 tramos con la misma semilla que la A de S3 v2 (intro 1, 2, 3; outro 3, 11), lado a lado en el tablero (`2026-12-05-calabaza-compuerta-audio`). Medido: la boca se mueve un poco más (0,012–0,025 → 0,013–0,036) pero la correlación con la voz **baja** en los 5. Lo decide la familia mirando; si no mejora, el plan B (Blender como guía).
- Visto: en «Señala» de primer plano el micrófono también queda cerca de la boca.
- **Veredicto del usuario (2026-12-05): «Mejoraron y son utilizables».** Excepciones: en el outro 3 (plano medio, «Quieto») es mejor la de antes, y en el outro 11 la boca tiene **una línea dibujada** (un defecto de la generación). La medición de la boca **no coincidió** con lo que vieron (decía que empeoraba): queda solo como pista, no para elegir. → D20.

### S3 v3, Lucas elige en el tablero (2026-12-05, `s3v3_lucas_elige.py`) — PASA (2026-12-06: intro y outro armados con las tomas de Lucas)
El puente hasta la §5.2 (propuesta del usuario: «dejar las tomas sueltas y que, cuando Lucas elija, solo reste armar el editable»). Con D16–D18 y D20: dos tomas por tramo con la compuerta; se descarta sola solo la que se corre o se acerca. Cada toma suelta en el tablero (`…-elegi-las-tomas-intro|outro`), 1080p con la voz de su tramo ya 0,12 s antes, una fila por tramo con su texto. Lucas marca «Me gusta» en la que va («No va» en todas = otra toma, `otra <cual> <n>`); `armar` lee las opiniones de esa entrega y arma el zip con las elegidas en V1 (la otra apagada en V2). Las opiniones son anónimas: en esas entradas marca solo Lucas. Lo que se aprenda (si dos alcanzan, qué le falta) entra a la §5.2 antes del PLAN de B.

**Primera vuelta (2026-12-06):** Lucas eligió 17 de 20 tramos con las dos tomas de siempre. Los tres que no (intro 6, outro 6 y 11; las cuatro tomas de cada uno) son **todos de la pose «Divertido»**: su boca es cerrada, una raya negra de punta a punta, y LTX la sigue dibujando aunque hable. Arreglo: «Divertido» sale del plan (`CAMBIO_POSE` → «Bienvenida», boca abierta con dientes); las tomas viejas quedan en el registro marcadas `descartada` y las nuevas usan otras semillas (otro nombre de archivo: los «No va» no se les pegan). **Para la §5.2:** la pose de entrada tiene que tener la boca abierta (dientes separados); una boca tallada como línea no se anima.

## 12. Decisiones de la segunda vuelta (usuario, 2026-12-05)
7. **La voz 0,12 s antes que el video**, aplicado al armar (en el MP4 y en la pista de la voz del FCPXML), nunca dentro de la toma.
8. **La boca en tres niveles**, en `config/calabaza/prompts/` (`boca_menos`, `boca_media`, `boca_mas`): menos = calma; **media = la elegida, por defecto**; más = la de antes, sin asentir ni gesticular. El sampler es `euler`; el nivel es por toma.
9. **Lucas ve cada toma y la rehace** (§5.2): «Otra toma», «Más boca / Menos boca», «Me quedo con esta».
10. **La voz en su propia pista** del FCPXML, las tomas sin audio (§5.1). A probar en el DaVinci de Lucas antes de B5.
11. **El cuello: descartado por ahora** (usuario, 2026-12-05). Queda la imagen actual; moverse menos (D8) es lo que lo disimula.

12. **El plano de costado, solo con «gira hacia la cámara»** (usuario, 2026-12-05): en las tomas habladas de costado, el prompt dice que gira la cara hacia la cámara mientras habla (sin eso falló en 2 de 3 intentos).

13. **Dos tomas por tramo y las elige Lucas** (usuario, 2026-12-05): «Armar el video» genera dos por cada tramo hablado (semillas distintas); en §5.2 Lucas ve las dos y elige con «Me quedo con esta». El chequeo sin IA solo las marca. «Otra toma» y «Más / Menos boca» siguen para cuando ninguna de las dos sirve. El doble de GPU: el intro (~5 tomas) pasa de ~10 a ~20 min.
14. **El proyecto de Lucas: 1920 × 1080 a 24 cuadros, DaVinci Resolve la última versión** (la baja el 2026-12-05; la que probamos en S2 es la 21.2.1). El MP4 y el FCPXML salen así (§5.1). LTX genera a 24 cuadros, así que no hay que convertir.
15. **La voz es `calabaza-grave`, de `audiogen` producción** (API prd :8020). Los spikes usaron `calabaza` (dev :8050): los tiempos y las tomas de las pruebas no se reusan.
16. **Sin plano de costado** (usuario, 2026-12-05, tras S3): no tenía sentido. Reemplaza a D12; la pose «De costado» sale de la biblioteca. Los planos son medio y primer plano.
17. **El intro arranca con el texto y enseguida habla** (usuario, 2026-12-05): la cortina con el título → el glitch → la Calabaza ya hablando. Sin los ojos que se encienden al principio ni tiempo quieto antes de la primera palabra (en S3 pasaban ~7 s).
18. **Sin primerísimo primer plano** (usuario, 2026-12-05): la toma que se acerca hasta la cara no va; la cámara queda a la misma distancia. Se mide y una toma que se acerca no pasa.
19. **Cada toma se mide y la que no mueve la boca con la voz se rehace sola** (S3: solo 15 de 40 pasaban): el chequeo deja de solo marcar (corrige D13 y el principio 5). Si con eso no mejora, el plan B es guiar el movimiento con un muñeco en Blender (pendiente de la prueba, §3.1).
20. **La compuerta del audio abierta, por defecto** (usuario, 2026-12-05, S3c): las tomas habladas usan la receta `ltx_boca` (`AudioTimestepOverride` a 0,93, nodo propio en `custom_nodes/narrative_audio_gate`). Corrige D19: la medición de la boca no decide sola (no coincidió con lo que se ve); lo que sí se descarta solo es la toma que se corre o se acerca. Dos tomas por tramo y elige Lucas (D13). Blender queda para después, si hace falta.

---

## PLAN de construcción (2026-12-06): el sitio, desde la §5.2

Los spikes están cerrados (S1, S2, S3 v3 y S4; falta solo que Lucas abra un zip en su DaVinci, que ya armó desde el tablero). El PLAN B de arriba ordenaba la construcción de afuera hacia adentro (banco → voz → borrador → tomas → montaje). **Se reordena:** primero el camino que hoy hace a mano `s3v3_lucas_elige.py` (voz → plan → tomas → Lucas elige → zip), dentro de «La calabaza». Lo que todavía no tiene material (el banco está vacío: sin FX ni fuentes de los chicos) va después.

### Alcance de este PLAN
**Entra (C0–C5):** la biblioteca aprobada en el sitio, la voz, el plan, las tomas, **la §5.2** y el armado (MP4 + zip para DaVinci, como el de S3 v3).
**Queda para después (otro PLAN, cuando haya material):** B1 el banco con registro y licencias, «Lo que lleva» (FX, fuente, transición), «Ver el borrador» / «Otro reparto», el chip en la tarjeta de «Para el video» (Spec-870).

### La §5.2, simplificada con lo de S3 v3
- **Cada tramo tiene una lista de tomas** (dos al armar). **«Me quedo con esta»** marca una; **«Otra toma»** **suma** una (la siguiente semilla) y no borra nada. Como ninguna se reemplaza, el principio 6 se cumple solo: no hace falta confirmar que se pisa una aprobada. Sí se confirma el gasto de GPU (`ForgeConfirm`, con el tiempo: 2 a 4 min).
- **«Más boca / Menos boca» sale de este corte** (propuesta): Lucas no lo pidió en 20 tramos, los niveles nunca se probaron con la compuerta del audio (D20) y la familia puso un límite a abrir la boca. Los prompts quedan en `config/calabaza/prompts/` (D8) por si vuelve.
- **«Armar para DaVinci»** se habilita cuando cada tramo tiene una elegida; la otra va en V2, apagada (como S3 v3). Hasta entonces dice cuántos tramos faltan.

### El objetivo: lo guía Lucas, de punta a punta (usuario, 2026-12-06)
Ni el usuario ni Claude están en el flujo de un episodio. Lucas hace todo desde «La calabaza»: la voz, las tomas, elegir, pedir otra, armar y descargar. Claude interviene solo para lo que se hace **una vez** (la biblioteca, C0). Por eso:

1. **Todo tramo termina con tomas para elegir.** El job de tomas no deja un tramo vacío: busca dos que no se corran ni se acerquen (hasta 4 semillas) y, si no las encuentra, **muestra igual las mejores** con la nota «se acerca» o «se corre», para que Lucas decida. Si el job se corta (error, recarga, cancelación), lo hecho queda guardado y la pestaña ofrece **«Seguir armando las tomas»**, que hace solo lo que falta. Nunca hay un tramo sin tomas y sin un botón que lo resuelva.
2. **Si no le sirve ninguna, «Otra toma»** en ese tramo, siempre disponible, las veces que quiera. Cada una suma (no se pierde ninguna) y se puede elegir cualquiera.
3. **El final queda en la pestaña.** «Armar para DaVinci» (job sin GPU, ~1 min, con el modal) deja en «La calabaza» **el video para mirar ahí mismo**, **«Descargar .mp4»** y **«Descargar para DaVinci»**. No desaparecen: al volver otro día siguen ahí. Si después elige otra toma o cambia el texto, el armado se marca «desactualizado» y el botón dice «Armar de nuevo»; el de antes se puede seguir descargando hasta entonces.
4. **Cada espera larga con el modal de la IA** (voz, tomas, otra toma, armar), con el tiempo estimado, «esperando la GPU» si Yael está usando la suya, y el resultado en la pestaña al terminar, aunque Lucas haya cerrado la página (es un job, Spec-460).
5. **Los errores le dicen qué hacer a Lucas, no a un programador:** audiogen o ComfyUI apagados → «La compu de los videos no está lista; avisale a tu papá» (lo único que no puede resolver solo; reiniciar ComfyUI pide `sudo`).

### Cortes

| Corte | Qué | Se ve en dev |
|---|---|---|
| **C0 la biblioteca** | Lo aprobado en S4 pasa a `data/banco/calabaza/` (las poses de `elegidas/` sin «Divertido» ni «Costado», la cripta 22, los ojos que se apagan) con un `banco.yaml` mínimo (pieza, de qué se hizo, semilla, aprobada) y un chequeo al arrancar. Montado de solo lectura en los dos compose. La receta `ltx_boca` pasa a `config/calabaza/workflows/` (el `ComfyClient` recibe la carpeta de las recetas). | `make dev-rebuild`; el chequeo da verde |
| **C1 la voz** | `adapters/audiogen/client.py` (contra la API prd :8020 desde el contenedor; falso para tests) y `calabaza/voz.py`: **un pedido por oración** (ver decisión 2), cada WAV guardado por hash del texto, el master armado en Python con 0,3 s entre oraciones. Job `calabaza_video {cual, paso: voz}` y «Escuchar la voz» con la duración real | «La calabaza» con el audio del intro y el outro |
| **C2 el plan** | `config/calabaza/plan.yaml` (las reglas de S2d y D16–D18: una toma por oración, partir > 6 s en el silencio del medio, primera en plano medio, tope de 2 medios, sin costado, poses en ronda sin repetir, solo poses con la boca abierta) y `calabaza/plan.py`, Python puro. El estado en `video_script.data.calabaza.{intro,outro}` (hash del texto, de cada oración, el plan) | La lista de tramos con su texto, plano y pose, sin video todavía |
| **C3 las tomas** | `calabaza/tomas.py`: LTX una por llamada con la receta `ltx_boca`, guía de voz comprimida, hash por toma (audio del tramo + pose + plano + prompt + semilla), descarte solo de la que se corre o se acerca (`escala`), la espera de GPU de la 790 (sacada a un módulo común). Job `calabaza_video {paso: tomas}` (dos por tramo; si se corta, «Seguir armando las tomas» hace solo lo que falta; ningún tramo queda vacío: punto 1 del objetivo) y `{paso: toma, tramo}` (una más). Las tomas en `data/<env>/calabaza/<narrative_id>/{intro,outro}/tomas/` | «Armar las tomas» con el modal de la IA y la cola de GPU |
| **C4 la §5.2** | Debajo, cada tramo: número, plano, la oración, sus tomas con su tramo de voz (ya 0,12 s antes, D7), «Me quedo con esta» y «Otra toma». Cambia el texto → se dice qué tramos quedaron viejos y cuántas tomas se reusan | Lucas elige en `storymaker.test` en vez del tablero |
| **C5 el armado** | `calabaza/montaje.py` y `titulos.py` desde S2c/S3 (la cortina con el título letra por letra y el glitch en el intro, los ojos que se apagan en el outro, 1920 × 1080 a 24, la voz en su pista, la elegida en V1 y la otra apagada en V2, FCPXML 1.9 propio). Job `{paso: armar}` (sin GPU, ~1 min). El video para mirar en la pestaña, «Descargar .mp4» y «Descargar para DaVinci», que quedan hasta el próximo armado (y «desactualizado» si cambió una elección o el texto) | Los dos archivos; Lucas los abre |
| **C6 cierre** | `estimated_seconds` (`calabaza_voz`, `calabaza_tomas` ≈ 26 s × segundos de voz × 2 + 90, `calabaza_armar`), `config/calabaza/README.md`, `CLAUDE.md`, E2E de la pestaña con `FakeComfy` y audiogen falso | `make test`, `make lint`, `make dev-status` |

Cada corte cierra con sus tests (§8, sin «Más/Menos boca»), dev reflejándolo y la URL exacta para mirar (Spec-540 §2.5).

### Decisiones que tomo (salvo que digas otra cosa)
1. **Sin tabla nueva:** el estado vive en `video_script.data.calabaza` (como dice §6); las tomas, en disco.
2. **La voz, una oración por pedido a `audiogen`.** El sitio no ve la carpeta de `audiogen` y su API devuelve solo el master. Pidiendo cada oración aparte, el WAV de cada una llega por la API, el reuso por hash sale natural y no hay que tocar `audiogen`. Lo que cuesta: un pedido por oración (~13 por episodio); se mide en C1 y, si tarda mucho más que el pedido único (~40 s el intro), se pasa al plan B: un endpoint chico en `audiogen`, en su SDD.
3. **Un job `calabaza_video` con `paso`** (`voz | tomas | toma | armar`), un solo job activo por historia como todos (Spec-460). No corre con una miniatura en curso: la espera de GPU lo resuelve.
4. **Primero en dev** (D3). A prod con `make deploy` cuando Lucas lo apruebe.

### Riesgos

| Riesgo | Qué hacemos |
|---|---|
| `audiogen` prd ocupa la GPU cuando arranca LTX (pico 11,5 GB de 12) | C1 mide cuánta VRAM deja libre después de la voz; la espera de GPU no larga LTX sin lugar. Si `audiogen` no la suelta solo, la voz va en un job aparte y las tomas esperan |
| Un job de tomas largo (~27 min el intro, ~45 el outro) y una recarga de uvicorn en dev lo corta | Las tomas se guardan una por una: al reintentar, se reusan las hechas (hash) |
| Cambia el texto y se corren las poses en ronda | La pose de cada tramo sale del hash de su texto, no del orden: un tramo que no cambió conserva pose y tomas |
| `ComfyUI` reiniciado sin el nodo propio de la compuerta | Chequeo de la receta al arrancar el job (como `cargar_workflow`), con un mensaje claro |

### Necesito tu OK para
1. **Este PLAN** (el reordenamiento y el alcance).
2. **Sacar «Más boca / Menos boca»** de este corte.
3. **Copiar la biblioteca aprobada a `data/banco/calabaza/`** (fuera de git) y montarla en los dos compose.

**OK del usuario al PLAN de construcción (2026-12-06), con «Más/Menos boca» afuera y la biblioteca en `data/banco/calabaza/`. Pidió terminar la generación y la UI hoy; la biblioteca se puede cambiar después con lo que traigan los chicos.**

## TASKS (2026-12-06)

Ajustes al llevarlo al código (sin cambiar el PLAN):
- **El estado en disco, no en `video_script.data`:** `data/<env>/calabaza/<narrative_id>/<intro|outro>/estado.json`, al lado de la voz, las tomas y el armado (el paquete del guion tiene esquema validado y no tiene por qué saber de los videos).
- **Sin numpy** (sería una dependencia nueva): la energía del audio en Python puro y el glitch con PIL.
- **La guía de voz de cada toma sale del WAV de su oración**, no del master: una oración que no cambió da la misma guía aunque se corra de lugar, y la toma se reusa (hash).

| # | Tarea | Corte | Verificación |
|---|---|---|---|
| T0.1 | Copiar la biblioteca a `data/banco/calabaza/` (poses de entrada 832 × 448 sin «Divertido» ni «Costado», la caja de la cabeza de cada una, la cripta 22, los ojos que se apagan) con `banco.yaml`; `settings.banco_dir`; montarlo de solo lectura en los dos compose | C0 | `make dev-rebuild`, el chequeo de la biblioteca |
| T0.2 | `config/calabaza/` (`calabaza.yaml`, prompts, receta `workflows/ltx_boca`); `cargar_workflow` con carpeta; `ComfyClient` sube cualquier archivo y baja la primera salida aunque sea video | C0 | unit de la config y del cliente con `FakeComfy` |
| T0.3 | La espera de GPU de la 790 a un módulo común (`gpu.py`), con la VRAM que pide cada uno | C0 | los tests de miniaturas siguen en verde |
| T1.1 | `adapters/audiogen/client.py` (un pedido por oración, `[voice=calabaza-grave]`) y un falso para tests | C1 | unit |
| T1.2 | `calabaza/audio.py` (WAV: duración, energía, silencio del medio, sin numpy) y `calabaza/voz.py` (oraciones, WAV por hash, master con 0,3 s) | C1 | unit: reusa la oración que no cambió |
| T2.1 | `calabaza/plan.py`: tramos (partir > 6 s en el silencio del medio), plano (primera media, tope de medios) y pose por hash del texto sin repetir la anterior | C2 | unit: topes, sin repetir, determinístico |
| T3.1 | `calabaza/tomas.py`: guía comprimida, LTX una por llamada, hash, escala, vista con su voz; hasta 4 semillas para tener 2 que sirven y, si no, las mejores con su nota; «Otra toma» suma | C3 | integración con `FakeComfy`: ningún tramo vacío, reusa por hash |
| T3.2 | Job `calabaza_video {narrative_id, cual, paso: voz \| tomas \| toma \| armar, tramo}`, etapas (`voz`, `esperando_gpu`, `tomas`, `armando`), tiempo estimado por paso | C3 | integración del job; 409 con otro job |
| T4.1 | API: `GET …/calabaza` (estado de los dos), `PUT …/calabaza/{cual}/tramos/{n}/elegida`, archivos (voz, tomas, mp4, zip) | C4 | integración |
| T4.2 | UI: «El video de la Calabaza» debajo de cada texto en «La calabaza» (`public/js/calabaza-video.js`): voz, tomas por tramo, «Me quedo con esta», «Otra toma», «Seguir armando», armar y descargar, avisos de texto cambiado | C4 | Vitest + recorrido en dev |
| T5.1 | `calabaza/montaje.py`: cortina con el título y glitch (PIL), ojos que se apagan, 1920 × 1080 a 24, FCPXML, LEEME, MP4 y zip | C5 | integración: el MP4 dura lo que la línea de tiempo, el FCPXML apunta a las elegidas |
| T6.1 | `config/calabaza/README.md`, `CLAUDE.md`, `make test`, `make lint`, `make dev-status`; una corrida real en dev con «El monte prohibido» | C6 | todo en verde; URL para Lucas |

### Avance de la construcción (2026-12-06)
- **C0–C5 hechos** (T0.1–T5.1): la biblioteca en `data/banco/calabaza/` (montada en los dos compose), `config/calabaza/`, la espera de GPU común (`gpu.py`), el cliente de audiogen, voz, plan, tomas, armado, el job `calabaza_video` y la pantalla en «La calabaza» (`calabaza-video.js`). Tests: `tests/integration/test_calabaza_api.py` (Lucas de punta a punta, cambiar una frase rehace solo lo suyo, ningún tramo vacío, errores, el MP4 dura lo que la línea de tiempo), `tests/unit/test_calabaza_plan.py`, `frontend/tests/unit/public/calabaza-video.test.ts`.
- **Encontrado al construir:** (1) el contenedor no tenía ffmpeg: se sumó a `Dockerfile` y `Dockerfile.dev`; (2) ComfyUI ve ~10,4 GB libres con el escritorio prendido: la espera de GPU pide 9 500 MB, como las miniaturas; (3) la voz por oración tarda casi lo mismo que el pedido único (intro 62 s contra ~40 s con el modelo dormido; outro 77 contra ~72): queda el plan A, sin tocar audiogen; (4) la banda de generación mostraba el job como si se escribiera el relato: sale de la banda, como el guion y las miniaturas; (5) si ninguna toma sirve y Lucas pide otra, la nueva no tiene que desplazar a las que ya veía: lo que se muestra solo suma.
