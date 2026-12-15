# SPEC-890: Las miniaturas sin niebla y desde dónde se mira

**Fecha:** 2026-12-14
**Tipo:** SDD: spike corto de imagen (ComfyUI y la IA local de las miniaturas) y después cambio en «Miniaturas»
**Estado:** HECHA (2026-12-15): slices 1 a 9; pase a producción pedido por el usuario. La marca de agua queda para otra spec.
**Rama:** `feat/spec-890-miniatura-sin-niebla` (desde `main`)
**Cambia:** Spec-860 (deja de ser «siempre con niebla»: sigue siendo siempre de noche) y los prompts de la 820 y la 840.
**Caso de prueba:** «Los excursionistas (3 relatos de wendigos)» (`c28b2c74-27d9-4e94-8544-a98e764fb50d`, **prod**, tandas 1 y 2). Se copian sus bocetos y su registro a `tmp/890/`; prod no se toca.

## OBJECTIVE

Lo pidió Yael (2026-12-14), por el usuario:
1. **Sacar la niebla:** con los pedidos nuevos, la imagen sale poco detallada y poco nítida.
2. **Que se entienda desde dónde se mira:** en «Los excursionistas» describió y dibujó a la criatura **entrando a la carpa, vista desde adentro**. Las 8 opciones la muestran **afuera**, al lado de una carpa vista desde afuera.

## 1. Qué pasó (medido en las tandas de prod)

**Su pedido:** el lugar, «El interior de una tienda de campaña […]. Es una noche oscura». La acción, «Está entrando por la tienda de campaña. Con una mano dobla la tela de la entrada. La parte del cuerpo que no se ve, apenas se ve como una sombra oscura detrás de la tela». La casilla «Lo dibujé en el lugar donde va» está marcada. El boceto del lugar está dibujado **desde adentro**: las paredes de la carpa enmarcan el cuadro y, por la entrada abierta, se ven los árboles. El boceto del personaje es el cuerpo entero, agachado.

**Dónde se pierde, paso a paso:**

| Paso | Qué hizo | Resultado |
|---|---|---|
| La IA lee los bocetos (`ia_sistema.md`) | `escenario`: «Tent in the center foreground; tent flap in the left foreground; trees outside on the left». `interior: true`, `a_medio_ver: mucho`, la acción bien en inglés | **Lista qué hay y dónde, pero nunca desde dónde se mira.** El arnés no tiene ese concepto: «interior» solo decide dónde va la niebla |
| La pieza del lugar (Qwen + Z-Image con el boceto de guía) | Respetó las líneas pero las leyó como **una carpa vista desde afuera**, con una ventanita y una bolsa de dormir | El punto de vista se pierde acá, y todo lo que sigue parte de esta foto |
| Los 4 prompts de la foto (`ia_foto_*`) | «In the center foreground, a large camping tent is visible. A tall wendigo creature enters through the opening» | La foto pone la carpa adelante y la criatura afuera |
| «Como la dibujaste» (Spec-840 D1) | Pega **la figura entera** donde la dibujó | Con la casilla no se esconde nada. Lo único que esconde parte del cuerpo es el tronco de `A_der`, que no se usa con la casilla |

**La niebla** está en todo el camino: `escenario.md` («low fog close to the ground», además de «heavy film grain, dirty scratched texture»), `fotografiar_escenario.md`, `noche.md` («thick dark grey fog»), `noche_exterior.md`, `una_foto.md`, la guía de la IA (`ia_foto_sistema.md`: «Siempre es de noche y hay niebla»), `ia_sistema.md`, la composición (`iluminar_fondo`: lo claro del fondo pasa a gris niebla) y `poner_niebla` al final (Spec-860 D5).

Las tandas son además muy oscuras: brillo medio 23–28 y p95 50–59. Puede que la falta de nitidez venga también del grano y de la oscuridad; la prueba lo separa.

## 2. Qué cambia

### A. Sin niebla, nítida
| # | Cambio | Dónde |
|---|---|---|
| A1 | Fuera la niebla de todos los prompts; el texto fijo de noche pide «sharp, detailed, crisp focus» | `noche*.md`, `escenario.md`, `fotografiar_escenario.md`, `una_foto.md` |
| A2 | La guía de la IA: siempre de noche, **sin niebla y nítida**. El borde que despega a la figura pasa a ser «luz de borde fría», no «niebla más clara» | `ia_foto_sistema.md`, `ia_foto_tomas_en_su_lugar.md`, `ia_sistema.md` |
| A3 | Si la IA escribe «fog», «mist» o «haze», se reintenta una vez, como con la luz de día (salvo que el lugar de Yael traiga niebla) | `arte.yaml` → `se_dibujan` |
| A4 | Fuera la niebla de Python: `poner_niebla` y la niebla de la composición (`iluminar_fondo`). Queda `despegar` (el anillo apenas más claro), que funciona como luz de borde | `arnes.py`, `imagen.py`, `arte.yaml` |
| A5 | Fuera el grano y la textura sucia de la pieza del lugar | `escenario.md`, `fotografiar_escenario.md` |

### B. Desde dónde se mira
| # | Cambio | Dónde |
|---|---|---|
| B1 | La IA que lee los bocetos devuelve **desde dónde se mira** (`punto_de_vista`, en inglés): desde adentro de algo (una carpa, un auto, una cueva, un cuarto), detrás de algo o desde afuera, con lo que enmarca la vista y lo que se ve del otro lado | `ia_sistema.md`, `textos._Salida`, `ImageTexts` |
| B2 | El código pone el punto de vista **primero** en el prompt de la pieza del lugar y en los 4 de la foto, como hace con el texto de noche (no depende de que la IA lo repita) | `textos.py`, `arnes.py` |
| B3 | «Parecida: otro ángulo» cambia el ángulo **sin cambiar de lado**: si es desde adentro, sigue siendo desde adentro | `ia_foto_tomas_en_su_lugar.md` |

### C. Lo que queda detrás de la tela
Con la casilla marcada y `a_medio_ver: mucho`, la parte del cuerpo que queda del otro lado (de la tela, la pared, el marco) no se pega: se esconde. Python no sabe qué tapa a qué, así que se prueba en el spike S1:
- **C-a:** Qwen recibe la escena compuesta y pone delante lo que tapa (como `fundir_detras` de la 790, T6.7);
- **C-b:** la IA marca con una caja la abertura por donde entra (la entrada de la carpa, la ventana) y Python deja solo la parte de la figura dentro de esa caja, con el resto en sombra.

Se elige con lo que se vea en el tablero.

## 3. Cómo sabemos que está bien

Lo deciden Yael y el usuario mirando, en el tablero de dev, al lado de la tanda de prod. La alarma:
- **Nitidez:** la varianza del laplaciano (detalle de bordes) del JPG final, contra la tanda 2 de prod; tiene que subir.
- **Noche:** brillo medio ≤ 45 (la noche se queda).
- **Punto de vista:** en «Los excursionistas», las 4 se ven desde adentro de la carpa, con la entrada y los árboles afuera.

## 4. Los spikes

- **S0 (A y B), dos tandas reales de «Los excursionistas»** con el arnés de la app, la IA local (`gemma4:12b`) y ComfyUI, sobre la copia en `tmp/890/`:
  - **S0a, solo sin niebla:** los textos de la tanda de prod, fijos; cambian los prompts y Python. Así se ve el efecto de A solo.
  - **S0b, sin niebla y con el punto de vista:** la IA vuelve a leer los bocetos con B1.
  - Unos 15 a 20 minutos de GPU cada una. Al tablero, al lado de la tanda 2 de prod.
- **S1 (C):** C-a y C-b sobre lo que salga mejor de S0. Unos 15 minutos de GPU.

Después del OK: PLAN, TASKS e implementación. Al final, una tanda real en dev de «Los excursionistas» y de una historia de exterior (la conejita de la 860 o «El monte prohibido»), para ver que un exterior sin niebla sigue de noche.

## 5. Testing

- Unitarios: ningún prompt de foto lleva niebla, con IA y sin IA; el punto de vista va primero en el prompt del lugar y en los de la foto; `se_dibujan` atrapa «fog».
- Snapshot `thumbnail_prompts.json` regenerado a propósito.
- Los tests de la niebla de la 860 se van o se invierten.
- `make test`, `make lint` y `make dev-status`.

## 6. Boundaries

- **Siempre:** imágenes solo con modelos locales; prompts en positivo; prod solo se lee.
- **Preguntar antes:** tocar `src/` o `config/` (hasta el OK del spike), prod, modelos nuevos.
- **Nunca:** pisar las tandas de Yael.

---

## 7. Research (2026-12-14): ¿el flujo está forzado?

**La pregunta del usuario:** «¿Por qué nos cuesta tanto la composición, el estilo, la criatura, el escenario y su generación? ¿El flujo no está muy forzado desde el inicio?». Pidió buscar un flujo que ya exista y, si no hay uno, un híbrido con criterio, probado con spikes.

### 7.1 Qué tiene que lograr esta parte (el objetivo)
1. **La composición de Yael:** dónde está cada cosa, desde dónde se mira y qué tapa a qué.
2. **Su criatura:** la forma de su boceto y de su descripción.
3. **Una foto real de noche, nítida.**
4. **El color del canal:** desaturado, con el tono del lugar.

### 7.2 Diagnóstico
El flujo actual tiene unos 12 pasos (pieza del personaje → pieza del lugar → recorte → Python compone con luz y halo → guía de profundidad → foto → recorte → despegar → mate → ojos → niebla → color), y cada uno entró para tapar un error del anterior. **La causa de fondo:** la escena la arma Python pegando piezas, y Python no entiende la escena (qué tapa a qué, desde dónde se mira). Para compensar aparecieron reglas como «a medio ver» y el tronco. Lo que Yael quiso decir se pierde en el camino (§1).

### 7.3 Qué hay afuera (diciembre de 2026)
- **No hay un flujo armado** de «boceto de la escena + personaje de referencia → foto que conserva la composición». Lo que existe son piezas sueltas.
- **Qwen-Image-Edit 2511** (ya instalado, con Lightning) recibe hasta 3 imágenes: la 1 es lo que se transforma y las otras son referencias. La comunidad lo usa para pasar un dibujo o un boceto a foto **conservando la composición** («change picture 1 to realistic photograph…»). También hay LoRAs para eso (Anything2Real, StyleTransfer), con la advertencia de que a fuerza alta oscurecen la imagen. Hay una herramienta de storyboard (boceto + una línea → cuadro limpio que conserva el encuadre y las poses) hecha con un LoRA de Qwen-Edit.
- **FLUX.2 Klein 4B** (Apache 2.0): genera y edita con hasta 4 referencias, entra en 12 GB (~11 GB medido en una 3060) y la pose se le pasa como referencia. No tiene ControlNet. El 9B no se puede usar comercialmente.
- **Z-Image Turbo + ControlNet Union** (lo que ya usamos) conserva la estructura (bordes, profundidad), pero **no conserva la identidad**: para eso las guías recomiendan un modelo de edición o un LoRA.
- Los guías de composición coinciden: **del boceto se toma el punto de vista, la ubicación, la escala, las capas de profundidad y la altura de la cámara**, nunca el trazo. La identidad del personaje va por otro lado (una referencia).

### 7.4 El híbrido propuesto: cada cosa la resuelve quien la entiende
| Qué | Quién | Hoy |
|---|---|---|
| La composición (dónde, desde dónde, qué tapa) | **Sus bocetos juntos en una sola imagen, el «storyboard»** (Python, sin interpretar: la figura donde la dibujó) | La reparte entre piezas, recortes, cajas y el tronco |
| Entender la escena (punto de vista, acción, oclusión) | **Un modelo de edición que ve el storyboard y el texto a la vez** (Qwen-Edit 2511: imagen 1 = el storyboard, imagen 2 = la criatura ya fotografiada) | Nadie: lo suple Python |
| La criatura | La pieza del personaje que ya existe (E11, aprobada) como **referencia** | Se pega recortada |
| La foto real y nítida | Una pasada de Z-Image con ControlNet sobre lo que dio Qwen | Igual, pero sobre una composición pegada |
| El color | Python, como ahora | Igual |

**Se irían:** el recorte y el pegado de la figura, la composición con luz, el halo, despegar, mate, el tronco, la niebla, «a medio ver», las cajas de `ubicar` y `escenario_medido`.

**Por qué no es «el camino simple» de antes:** ahí Qwen recibía los dos bocetos sueltos y tenía que adivinar dónde va la criatura. Acá la composición ya llega fijada en píxeles (el storyboard), y el modelo solo tiene que volverla real.

### 7.5 Spikes (sobre «Los excursionistas» y una historia de exterior ya aprobada por Yael)
| Spike | Qué | Costo |
|---|---|---|
| H1 | Qwen-Edit 2511 + Lightning: imagen 1 = el storyboard, imagen 2 = la criatura; el pedido sale de sus textos | ~2 min de GPU por imagen; nada nuevo |
| H2 | H1 + el LoRA Anything2Real (a 0,6–0,8) | Bajar el LoRA (con OK) |
| H3 | Lo mejor de H1/H2 → Z-Image con ControlNet (profundidad o bordes de esa imagen), con poco cambio, para la textura de foto | ~1 min; nada nuevo |
| H4 | FLUX.2 Klein 4B con las mismas entradas (storyboard + criatura) | Bajar el modelo (~8–16 GB, con OK) |

**Se mide:** la composición (cuánto coinciden los bordes del storyboard con el resultado y dónde queda la figura), la nitidez (varianza del laplaciano) y el brillo de noche. **Deciden Yael y el usuario** en el tablero, al lado de la tanda de prod y de S0.

**Fuentes:** comfy.org (plantillas de Qwen-Image-Edit 2511 con varias referencias), stable-diffusion-art.com (Qwen Image Edit con varias imágenes), huggingface.co/lrzjason/Anything2Real, docs.bfl.ml (FLUX.2), invoke.ai (FLUX.2 Klein: VRAM y referencias), docs.comfy.org (Z-Image Turbo), characterlock.ai (personaje consistente), ainvfx.com (del boceto al storyboard).

### 7.6 ¿Y un flujo de ComfyUI que controle la composición? (pregunta del usuario)
Sí, en ComfyUI hay cuatro maneras de **fijar** la composición en vez de dejarla al prompt:
1. **ControlNet** (líneas, profundidad, segmentación, pose): fija la estructura. Ya lo usamos, pero mal: la guía de la foto final es una **profundidad falsa armada desde nuestra composición pegada**, no las líneas de Yael. Su dibujo solo guía la pieza del lugar.
2. **Condicionamiento por regiones (máscaras):** cada zona del cuadro con su propio pedido («la pared de la carpa por dentro», «la entrada abierta con el bosque afuera», «la cabeza y la mano de la criatura»). Está bien soportado en Flux, es experimental en Qwen-Image y no existe para Z-Image. Donde dos regiones se pisan, gana la última: es una forma de decir qué va delante.
3. **Inpainting por capas:** primero el lugar vacío; después la criatura **solo dentro de la máscara de lo que se ve de ella** (su silueta menos lo que la tapa), con su foto como referencia (Klein o Qwen-Edit). **La oclusión la decide la máscara**, no el modelo ni un tronco inventado.
4. **Armonizar al final:** una pasada suave (o un LoRA de reiluminación de Qwen-Edit) para que la luz y las sombras sean una sola y la figura no se vea pegada. Hoy eso lo emparchan el halo, despegar y mate.

**Las capas ya están en lo que dibuja Yael:** el boceto del lugar es el fondo y el del personaje es la figura. Lo único que falta es **qué tapa a la figura**. En «Los excursionistas» es la tela: lo que queda fuera de la entrada abierta. Se puede sacar del boceto del lugar (la zona de la abertura, por segmentación o con una caja de la IA, como hoy con la ventana).

### 7.7 Los dos caminos a comparar
- **H, el storyboard (§7.4):** un modelo de edición entiende la escena entera de una vez. Es más simple, pero el control queda en el modelo.
- **C, el flujo controlado (§7.6):** capas desde sus bocetos → el lugar con ControlNet de sus líneas y el punto de vista → la criatura con inpainting en la máscara de lo que se ve, con su referencia → armonizar → color. Tiene más pasos, pero cada uno con un control explícito y ninguno de parche.

**Spike C1** (después de H1–H4, sobre «Los excursionistas»): la pieza del lugar con el punto de vista (S0b), la máscara de lo visible = la silueta de su boceto ∩ la abertura, la criatura con inpainting (Klein con la referencia y, aparte, Qwen-Edit con máscara) y una pasada suave para armonizar. Se compara con H y con la tanda de prod.

**Fuentes (§7.6):** github.com/EnragedAntelope/ComfyUI_RegionalConditioning (máscaras por región en Flux y Qwen-Image), nordy.ai/docs/comfyui-editing (insertar un personaje con Kontext; reiluminar con un LoRA de Qwen-Edit), digialps.com (insertar un personaje componiendo primero y rellenando después).

## 8. Resultados de los spikes (2026-12-14, «Los excursionistas»)

Tablero de dev: `2026-12-14-miniatura-la-carpa-desde-adentro`. Scripts en `scripts/research/890/`; salidas en `tmp/890/`.

| Spike | Desde adentro | Tamaño y pose de su dibujo | Nitidez (laplaciano) | Tiempo de GPU por imagen | Notas |
|---|---|---|---|---|---|
| Prod, tanda 2 | No | No | 55–93 | ~3 min (la tanda, 13–20 min) | Con niebla |
| S0a, sin niebla | No | No | — | igual | El lugar sale desde afuera desde la pieza del lugar |
| S0b, sin niebla + «desde adentro» | No | No | — | igual | La IA ya nombra «inner wall of the tent», pero la pieza del lugar sigue desde afuera. **Emparchar no alcanza** |
| H1 Qwen + storyboard | **Sí** | Más chica, en la entrada | 98–107 | ~2,3 min | Aparece **una mano humana** abriendo la tela («one hand pulls back the flap» → la de quien acampa) |
| H2 + Anything2Real | Sí | Igual que H1 | 90–105 | ~2,3 min | No mejora a H1 |
| H3 (H1 → Z-Image) | Sí | Igual | 82–87 | +~1 min | Baja la nitidez: no aporta |
| H4 Klein 4B + storyboard | **Sí** | **Sí, como la dibujó** (a gatas, entrando) | 76–89 | **~50 s** | Más oscura. Su LoRA Anything2Real no cambia nada (posible incompatibilidad de claves) |
| C1 por capas | **Sí** (el lugar vacío ya sale desde adentro) | **Sí** (la máscara manda) | **143–374** | ~5 min | La más nítida. En una semilla, la mano humana; «luz pareja» (Z-Image) la ablanda |

**Lectura:** pasar la composición de Yael **en píxeles** (el storyboard o la máscara) resuelve el punto de vista y la escala, cosa que doce pasos de parches no lograban. Las candidatas son **Klein** (rápida y fiel al dibujo) y **por capas** (la más nítida, con la oclusión en una máscara). La medida automática de «composición» **no sirve** (le da 0,92 a la tanda de prod, que está desde afuera): se decide mirando.

**Próximo, con las opiniones:** corregir el pedido (la mano es de la criatura: «its own clawed hand»), probar por capas con Klein en el paso de la criatura y una segunda historia de exterior, para no romper lo que ya le gustaba a Yael.

### 8.1 Opiniones y C2: por capas con Klein (2026-12-14)

En el tablero, los dos «Me gusta» fueron para **Klein** (H4, las dos semillas). No hubo notas ni «No va». C2 (`scripts/research/890/c2_capas_klein.py`, `c2b_lugar_qwen.py`; tablero `2026-12-14-miniatura-carpa-capas-con-klein`):

| Spike | Desde adentro | Tamaño de su dibujo | Nitidez | GPU por imagen | Notas |
|---|---|---|---|---|---|
| Klein + storyboard, pedido corregido | Sí | Más chica, en la entrada (Klein reinterpreta) | 80–101 | ~30–55 s | **Sin mano de persona** en las dos semillas: «with its own long clawed hand» y «no people and no human hands» |
| Klein: el lugar vacío | Sí | — | 63–65 | ~27 s | Le quedan **las líneas de tinta** del boceto en la carpa |
| Por capas, todo Klein | Sí | **Sí, tal cual** (llena el cuadro, como en el boceto) | 72–103 | ~55 s | Hereda las líneas del lugar |
| Mixta: el lugar de Qwen (C1) + la criatura de Klein | Sí | **Sí, tal cual** | 65–108 | ~2,3 min el lugar + ~27 s | El lugar sale foto; sin mano de persona; en s23 el lugar de Qwen trae un marco raro de fondo |

**Lectura:** la mano se arregla con el pedido. Hay dos lecturas posibles del dibujo: **Klein con el storyboard** lo reinterpreta (la criatura más chica, entrando, que es lo que dice la acción) y **las capas** lo respetan al pie de la letra (el boceto ya la tiene adentro, gigante). Decide Yael. En las capas, el lugar vacío conviene sacarlo de Qwen (o pedirle a Klein «no outlines, no drawing lines»).

### 8.2 C3: la oclusión en píxeles (2026-12-14)

Opinión del usuario sobre C2: siguen ganando las Klein de H4, porque **parte del cuerpo queda detrás de la tela**, que es lo que había escrito Yael. En C2 se ve el cuerpo entero entrando. En H4 la tela lo tapaba de casualidad: el storyboard tenía a la criatura entera encima del lugar, así que la oclusión llegaba solo como texto.

C3 (`c3_tapado.py`, `storyboard.abertura` / `storyboard_tapado`; tablero `2026-12-14-miniatura-carpa-tapada-por-la-tela`):
- La abertura sale del boceto del lugar: la zona oscura grande, sin las líneas finas.
- El **storyboard tapado** pone la criatura entera solo dentro de la abertura y, donde la tapa la tela, la tela oscurecida y desenfocada (su sombra).
- Klein con ese storyboard (~30 s): asoma por la abertura, la tela tapa el resto y en s23 la sombra de los cuernos cae sobre la tela.
- Por capas (sin GPU): el lugar de Qwen y la criatura de Klein, solo en la abertura. Es la más fiel al tamaño del dibujo; la sombra en la tela es tenue.

**Lectura:** la oclusión que describe la autora tiene que llegar dibujada (una máscara), no en el texto. Para el PLAN hay que definir de dónde sale la abertura en otros bocetos: la zona oscura sirve en este, pero no es general. Opciones: que la IA marque «lo que tapa» con una caja (como `ubicar`), o que Yael la pinte.

## 9. La dinámica del juez (desde 2026-12-14, pedido del usuario)

**Por qué su texto no alcanzaba:** la información está completa en lo que escribió Yael («la parte del cuerpo que no se ve, apenas se ve como una sombra oscura detrás de la tela»). Lo que falla es que estos modelos de imagen (cfg 1, codificadores de texto chicos) obedecen a la **imagen de referencia antes que al texto**. Le pasábamos un storyboard con la criatura entera encima del lugar, que contradice su texto, y ganaba la imagen. **Su texto alcanza; lo que falta es que el sistema lo traduzca a la imagen antes de pedir la foto.** Yael no hace nada más.

**Dinámica:** rúbrica fija (sale de sus textos) → prueba → juicio criterio por criterio → **un** ajuste → otra ronda. Reglas:
- Un criterio que ya pasaba no puede volver a fallar: si falla, el ajuste se deshace.
- Sin fallback y sin volver al flujo viejo.
- Sin umbrales a mano para un boceto: lo que no se pueda sacar de sus textos y sus bocetos no vale.

**Rúbrica para «Los excursionistas»** (de «Cómo es», «Qué está haciendo» y sus bocetos):

| # | Criterio | Sale de |
|---|---|---|
| J1 | Visto desde adentro de la carpa | boceto del lugar, «el interior de una tienda» |
| J2 | Entra por la abertura de la entrada | «Está entrando por la tienda» |
| J3 | Se ve la cabeza y parte del cuerpo; **el resto, tapado por la tela, como sombra oscura** | «La parte del cuerpo que no se ve, apenas se ve como una sombra…» |
| J4 | **Una mano** suya dobla la tela de la entrada; ninguna mano humana | «Con una mano, dobla la tela» |
| J5 | Es su wéndigo: cráneo de ciervo, astas retorcidas, pelo negro, costillas, garras | «Cómo es» |
| J6 | Foto nítida, sin niebla y sin líneas de dibujo | pedido de Yael (A) |
| J7 | Lo que tapa lo decide el sistema desde su texto (IA), sin ajustes a mano | §9 |

### 9.1 Rondas

| Ronda | Cambio | J1 | J2 | J3 | J4 | J5 | J6 | J7 | Avance |
|---|---|---|---|---|---|---|---|---|---|
| 0 (C3 Klein tapada, línea de base) | abertura a mano (zona oscura) | ✓ | ✓ | ✓ | ✗ (no hay mano en la tela) | ✓ | ~ (s11 deja trazos) | ✗ | — |
| 1 | lo que tapa lo elige la IA local (gemma) desde su texto + el pedido sin «desde adentro» escrito a mano (**dos cambios juntos: error**) | ✓ | ✓ | ~ (marcó la tela cerrada como piso) | ✗ | ✓ | **✗ retroceso** (nitidez 45/65 con la luz de prod, contra 91/133) | ~ | J7 avanza; J6 retrocede |
| 2 | la lámina de zonas con colores y números grandes | ✓ | ✓ | **✗** (gemma otra vez: la tela = «suelo») | ✗ | ✓ | ✗ | ✗ | **Descartada** |
| 3 | las zonas las elige GPT-5.6 Sol (solo devuelve números: D1 se cumple) | ✓ | ✓ | **✓** («la tela de la entrada doblada», delante) | ✗ | ✓ | ✗ (heredado de 1) | **✓** | **Avance: J3 + J7** |
| 4 | la misma llamada escribe además la frase del lugar desde «Cómo es el lugar» | ✓ | ✓ | **✗** (invirtió las zonas: tapó la cabeza) | **✗** (mano humana) | ~ | ✗ | ✗ | **Descartada**: la respuesta de la IA no es estable |
| 5 | zonas de la 3 fijas + la frase del lugar en el pedido | ✓ | ✓ | ✓ | **✗** (mano humana en s11) | ✓ | ~ (54/74) | ✓ | **Descartada** |

**Lo que aprendió el juez (para la ronda 6):**
- **J6 no era «nitidez»:** midiendo dentro y fuera de la criatura, la diferencia está **afuera**. En las nítidas (H4, ronda 0) se ve **el bosque por la abertura**, como en su boceto, y en las rondas 1–5 la abertura sale **negra**. El criterio real es «se ve lo que ella dibujó afuera (los árboles)».
- **La mano humana tiene una causa en píxeles:** al tapar el cuerpo, a la criatura le queda **un pedazo suelto** (la garra de abajo a la izquierda, separada del resto) y Klein lo lee como la mano de otra persona. Pasa en las rondas donde aparece ese pedazo, no por el texto.
- **J7 necesita estabilidad:** con una pregunta apenas distinta, GPT dio zonas opuestas (rondas 3 y 4). Hace falta preguntar tres veces y votar, o fijar la pregunta.
- **J4 (la mano suya dobla la tela) no se logró en ninguna ronda,** tampoco en las que gustaron: su boceto no trae esa mano. Queda para Yael decidir si es imprescindible.

**Rondas que siguen (un cambio cada una, desde la 3):** 6) sacar los pedazos sueltos de la criatura visible (J4 sin mano humana); 7) que el pedido nombre lo que se ve por la abertura, sacado del boceto (J6); 8) zonas por voto de 3 (J7 estable).

**Opinión del usuario sobre las rondas 1–5 (2026-12-14):** estaban mejor antes. La carpa tiene mucho protagonismo y una forma rara, y los árboles del fondo ya no se perciben. El juez miraba la criatura y no la imagen entera. La causa: la sombra pintada sobre la tela del storyboard (Klein la convierte en parte de la carpa) y un pedido sin «el bosque está afuera». Se suman a la rúbrica:

| # | Criterio |
|---|---|
| J8 | La carpa enmarca la escena y no es protagonista; tiene la forma de su boceto |
| J9 | Por la abertura se ve el bosque, como en H4 |

**La base pasa a ser H4** (lo que gustó): cada ronda cambia una sola cosa contra H4 y se compara de a pares.

| Ronda | Cambio contra H4 | J1 | J3 | J4 | J5 | J6 | J7 | J8 | J9 | Avance |
|---|---|---|---|---|---|---|---|---|---|---|
| 6 | storyboard sin las partes del cuerpo detrás de lo que tapa (zonas de la IA, ronda 3), **sin pintar sombra**; pedido y semillas de H4 | ✓ | ✓ (la tela corta el cuerpo; la «sombra» casi no se ve) | ✗ (como H4) | ✓ | ✓ (72/96 contra 76/89) | ✓ | ✓ | ✓ | **Avance sin retroceso** contra H4 |

Tablero: `2026-12-14-miniatura-carpa-como-la-que-gusto`.
| 7 | + «moonlight… silueta en la tela» en el pedido | ✓ | s11 ✓ (silueta tras la tela) / s23 ✗ | ✗ | ~ (cráneo más oscuro) | s23 ✗ (96 → 73) | ✓ | ✓ | s23 ✗ (**una luna** que no dibujó) | **Descartada** |
| 8 | igual, «dim light from outside» (sin luna) | ✓ | s11 ✓ / s23 ✗ | ✗ | ~ (a contraluz el cráneo pierde fuerza) | s23 ✗ (96 → 71) | ✓ | ✓ | ✓ | **No se adopta**: canje (sombra contra cráneo), lo decide Yael |

Opinión del usuario sobre la ronda 6: «¡bien!» (también «Me gusta» en el tablero). **La ronda 6 es la base.** La sombra a través de la tela por texto es un canje y no se insiste con más redacciones (sería el loop de parches). Tablero: `2026-12-14-miniatura-carpa-sombra-en-la-tela`.

## 10. Pendientes pedidos por el usuario (2026-12-14)

- **Ronda final con las de Yael en dev**, cuando esté todo resuelto: «La conejita», «El monte prohibido» y «El halloween de Peter» (tienen bocetos y tandas en `data/dev/miniaturas/`), comparadas de a pares con lo que salió antes.
- **Bug corregido:** la lista de «Miniaturas» decía «Con miniaturas» en «El último cliente», que tiene la fila (bocetos o descripción cargados) pero ninguna tanda. `SQLThumbnailRepository.story_ids` ahora cuenta solo las que tienen al menos una tanda; lo cuida `test_thumbnail_api.py`. Está en dev; llega a prod con el deploy de esta rama.

**Corrección del usuario:** «¡No hay ninguna sombra en la tela!». En la ronda 8 el juez se equivocó: lo que tomó por silueta era el cuerpo delante de un fondo más claro. **Desde ahora el juez mira ampliada la zona de cada criterio.** Las rondas 7 y 8 pasan a J3-sombra ✗ en las dos semillas.

| 9 | la foto de la ronda 6 + la sombra de lo tapado puesta después, en Python, solo sobre la tela | ✓ | ✗ (ampliado: la tela se oscurece apenas y no se lee como un cuerpo) | ✗ | ✓ | ✓ (71/95) | ✓ | ✓ | ✓ | **Descartada**, no se publica |

**Por qué no sale:** una sombra en la tela solo se ve si la tela está más clara que la sombra, o sea, con luz detrás (afuera). En la ronda 6 la tela es oscura: oscurecerla más no dibuja nada. Con luz desde afuera (rondas 7 y 8), Klein pone al cuerpo delante de la luz y el cráneo queda a contraluz. Lograrlo es **cambiar la luz de la escena** (la tela iluminada desde afuera), no es un ajuste: lo decide Yael.

### 10.1 Prueba de generalidad (2026-12-14): el camino de la ronda 6 en las tres de Yael en dev

`c7_tres.py`, sin ajustes por historia. Los textos de la IA salen de GPT (solo texto): una llamada para desde dónde se ve el lugar y otra para qué tapa. Tablero: `2026-12-14-miniaturas-de-yael-con-el-camino-nuevo`.

| Historia | Composición de su boceto | Lo que tapa, según su texto | Figura | Nítida, sin niebla | Problemas |
|---|---|---|---|---|---|
| La conejita | ✓ (mansión, álamos, camino, calabazas) | — (no tapa nada: ✓) | ✓ | ✓ (131) | **luna** que no dibujó |
| El monte prohibido | ✓ (cortina, cuadro, lámpara, cómoda, cama) | ✓ (la pared tapa las piernas) | ✓ | ✓ (78–81) | luna; en s23 **el cuadro se volvió ventana** y una mancha naranja |
| El halloween de Peter | ~ | **✗**: el lápiz fino no separa zonas (todo es la zona 1), la IA la marcó delante y la figura se borró entera del storyboard | ✗ (chica, o su cara en el árbol) | ✓ (118–136) | además, no tiene la casilla «en su lugar» |

**Lo que no es general (para el PLAN, no para parchar):**
1. **Las zonas por línea negra** solo sirven con tinta gruesa. Con lápiz fino hace falta segmentar el boceto con un modelo (p. ej. SAM en ComfyUI, local).
2. **La luna** sale de «moonlight», que la IA escribe en la frase del lugar. La frase tiene que nombrar solo la luz de lo que está dibujado.
3. **Sin «en su lugar»**, dónde va la figura lo decide hoy el lienzo del boceto. Falta la regla.

---

## 11. PLAN (2026-12-14)

### 11.1 El camino nuevo (sale de la ronda 6 y de §10.1)

Una idea manda: **la composición de Yael llega al modelo en píxeles (sus bocetos), y lo que ella escribe se traduce a píxeles antes de la foto.** Después de la foto, Python solo pone el color.

```
sus textos + sus 2 bocetos
  │
  ├─ IA (solo texto, D1): personaje y acción en inglés (como hoy)
  │                       + lugar: desde dónde se mira y la luz, solo con lo que dibujó (sin luna si no está)
  │                       + lo que tapa: qué cosas del lugar quedan delante de la figura, según «Qué está haciendo»
  ├─ la figura de referencia: Qwen → Z-Image → recorte (los workflows de hoy, se reusa por hash)
  ├─ lo que tapa, en píxeles: SAM sobre el boceto del lugar (§11.3, P1)
  ├─ el storyboard (Python, sin pintar nada): sus dos bocetos juntos, sin las partes de la figura que quedan tapadas
  │     · con la casilla: la figura donde la dibujó
  │     · sin la casilla: la figura ubicada según las 4 plantillas de su catálogo (§11.3, P3)
  ├─ la foto: FLUX.2 Klein 4B (storyboard + figura), ~30 s cada una
  └─ el color del canal (colorear, con el tono y Halloween como hoy) → JPG
```

- **Las 4 opciones (D2):** con la casilla, 4 semillas de su composición; sin la casilla, una por plantilla.
- **Tiempo:** ~6 min la tanda (la figura ~3, el resto ~3), contra 11–20 de hoy.

### 11.2 Qué se va y qué queda

| Se va (no se usa en el camino nuevo) | Queda |
|---|---|
| La pieza del lugar (Qwen + curva + `foto_controlnet`) | La pieza de la figura (`boceto_a_imagen`, `foto_img2img`, `recortar`) y su reuso por hash |
| `ubicar`, `escenario_medido`, `ventana`, `interior`, `a_medio_ver`, `relacion`, los 4 prompts de foto de la IA (`ia_foto_*`) | `personaje` y `accion` de la IA |
| La composición con luz, el halo, la guía de profundidad, el tronco, `despegar`, `mate`, `controlar_luz` | `colorear` y `recolorear` sin GPU (se guardan la foto sin color y la máscara de la figura visible) |
| `poner_niebla`, `iluminar_fondo` y toda la niebla de los prompts (A) | Los títulos (Spec-850), el visor, la espera de GPU |
| «Parecida: otro ángulo / otra pose» (`reimaginar_escena`) | Las tandas viejas se siguen viendo (sus nombres de plantilla no cambian) |

Lo que se va **se borra** (sin código muerto), junto con sus prompts, su config en `arte.yaml` y sus tests. Los ojos rojos y las manchas naranjas (D14 y D15 de la 840) quedan afuera hasta que Yael marque que hacen falta: en «El monte prohibido» los ojos rojos salieron solos.

### 11.3 Lo que falta probar antes de implementar (con el juez, §9)

Rúbrica fija para las cuatro historias (los excursionistas, la conejita, el monte, Peter): su composición, lo que tapa según su texto, la figura, nítida y sin niebla, **nada que no haya dibujado**, y la imagen entera comparada con lo último que gustó. Juzgado con la imagen ampliada. **Si un detalle no sale en dos rondas, se para y se pregunta.**

| # | Prueba | Cómo | Pasa si |
|---|---|---|---|
| P1 | **Lo que tapa, con lápiz fino** | a) la IA marca con una caja (o puntos) cada cosa que tapa y **SAM ViT-B** (ya instalado, Impact Pack) la recorta en el boceto; b) si no alcanza: Florence-2 + SAM2 por nombre (**modelo nuevo**: se pide OK) | En las cuatro, la máscara cubre lo que tapa (la tela, la pared bajo la ventana, el tronco) y nada más |
| P2 | **El lugar sin cosas que no dibujó** | la frase del lugar nombra la luz sin fuentes que no están en el boceto (ni luna, ni ventanas nuevas) | Sin luna en las cuatro; el cuadro del monte sigue siendo cuadro |
| P3 | **Sin la casilla** (Peter) | la figura escalada y ubicada en el boceto del lugar según las 4 plantillas (la posición que ya usa `componer`) | 4 opciones distintas, la figura del tamaño de la plantilla, el tronco tapando donde lo dice su texto |

### 11.4 Slices (cada uno cierra con tests en verde y dev al día)

1. **Pruebas P1–P3** en `scripts/research/890/`, publicadas en el tablero → OK de Yael.
2. **Config:** workflows `klein_bocetos` (y el de SAM) en `config/miniatura/workflows/`; prompts nuevos (`ia_lugar.md`, `ia_tapa.md`, `foto_klein.md`); `arte.yaml` sin lo que se va. Klein 4B ya está en el host.
3. **`bocetos.py`** (nuevo, Python puro): `silueta` para cualquier papel, `sacar_lo_tapado`, `storyboard` con o sin casilla. Tests unitarios con bocetos sintéticos (papel blanco y gris, tinta y lápiz).
4. **Textos de la IA:** `_Salida` con `lugar` y `tapa`; sin los campos que se van; el snapshot `thumbnail_prompts.json` regenerado a propósito.
5. **El arnés:** el camino nuevo en `Arnes.armar`; borrar lo que se va de `arnes.py`, `imagen.py` y los prompts; `fake_comfy` con los workflows nuevos; `test_thumbnail_api.py` con y sin casilla.
6. **La pantalla:** sin pasos nuevos. Cambian los nombres de las 4 opciones (D2) y el tiempo estimado.
7. **Prueba real en dev** con las cuatro historias desde la pantalla → tablero → OK → `make deploy`. El arreglo de «Con miniaturas» (§10) ya está en esta rama.

### 11.5 Decisiones para el usuario

- **D1, qué IA escribe los textos:** hoy es gemma4 local, que en las rondas 1 y 2 no entendió qué tapa a qué; GPT-5.6 Sol sí (rondas 3 y 6). Recomendado: el rol `miniatura` pasa a GPT-5.6 Sol, que solo escribe texto, así que D1 de la 820 se cumple. Cuesta centavos por tanda.
- **D2, las 4 con la casilla:** 4 semillas de su composición (recomendado: es lo que se probó) o dos de su composición y dos «Parecidas» (no se probó con Klein).
- **D3, modelo nuevo** solo si P1a no alcanza: Florence-2 + SAM2 (~2 GB, local).

### 11.6 Riesgos

- Klein 4B es más oscuro y a veces simplifica un edificio (la mansión de la conejita): lo dirán las pruebas reales.
- SAM sobre un dibujo a lápiz no está probado (P1 lo dice antes de tocar código).
- Que la IA marque bien qué tapa depende de lo que escriba Yael. Si no dice nada, no se tapa nada, como en la conejita.

### 11.7 ¿Falta algún dato de quien arma la miniatura? (pedido del usuario, 2026-12-14)

Criterio (de la memoria «sin pasos nuevos» y de la máxima del pipeline): un dato nuevo solo entra si **previene un error que se vio de verdad** y no se puede sacar de lo que ya escribe o dibuja. Revisé los errores de todas las rondas y de §10.1:

| Error visto | ¿Lo arregla un dato nuevo? | Decisión |
|---|---|---|
| **Una luz que no dibujó:** la luna en las cuatro historias, el cuadro del monte convertido en ventana con luna. La sombra en la tela fue imposible porque nadie dijo de dónde viene la luz (rondas 7–9) | **Sí.** Hoy la luz la inventa la IA. Es una decisión de autora, como el color, y cambia toda la imagen | **Campo nuevo: «¿De dónde viene la luz?»** (D4) |
| Lo que tapa lo escribió en «Cómo es» y no en «Qué está haciendo» (Peter: «semi escondido detrás de un árbol») | No: el dato ya está | **El arnés:** la IA de «lo que tapa» lee los dos textos. La pista de «¿Qué está haciendo?» suma: «si algo la tapa, contá qué y qué parte se ve» |
| Sin la casilla, no se sabe dónde ni de qué tamaño va la figura (Peter) | No hace falta: las 4 plantillas ya dan cerca, medio y lejos, a cada lado | **El arnés:** una opción por plantilla (P3). La pista de la casilla dice que con ella sale más parecido a su dibujo |
| El cuadro del monte se volvió ventana | No: la pista ya pide nombrar lo que se confunde; esta vez no lo nombró | **El arnés:** la frase del lugar nombra lo que la IA ve en el boceto que se puede confundir (cuadro, espejo, ventana) |
| La pista del tono dice «Siempre es de noche y con niebla» | — | Pasa a «Siempre es de noche» (A) |

**«¿De dónde viene la luz?»** (en «3. El escenario», debajo de «Cómo es el lugar»; opciones compactas `opcion-forge`, como el color). Cada opción manda un texto fijo en inglés al pedido de la foto, desde `arte.yaml` → `luces`; nada lo escribe la IA:

| Opción | Ayuda en pantalla | Qué pide |
|---|---|---|
| **Casi a oscuras** (la de siempre) | La noche, sin luz a la vista | luz tenue del ambiente, sin luna ni lámparas a la vista |
| **La luna** | Si querés verla, dibujala | luz de luna fría; la luna solo si está dibujada |
| **Desde atrás** | La figura recortada contra la luz; lo que la tapa deja ver su sombra | contraluz desde detrás de la figura: silueta, y lo tapado como sombra en la tela o la pared |
| **Una luz cerca** | Una vela, un farol, el fuego, una linterna: dibujala donde está | luz cálida de lo que está dibujado; el resto, en sombra |

Las historias viejas, sin el dato, quedan en «Casi a oscuras». La luz se juzga en P2 con las cuatro historias: «Los excursionistas» con «Desde atrás» es la prueba de la sombra en la tela.

**D4:** sumar el campo con estas 4 opciones (recomendado), o dejar la luz como hoy, sin la luna.

### 11.8 Resultados de P1–P3 (2026-12-14)

Tablero: `2026-12-14-miniaturas-pruebas-luz-y-sin-casilla`. Scripts: `p1_tapa.py`, `p2_luz.py`, `p3_sin_casilla.py`.

| Prueba | Ronda | Resultado |
|---|---|---|
| P1 lo que tapa | 1: caja de la IA + SAM ViT-B | Peter ✓ (el tronco a lápiz, exacto); conejita ✓ (nada); monte ~ (solo el borde de la ventana); excursionistas ✗ (la caja abarca la abertura) |
| | 2: punto de la IA + SAM | excursionistas ✓ (la tela, exacta); **Peter ✗** (el punto cayó en una línea y recortó la línea); monte igual |
| | — | **Dos rondas: se para.** Hace falta caja y punto a la vez, o el nombre de la cosa: el nodo nativo `SAM3_Detect` acepta texto, cajas y puntos. Falta el modelo SAM 3 (**D3**) |
| P2 la luz | 1 | **Sin luna en ninguna** ✓. El cuadro del monte sigue siendo cuadro ✓. Conejita con «Una luz cerca»: calabazas y velas encendidas ✓. Excursionistas con «Desde atrás»: la criatura a contraluz, **sin sombra en la tela** ✗ (no se insiste: es la tercera forma probada) |
| | hallazgo | Las manchas naranjas y azules del monte las pone **`colorear`** (corta los acentos cálidos en parches sobre la luz suave de la lámpara); la foto de Klein está bien. Va al slice del color |
| P3 sin la casilla | 1 | ✓ Las 4 plantillas dan 4 opciones distintas, del tamaño de cada plantilla, con el tronco tapando donde lo dice su texto |

**P1, ronda 3 (D3 aprobado: SAM 3.1 fp16, 1,7 GB, nodo nativo `SAM3_Detect` con texto, caja y punto):** SAM 3 recorta bien los dibujos, también a lápiz (en Peter, el tronco exacto; nombrado por texto marca además otros troncos, que no tocan a la figura). Lo que falla es **la IA al señalar**:

| Historia | La misma pregunta, 3 veces (GPT) | Lectura |
|---|---|---|
| Peter | el tronco, las 3 | estable ✓ |
| La conejita | nada, las 3 | estable ✓ |
| El monte | la pared bajo la ventana 2 de 3; nada 1 de 3 | se arregla votando |
| Los excursionistas | las 3 veces la caja y el punto caen **en la abertura** (lo oscuro), no en la tela | **la IA no ubica bien con coordenadas** en este boceto; en la ronda 3 del juez, con zonas numeradas, eligió bien la tela |

**Tres rondas en P1: se para y se pregunta.** Propuesta (junta lo que funcionó en cada prueba): 1) la IA **nombra** las cosas del lugar (lo hace estable); 2) SAM 3 las recorta por su nombre, una máscara por cosa; 3) se pintan numeradas y la IA **elige los números** de las que tapan (como en la ronda 3 del juez, que acertó); 4) tres veces y gana la mayoría.

**P1, ronda 4 (OK del usuario a la propuesta):** `p1_r4.py`. La IA nombra las cosas del lugar; SAM 3 (`sam3_texto`) las recorta por su nombre; se pintan numeradas y la IA elige las que tapan, tres veces, y gana la mayoría. Tablero: `2026-12-15-miniaturas-lo-que-tapa-con-sam3`.

| Historia | Votos | Juicio (ampliado) |
|---|---|---|
| Peter | el tronco del medio, 3 de 3 | ✓ exacto; la criatura asoma detrás del tronco |
| La conejita | nada, 3 de 3 | ✓ |
| El monte | nada 2 de 3 | ✓ (su texto: las garras cuelgan sobre la pared, se ven; las piernas no están dibujadas) |
| Los excursionistas | las dos paredes de la carpa, 2 de 3 | ~ tapan el lomo y los costados; SAM junta la entrada abierta con el paño cerrado, así que el paño no se puede elegir |

**P1 queda resuelta para el PLAN** con este camino. Con «Casi a oscuras», la primera frase («the only light… no light source in view») dejaba negra la abertura de la carpa; una ronda con «a faint cold glow from the night sky… enough to see what is outside» la devuelve (se ve el bosque) sin cambiar las otras tres. Lo que queda abierto, para la implementación: **el paso de color (`colorear`) hace manchas sobre la luz suave de una lámpara** (el monte).

---

## 12. TASKS (2026-12-15)

Cada slice cierra con `make test` y `make lint` en verde y dev al día (`make dev-status`). **No editar `src/` ni `config/*.yaml` con un job de miniatura corriendo en dev** (la recarga lo corta). Los modelos ya están en el ComfyUI del host, que usan dev y prod: Klein 4B, su VAE y su codificador, y SAM 3.1.

### Slice 1 — Config: workflows, prompts y luces
- **T1.1** `config/miniatura/workflows/klein_bocetos/` (de `scripts/research/890/workflows/klein_ref`, sin el LoRA): `storyboard`, `figura`, `prompt`, `semilla`; `README.md` con los modelos.
- **T1.2** `config/miniatura/workflows/sam3_texto/` (de la ronda 4 de P1): `boceto`, `texto`, `umbral`.
- **T1.3** Prompts nuevos en `config/miniatura/prompts/`: `ia_lugar.md` (desde dónde se ve, solo lo dibujado, nombra lo que se confunde, sin luz ni niebla), `ia_nombrar.md`, `ia_elegir_tapa.md` (lee «Cómo es» **y** «Qué está haciendo»), `foto_klein.md` (el pedido de la foto, con `{lugar}`, `{luz}`, `{accion}`, `{personaje}`).
- **T1.4** `arte.yaml` → `luces` (D4): `oscuro` (la de la ronda 4, con el cielo que deja ver afuera), `luna`, `atras`, `cerca`, cada una con `nombre`, `ayuda` y `pedido`. `votos: 3`. `arte.py` lo valida.
- *Hecho cuando:* `cargar_workflow` carga los dos workflows nuevos; `test_miniatura_arte` (o el que corresponda) valida `luces`.

### Slice 2 — `bocetos.py`: los dibujos de la autora, antes de la foto (Python puro)
- **T2.1** `silueta(boceto, tam)` para cualquier papel (el color del borde), con trazo cerrado o abierto (de `storyboard.silueta_general`).
- **T2.2** `ubicar_sin_casilla(boceto, plantilla, arte)`: la figura recortada por su silueta y ubicada con `ubicar` y `figura_recortada` de hoy (P3).
- **T2.3** `storyboard(boceto_figura, boceto_lugar, delante, en_su_lugar, plantilla)` → (imagen, máscara visible): los dos bocetos juntos, **sin** las partes de la figura que tapa `delante`, sin pintar nada.
- **T2.4** `lamina_numerada(boceto_lugar, mascaras, silueta)` para que la IA elija, y `mayoria(votos)`.
- *Tests* (`tests/unit/test_miniatura_bocetos.py`, bocetos sintéticos): papel blanco y gris; tinta y lápiz con un hueco en el trazo; lo tapado sale del storyboard y lo demás queda igual; las 4 plantillas dan 4 posiciones; mayoría con 2 de 3, 1 de 3 y vacía.

### Slice 3 — Dominio y API
- **T3.1** `ThumbnailInput.light` (`oscuro` | `luna` | `atras` | `cerca`, por defecto `oscuro`; un valor que ya no existe cae a `oscuro`). `PUT …/thumbnail` lo acepta y lo valida (422 si no está en `luces`).
- **T3.2** `ImageTexts`: suma `lugar`, `cosas` (los nombres) y `tapan` (los elegidos); salen `escenario`, `relacion`, `a_medio_ver`, `medido`, `interior`, `ventana`, `fotos`, `fotos_hash`. Las miniaturas viejas se leen igual (Pydantic ignora lo que sobra).
- **T3.3** Cambiar la luz rehace la foto (entra en el hash de la tanda), pero no la figura ni los textos de la IA.
- *Tests:* `test_thumbnail_api.py` guarda y lee `light`; 422 con una luz inválida; una miniatura vieja (JSON con los campos que se van) se lee bien.

### Slice 4 — Los textos de la IA (D1)
- **T4.1** El rol `miniatura` pasa a GPT-5.6 Sol en `openai-sol` (como `consultor`, sin razonar, JSON). El resto de los perfiles queda como está. Se va `liberar_llm` del camino si el rol ya no es Ollama (la función queda: decide sola).
- **T4.2** `textos.py`: `separar` devuelve `personaje` y `accion` (como hoy) y `lugar` (con `ia_lugar.md`). Se van `ubicar`, `escenario_medido`, `ventana_de`, `posicion`, `prompts_de_foto`, `sistema_de_fotos`, `de_noche`, `reimaginar_fijo`, `foto_fija` y `se_dibujan`.
- **T4.3** `lo_que_tapa(llm, comfy, ...)`: nombrar → SAM 3 por cada nombre → lámina numerada → elegir × `votos` → máscara. Se guarda en la carpeta de la historia y se reusa mientras no cambien los bocetos ni los textos.
- **T4.4** Snapshot `thumbnail_prompts.json` regenerado a propósito; `test_miniatura_textos.py` reescrito: el lugar sin luz ni niebla, la elección con 2 de 3 votos, «Cómo es» y «Qué está haciendo» en la elección.

### Slice 5 — El arnés: el camino nuevo y lo que se va
- **T5.1** `Arnes.armar`: textos → espera de GPU → la figura (como hoy, por hash) → lo que tapa → 4 × (storyboard → `klein_bocetos` → color) → tanda. Con la casilla, 4 semillas (D2: `Como la dibujaste 1–4`); sin la casilla, una por plantilla.
- **T5.2** Se guardan la foto sin color y la máscara visible por opción: `recolorear` sigue sin GPU.
- **T5.3** Se borra lo que se va (§11.2): `escenario`, `_componer_en_su_lugar`, `prompt_de_parecida`, `_reimaginar`, `fotos`; de `imagen.py` la composición con luz, el halo, la profundidad, el tronco, `despegar`, `mate`, `controlar_luz`, `poner_niebla`, la niebla de ventana, `iluminar_fondo`, los ojos rojos y las manchas (D14 y D15 de la 840); los workflows `foto_controlnet` y `reimaginar_escena`; los prompts viejos; su config en `arte.yaml` y `arte.py`; sus tests. Lo confirma `rg` sin referencias.
- **T5.4** `fake_comfy.py` responde a `klein_bocetos` y `sam3_texto`. `test_thumbnail_api.py`: tanda con casilla (4 semillas) y sin casilla (4 plantillas), lo tapado fuera del storyboard, recolorear sin GPU, la lista «Con miniaturas».
- **T5.5** `estimated_seconds.thumbnail_build` de los perfiles: ~360 s.

### Slice 6 — El color sin manchas
- **T6.1** `acentos` con una máscara graduada (cuánto naranja y cuánto brillo, no un umbral) y más suave: la luz de una lámpara deja de cortarse en parches (el monte, §11.8).
- *Test:* un degradé cálido sintético sale sin bordes duros (la diferencia entre píxeles vecinos queda acotada); Halloween y blanco y negro, como antes.

### Slice 7 — La pantalla (sin pasos nuevos)
- **T7.1** «¿De dónde viene la luz?» en «3. El escenario», debajo de «Cómo es el lugar»: 4 opciones compactas `opcion-forge`, con el nombre y la ayuda de `arte.yaml` (vía la API).
- **T7.2** Pistas: «¿Qué está haciendo?» suma «si algo la tapa, contá qué y qué parte se ve»; la casilla dice que con ella sale más parecido a su dibujo; el tono dice «Siempre es de noche» (sin niebla).
- **T7.3** Los nombres de las 4 opciones salen de la tanda (tandas viejas, con sus nombres de antes).
- *Tests:* Vitest de la vista (las 4 luces, la elegida marcada, autoguardado), `gramatica-visual`, `sin-jerga`, `no-hardcoded-colors`.

### Slice 8 — Prueba real, documentación y deploy
- **T8.1** En dev, desde la pantalla: la conejita, el monte y Peter (están en dev) y los excursionistas (se copian **a dev** sus bocetos y textos desde prod, solo lectura). Una tanda de cada una → tablero, al lado de lo que salió antes → OK de Yael.
- **T8.2** CLAUDE.md (la sección de miniaturas, en corto: el camino nuevo, la luz, lo que tapa), §8 de esta spec con los resultados y el estado CERRADA.
- **T8.3** Commit en la rama, PR, `make deploy-check` y `make deploy` (con tu OK en cada paso).

**Orden:** 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8. Los slices 2 y 6 son independientes y pueden ir antes si conviene.

### 12.1 Avance (2026-12-15)

Slices 1 a 7 hechos: `make test` (1 433) y Vitest (559) en verde, lint limpio, dev al día. Notas:
- T3.2: los campos viejos de `ImageTexts` salieron en el slice 5, junto con el código que los usaba.
- T6.1 se juzgó con zoom en las cuatro historias: la pared del monte ya no queda en parches y se conservan los ojos rojos, los amarillos de Peter, la calabaza de la conejita y la pantalla de la lámpara. Lo que decide es la saturación: un acento cuenta si es muy saturado (calabaza, ojos) o muy brillante (la lámpara); la pared iluminada no es ninguna de las dos cosas.
- La etapa «escenario» del modal ahora dice «Mirando qué tapa al personaje en tu boceto del lugar…».
- `config/miniatura/referencias/` se fue con los prompts de la IA que la usaban.

**Pregunta abierta (el usuario, 2026-12-15): la marca de la Calabaza de la Cripta.** El arnés no tiene hoy un sello del canal. Tiene la noche, el color por lugar, las plantillas sacadas de las miniaturas de Yael y el texto (Spec-850). Va en una spec aparte, después de cerrar esta.

---

## 13. SPECIFY (agregado, 2026-12-15): la marca de agua y una con poca niebla

Lo pidió el usuario: «una marca de agua con el logo, y que las imágenes sean como las venimos haciendo pero sume una con poca niebla».

### 13.1 La marca de agua con el logo
- El logo del canal (La Calabaza de la Cripta) va chico y semitransparente en una esquina de **todas** las imágenes que se entregan: las opciones limpias y las copias con texto.
- Es una capa final, como el texto (Spec-850): se pone después del color, se guarda aparte y no toca la foto. Recolorear, cambiar el texto o la luz la vuelve a poner. No va contra la regla de no retocar la foto con Python: esa regla es para no corregir lo que salió mal; esto es un sello encima, como el título.
- La esquina no tapa la cara, los ojos ni el texto. Se reusa el cálculo que ya tiene el título (`tapa_cara`, `tapa_figura`) y se prueba en orden: abajo a la derecha, abajo a la izquierda, arriba a la derecha.
- No va en la esquina de la duración de YouTube (abajo a la derecha, `titulo.duracion`): ahí lo tapa el reproductor. La primera esquina es entonces abajo a la izquierda.
- En `arte.yaml` → `marca`: el archivo, el tamaño (fracción del alto), la opacidad, el margen y las esquinas en orden.
- **Hace falta:** el logo en PNG con fondo transparente. Va en `config/miniatura/marca/`; es un archivo del canal, no de la familia. **D5 (usuario, 2026-12-15):** el logo queda para más adelante; la marca de agua sale de esta spec.

### 13.2 Una más, con poca niebla
- A las 4 de siempre se suma **una quinta**: la primera opción (la misma composición y la misma semilla) con un poco de niebla baja. Así se comparan lado a lado y se ve si la niebla ayuda.
- **La niebla la hace el modelo, en la foto:** el pedido de Klein suma una frase fija («a thin low mist near the ground, the figure and the background stay sharp»). No vuelve la niebla que se ponía con Python después de la foto (`poner_niebla`), la que Yael pidió sacar porque restaba nitidez.
- En pantalla: «Las 5 miniaturas», y la quinta se llama «La 1, con un poco de niebla». Tarda ~30 s más.
- **D6 (usuario, 2026-12-15):** la quinta sale **siempre**, sin casilla.
- Antes de implementarla: una prueba con el juez en las cuatro historias. Pasa si hay poca niebla, la figura sigue nítida y la composición es la misma que la de la opción 1.

Orden propuesto: primero cerrar la prueba real (slice 8) con lo que ya está. Después la prueba de la niebla y, con D5 y D6 resueltas, los dos agregados como slices 9 y 10, antes del deploy.

### 12.2 Slice 8: la prueba real (2026-12-15)

Las cuatro historias se armaron en dev por la API, como el botón «Armar las 4», con la luz por defecto. «Los excursionistas» se trajo de una copia de la base de prod (export → import en dev, y sus bocetos y textos por la API); prod no se tocó. Tablero: `2026-12-15-miniaturas-la-prueba-real`.

| Historia | Tiempo | Lo que tapa | Juicio (ampliado) |
|---|---|---|---|
| Los excursionistas | 350 s | el borde de la entrada («tent flap») | ✓ vista desde adentro, la mano abre la tela, sin niebla; ✗ la 4 trae una luz como de luna; ~ el lomo no queda como sombra detrás del paño (SAM junta el paño con la abertura, como en P1) |
| La conejita | 340 s | nada | ✓ las 4, calabaza naranja |
| El monte | 362 s | nada | ✓ ojos rojos, lámpara sin manchas |
| Peter (sin casilla) | 334 s | el tronco del medio | ✓ 4 ubicaciones distintas, asoma detrás del tronco; ✗ el primer plano trae una luz como de luna |

- **El tiempo:** ~6 min, no ~4 como se estimó. La primera tanda con el camino nuevo rehace la figura, porque cambió su texto, y SAM corre por cada cosa nombrada (hasta 10). `estimated_seconds.thumbnail_build` pasa a 360; con historial manda la mediana.
- **Lo que falla:** una luz como de luna en 2 de 16 imágenes, aunque «Casi a oscuras» dice «no moon». Queda para la prueba de la §13.2: es el mismo pedido de Klein.

### 13.3 Las pruebas (2026-12-15, `scripts/research/890/p4_luna_y_niebla.py`)

Mismos bocetos, figura y semilla que la prueba real (§12.2); cambia una sola frase del pedido. Tablero: `2026-12-15-miniaturas-poca-niebla-y-luna`.

| Ronda | Cambio | Juicio |
|---|---|---|
| luna 1 (16) | la luz en positivo: «dim, even, cold ambient light… the sky is a plain dark blue and every lamp is switched off» | ✓ sin luna en Peter; ✗ 15 de 16 pierden nitidez (casi todas entre 6 y 25 %), el pelo del wendigo queda liso |
| luna 2 (16) | la frase de siempre sin «there is no moon and no lamp in view» | ✓ nitidez igual o mejor; ✗ la luna sigue en Peter y aparece un punto de luz en la conejita 1 |
| niebla (4) | la opción 1 + «a little thin mist lies low over the ground…» | ✓ poca, baja y atrás; nitidez igual o mejor en las 4; misma composición |

- **La luna: dos rondas, se para.** No la trae la negación: la trae «glow from the night sky», la misma frase que da el contraste. El código sigue con la frase de antes. **D7 (usuario, 2026-12-15):** se deja como está; la nitidez manda.
- **Corrección de §12.2:** la luz de la 4 de los excursionistas no es una luna. Es lo que Yael dibujó colgado del parante, que el modelo toma por un farol encendido.
- **Slice 9, hecho:** la quinta opción, siempre (`con_niebla` en `arte.yaml`). La pantalla dice «Armar las miniaturas».

### 13.4 Cierre en dev (2026-12-15)

- Python 1 433, Vitest 559, E2E de miniaturas 7, lint limpio. CLAUDE.md y `config/miniatura/README.md` al día (T8.2).
- Tanda real de 5 de los excursionistas: **140 s** reusando la figura y lo que tapa (la primera, ~350 s).
- Opiniones del tablero sobre la niebla: gustó en los excursionistas, la conejita y el monte; en Peter, no. Sale igual: es una más para elegir.
- Los spikes de las specs 790 a 860 (y algunos de esta) usan funciones que se borraron: quedan como evidencia y ya no corren con el código de hoy.
