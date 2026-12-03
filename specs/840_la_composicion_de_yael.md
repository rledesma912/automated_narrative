# SPEC-840: La composición de Yael («Como la dibujaste» y «Parecida»)

**Fecha:** 2026-12-01
**Tipo:** SDD: spikes de imagen (ComfyUI, modelos locales) y después cambio del flujo de miniaturas
**Estado:** IMPLEMENT (spikes cerrados con el OK de Yael a las cuatro, 2026-12-02)
**Rama:** `feat/spec-840-composicion-de-yael` (desde `development`, se crea al pasar a PLAN)
**Usa:** Spec-790 (flujo de miniaturas, `ComfyClient`, workflows, plantillas, rol `miniatura`, D15, D21, D27) y Spec-820 (una sola foto: composición con la luz, guía de profundidad, `foto_controlnet`, mate y color; D1, D3, D5, D7, D8).
**Caso de prueba:** «El monte prohibido» (`7c1518a2-4091-467a-8837-5b645e00000d`), con los bocetos y las descripciones que cargó Yael en dev. Su tanda 1 (2026-11-30) es la referencia de «cómo sale hoy».

---

## ASSUMPTIONS

1. **Lo pidió Yael a través del usuario (2026-12-01).** Para «El monte prohibido» dibujó la criatura en el primer boceto con sus rasgos y casi en la posición exacta en la que va, pensando en que, al juntarla con el segundo boceto (el escenario), la escena quedara definida: **la criatura entrando por la ventana**. El flujo no lo tuvo en cuenta y no salió lo que ella esperaba. Además quiere poder decir **qué está haciendo** la figura.
2. **Los dos bocetos se piensan juntos:** tienen el mismo tamaño (1280 × 720) y, superpuestos, la figura cae donde ella la quiso. Si Yael lo indica, se respetan **tal cual**: posición, tamaño y encuadre. No se recorta, no se espeja y no se reubica.
3. **«Parecida»** (idea del usuario, 2026-12-01): además de la versión fiel, el sistema toma los elementos (la criatura, lo que hace, el lugar) y los **reinterpreta**. Por ejemplo, otra habitación parecida, otra ventana, otro ángulo, la criatura en otra pose haciendo lo mismo.
4. **Las imágenes las generan solo los modelos locales** (Spec-820 D1). La IA de la nube (rol `miniatura`) solo escribe los prompts. No se bajan modelos nuevos: Qwen-Edit 2511 ya acepta hasta 3 imágenes de referencia (`TextEncodeQwenImageEditPlus`: `image1..image3`). Hoy usamos una sola.
5. **Sin pasos nuevos en la UI:** una casilla y un campo dentro del formulario de siempre (`/miniaturas/{id}`).
6. **Sin cambio de esquema:** lo nuevo va en `thumbnail.data` (JSON), dentro de `input`.
7. **Sin la casilla, las 4 plantillas siguen como hoy** (790/820, D21). El campo «¿Qué está haciendo?» llega igual a sus prompts (D5).
8. **Evalúan el usuario y Yael.** Las tandas de prueba se cargan en la vista de dev de «El monte prohibido» y se publican en el tablero, al lado de la tanda 1.

## OBJECTIVE

Que cuando Yael dibuja la escena armada en sus dos bocetos, «Armar las 4» le devuelva **su escena**, y además ideas parecidas que no se le habían ocurrido.

**Éxito (lo juzgan el usuario y Yael en la vista; los números son la alarma, no el juez):**
- **Como la dibujaste:** al superponer la salida con sus bocetos, la figura ocupa el mismo lugar y tiene el mismo tamaño. La caja de la figura se aparta de la del boceto en ≤ 5 % del ancho y del alto del cuadro, y el escenario no está espejado.
- **Hace lo que ella dijo:** en las 4 se lee la acción («entrando por la ventana»): la criatura está en la ventana y en contacto con el marco o el alféizar, no parada en el medio del cuarto.
- **Parecida:** la escena es otra (otro ángulo, otra ventana u otra pose) y se reconoce la misma criatura: cuernos, costillas, garras largas, ojos rojos, el líquido negro. Ninguna cabeza de más (chequeo de ojos de la tanda 18).
- **Siguen valiendo los criterios de la 820:** luz (p5 ≤ 10, p95 ≥ 180, figura ≤ 0,5 × anillo), materiales mate, foto y no render, sin título, 1280 × 720.
- **Tiempo:** ≤ ~13 min las 4 (hoy ~11).

## 1. El diagnóstico (2026-12-01)

Con su tanda 1 y los bocetos de dev:

1. **La figura se recorta a su contorno** (`imagen.figura_recortada`): se pierde dónde la había puesto.
2. **La plantilla decide dónde va y de qué tamaño** (`imagen.ubicar`): centro en 0,70 o 0,30 del ancho, 92 % del alto, apoyada en el piso. Por eso en A_der y A_izq quedó parada sobre la cama, en el medio del cuarto.
3. **El escenario se puede espejar** (`espejo_conviene`) si la figura tapa «lo importante». Eso mueve la ventana.
4. **No hay dónde decir qué hace la figura.** La IA de los textos saca la «relación» de lo que escribió en «Cómo es» o «Cómo es el lugar», y además tiene la orden de quitar «lo que hace» del personaje. En su tanda: relación vacía, `a_medio_ver: no`, y ningún prompt de la foto dice «trepando por la ventana».
5. **Lo bueno:** la pieza del personaje (Qwen → Z-Image → BiRefNet) **conserva la posición del boceto**. La caja del boceto es (186, 139)–(521, 703); la de la máscara, llevada a 1280 × 720, es (82, 119)–(514, 731): el mismo arriba y el mismo abajo, más ancha por el pelo. Respetar su composición es sobre todo Python.
6. **Ambigüedad del lugar:** el paisaje con el sol y los cerros está en el marco de la derecha, que es **un cuadro** (D6). La IA lo leyó como «la ventana por la que se ve el monte», pero la criatura entra por la ventana de la izquierda.

## 2. Lo que cambia

### 2.1 La casilla «Lo dibujé donde va en el escenario»

Al lado del boceto del personaje. Se guarda en `input.en_su_lugar` (bool, por defecto `false`). Con la casilla marcada, las 4 opciones son:

| # | Opción | Qué es | Cómo |
|---|---|---|---|
| 1 | **Como la dibujaste** | su composición exacta, fiel | figura en su lugar y su tamaño, sin espejo; la luz de la 820; `foto_controlnet` en modo **respeta** |
| 2 | **Como la dibujaste, más foto** | la misma composición, con la misma posición, tamaño y encuadre | igual que la 1, en modo **reinterpreta**: Z-Image cambia más texturas, luz y materiales, no la ubicación |
| 3 | **Parecida: otro ángulo** | otra ventana u otra vista de un cuarto parecido, haciendo lo mismo | §2.3 |
| 4 | **Parecida: otra pose** | más cerca de la acción y la criatura en otra postura, haciendo lo mismo | §2.3 |

Las opciones 1 y 2 nunca recortan, espejan ni mueven nada: lo único que cambia entre ellas es cuánto se reinterpreta la foto.

### 2.2 El campo «¿Qué está haciendo?»

Texto corto, opcional, en el formulario (`input.figure_action`). Ejemplo: «está entrando por la ventana, agarrado del marco». Llega a:
- **la IA de los textos** (`ia_sistema.md`/`ia_pedido.md`): es la fuente de la `relacion` y de `a_medio_ver`. Medio cuerpo afuera de la ventana cuenta como en parte tapada;
- **la IA de las fotos** (`ia_foto_*.md`): la acción, en inglés y en positivo (D27), en cada prompt («climbing in through the open window, claws gripping the sill»);
- **el pedido de «Parecida»** (§2.3).

Como hoy, cambiar el campo invalida los textos guardados (`texts.input_hash`).

### 2.3 «Parecida»: reimaginar la escena (una tarea, una llamada)

Un workflow nuevo, `reimaginar_escena`: Qwen-Edit 2511 con **dos referencias**:
- `image1`: la pieza del personaje ya hecha (no el boceto), para que conserve los rasgos;
- `image2`: la pieza del escenario ya hecha, para el tipo de cuarto, los muebles y lo que se ve afuera.

El prompt lo escribe la IA (rol `miniatura`) a partir de la criatura, el lugar y «¿Qué está haciendo?», con una variación por opción («otro ángulo», «otra pose»). Después, el mismo camino que una plantilla:

```
reimaginar_escena (Qwen) → recortar (BiRefNet) → la luz de la 820 (niebla, halo, guía de profundidad)
  → foto_controlnet (Z-Image, modo reinterpreta) → controlar luz → despegar → mate → color
```

Sigue siendo una tarea por llamada (Spec-790 D15) y todo local (Spec-820 D1).

## 3. Los spikes

Todo sobre «El monte prohibido», con las piezas que ya están en dev (personaje y escenario se reusan por hash; no se regeneran).

| Spike | Qué | Qué se decide |
|---|---|---|
| **S0** | «Como la dibujaste» solo con Python: la figura en su lugar (anclada a la caja del boceto o a la de la máscara de la pieza), sin espejo, la luz de la 820 → `foto_controlnet` en respeta y en reinterpreta | Con qué caja se ancla. Si la 2 se distingue lo suficiente de la 1 |
| **S1** | La acción en los textos y en los prompts de la foto: el campo nuevo, a mano, sobre S0 | Si la acción se lee (contacto con el marco) sin tocar la composición |
| **S2** | «Parecida»: `reimaginar_escena` con 3 pedidos de variación × 2 semillas, pasados por la luz de la 820 | Si la criatura se mantiene, si se ve foto y no render (E11), y qué 2 variaciones quedan |

Cada spike que dé algo se carga como **tanda en dev** y se publica en el **tablero** junto a la tanda 1, con qué mirar.

## 4. Cómo se mira y cómo se decide

- **Informe** en `scripts/research/840/informe.md`: superposición salida/boceto (la caja de la figura), números de luz, ojos contados, tiempos y VRAM por llamada, costo de los prompts.
- **Deciden el usuario y Yael:** los textos de las variaciones y los parámetros. Después, PLAN/TASKS para el flujo (formulario, `ThumbnailInput`, `textos.py`, `arnes.py`, `imagen.py`, el workflow nuevo y los prompts).

## 5. Commands

```bash
# ComfyUI en el host; los spikes corren en el host con el .env (si no, el perfil es el local)
curl -s localhost:8188/system_stats
set -a; . ./.env; set +a; COMFY_URL=http://localhost:8188 uv run python scripts/research/840/s0_como_la_dibujaste.py
set -a; . ./.env; set +a; COMFY_URL=http://localhost:8188 uv run python scripts/research/840/s1_que_hace.py
set -a; . ./.env; set +a; COMFY_URL=http://localhost:8188 uv run python scripts/research/840/s2_parecida.py --semillas 2
uv run python scripts/research/820/luz.py <carpeta>              # p5, p95, figura/anillo
uv run python scripts/research/840/superponer.py <carpeta>       # caja de la figura contra el boceto
uv run python scripts/research/820/cargar_tanda.py <carpeta>     # carga una tanda en dev (respalda el registro)
uv run python -m src tablero publicar <carpeta>                  # para el usuario y Yael
```

Después de la PLAN: `make test`, `make lint`, `cd frontend && npm test`, `make dev-status`.

## 6. Project Structure

```
scripts/research/840/                 → spikes (s0_…, s1_…, s2_…, superponer.py) e informe.md
scripts/research/840/salidas/         → imágenes (fuera de git)
config/miniatura/workflows/reimaginar_escena/  → el workflow nuevo (al pasar a PLAN, según su README)
config/miniatura/prompts/             → reimaginar_*.md y los cambios a ia_*.md (al pasar a PLAN)
src/application/services/miniatura/   → arnes.py (las 4 según la casilla), imagen.py (ubicar en su lugar), textos.py
frontend/src/views/miniaturas/historia.ejs → la casilla y el campo
data/dev/miniaturas/7c1518a2-…/tanda_N → las tandas de prueba
```

Reusa `scripts/research/790/comun.py`, `scripts/research/820/luz.py` y `cargar_tanda.py`.

## 7. Testing

Los spikes no suman tests al sitio. Al pasar a PLAN:
- `test_thumbnail_api.py` con `fake_comfy.py` y la IA de mentira: con la casilla, las 4 opciones tienen las claves nuevas, no hay espejo y `reimaginar_escena` se llama dos veces; sin la casilla, todo igual que hoy;
- un unitario de `imagen.py`: con la casilla, la caja de la figura en el cuadro coincide con la del boceto (± 5 %);
- el snapshot `thumbnail_prompts.json` actualizado a propósito (la acción en los pedidos);
- `test_prompts_fuera_del_codigo.py` en verde (los textos nuevos en `config/`);
- Vitest/E2E de la página: la casilla y el campo se autoguardan.

## 8. Boundaries

- **Siempre:**
  - respaldar el registro de `thumbnail` antes de cargar una tanda a mano en dev;
  - liberar la VRAM al terminar;
  - prompts en positivo (D27);
  - mirar la imagen entera contra la tanda 1 antes de decir que está bien.
- **Preguntar antes:**
  - bajar un modelo;
  - tocar `src/`, `config/` o prod (hasta el OK que cierra los spikes);
  - cambiar las plantillas de siempre (sin la casilla).
- **Nunca:**
  - generar imágenes con una IA de la nube;
  - correr un spike con un job de miniatura en curso;
  - tocar la tanda 1 de «El monte prohibido» ni la base de prod.

## 9. Success Criteria del spike

- [x] S0 corrida: la caja de la figura dentro de ± 5 % en las opciones 1 y 2, sin espejo; números de luz en el informe (composición 0,8 %, foto 3–4 %).
- [x] S1 corrida: la acción se lee en las 4 sin mover la composición.
- [x] S2 corrida: 3 variaciones × 2 semillas; se reconoce la criatura y no hay cabezas de más («desde afuera» descartada; S2d por el mismo camino).
- [x] Las mejores cargadas en dev (tandas 2–5) y publicadas en el tablero.
- [x] Decisión del usuario y de Yael anotada en el informe y en esta spec (D8–D13).

## 10. Preguntas abiertas

Respondidas por el usuario el 2026-12-01 (pasan a D4–D7). Queda la P4.

- **P4. Los textos en pantalla** (tono coloquial, Spec-580). Las pistas de hoy contradicen lo nuevo: «Contá solo cómo es… no lo que hace» y «Dibujalo solo, sin fondo: después se suma al escenario». Propuesta:

| Dónde | Hoy | Propuesta |
|---|---|---|
| Casilla, debajo del boceto del personaje | — | «Lo dibujé en el lugar donde va en el escenario» · pista: «Marcala si pusiste al personaje en el mismo lugar y del mismo tamaño que en el escenario: lo armamos tal cual» |
| Campo nuevo, debajo de «Cómo es» | — | «¿Qué está haciendo?» · ejemplo: «Está entrando por la ventana, agarrado del marco» |
| Pista de «Cómo es» | «…no lo que hace» | «Contá cómo se ve y qué tiene. Lo que hace va en «¿Qué está haciendo?»» |
| Pista del boceto del personaje | «Dibujalo solo, sin fondo…» | «Dibujalo solo, sin fondo. Si ya sabés dónde va, dibujalo en ese lugar» |
| Pista de «Cómo es el lugar» (D7) | «Contá el lugar vacío…» | «Contá el lugar vacío y nombrá lo que se pueda confundir: un cuadro, una ventana, un espejo» |
| Nombres de las 4 (con la casilla) | las de las plantillas | «Como la dibujaste» · «Como la dibujaste, más foto» · «Parecida: otro ángulo» · «Parecida: otra pose» |

## 11. Decisiones

| # | Decisión | Quién |
|---|---|---|
| D1 | Con la casilla, las opciones fieles respetan **tal cual** la posición, el tamaño y el encuadre de los bocetos: sin recorte, sin espejo y sin reubicar. Lo que varía entre ellas es cuánto se reinterpreta la foto | Usuario, 2026-12-01 |
| D2 | «Parecida»: tomar los elementos (criatura, acción, lugar) y reinterpretarlos en otra escena similar | Usuario, 2026-12-01 |
| D3 | Un campo «¿Qué está haciendo?» dentro del formulario de siempre | Yael, vía el usuario, 2026-12-01 |
| D4 | Con la casilla: **2 fieles + 2 parecidas** (§2.1) | Usuario, 2026-12-01 (P1) |
| D5 | Sin la casilla, «¿Qué está haciendo?» llega igual a los prompts de las plantillas; «Parecida» solo con la casilla | Usuario, 2026-12-01 (P2) |
| D6 | En el boceto de «El monte prohibido», el marco de la derecha es **un cuadro**: la criatura entra por la ventana de la izquierda y por ahí se ve el monte. Para S1/S2 se corrige «Cómo es el lugar» a mano en el spike (sin tocar lo que cargó Yael) | Usuario, 2026-12-01 (P3) |
| D8 | El tono «Gris frío azulado» tiene que **verse azulado**, más acentuado: hoy, después de desaturar, el tinte al 60 % queda casi en blanco y negro (azul +10, saturación 29 contra +23 / 51 de su Peter y +31 / 103 de «5 relatos»). Se prueba solo con Python sobre la tanda 2 (`tono_*.jpg`) y se ajusta `tonos.gris_azul` en `arte.yaml` (T4) | Yael, vía el usuario, 2026-12-01 |
| D9 | **Anclaje:** la pieza queda donde salió (Qwen ya respeta el lugar del boceto) y se corta con la silueta del boceto, un poco más ancha (`en_su_lugar.ensanche`): lo que la pieza inventó se va (S0d). La guía de la foto son **sus dos bocetos juntos** (S0c): la de profundidad de la 820 reacomodaba los interiores | Usuario, 2026-12-01 (las piernas van detrás de la pared) |
| D10 | «Parecida»: **otro ángulo** y **otra pose**; «desde afuera» no funcionó (Qwen deja la cámara adentro) | S2, 2026-12-01 |
| D11 | «Parecida» sigue **el mismo camino que las fieles** (S2d): la escena de Qwen es un boceto nuevo; la criatura pasa por la foto del personaje, la IA escribe la foto mirando la escena, la guía son sus líneas grandes. Nada de atajos | Usuario, 2026-12-02 («Ya no acepto menos calidad») |
| D12 | Las cuatro de la tanda 5 (tablero `2026-12-02-miniatura-las-cuatro-definitivas`) | Yael, 2026-12-02 |
| D13 | Con la casilla, las luces cálidas solo dentro de la figura (la lámpara y lo que inventa la foto quedaban naranjas) | S1/S2, 2026-12-01 |
| D14 | **Ojos rojos** (S5): la foto los trae y el mate y el color los apagaban. Con la casilla y si la descripción dice que son rojos, Python los copia de la foto después del color. Si la foto no los trae, no se inventan | Usuario, 2026-12-02 («los ojos así están bien») |
| D15 | **Manchas naranjas** (S6): lo cálido que la foto inventa en la figura toma el tono del lugar. No se toca con Halloween, en blanco y negro, si la descripción trae algo cálido o rojo fuera de los ojos (`retoque` en `arte.yaml`), si los ojos son de otro color o si son rojos y no se encontraron | Usuario, 2026-12-02 |
| D16 | La referencia es la **tanda 7**: un cambio por vez, solo imágenes terminadas. S3 («hogar») y S4 (la acción copiada por Python) quedan afuera: bajaron la calidad | Usuario, 2026-12-02 |
| D17 | Si el recorte de la foto cubre menos del 30 % de donde va la figura, recortó otra cosa (tanda 8, «otra pose»: la lámpara) y vale la figura de la composición | Tanda 8, 2026-12-02 |
| D18 | **Dónde dibujó cada cosa:** con la casilla, la IA local señala cada cosa del boceto del lugar con una caja y Python dice su posición. Sola ponía la cama a la izquierda y el error pasaba a todos los pedidos (S10: con cajas, 4 de 4) | Usuario, 2026-12-03 |
| D7 | Yael va a ser más específica con lo que se puede confundir; la pista de «Cómo es el lugar» lo pide (P4) | Usuario, 2026-12-01 (P3) |

---

## PLAN

Aprobada la SPECIFY el 2026-12-01 (D4–D7 y los textos de la P4). Primero los spikes, **sin tocar `src/` ni `config/`**. Después, con el OK del usuario y de Yael sobre las tandas, el cambio del flujo. **Las piezas (personaje y escenario) no cambian** y se reusan por hash.

### El flujo con la casilla

```
textos (IA): + «¿Qué está haciendo?» → relacion, a_medio_ver
prompts (IA): uno por opción (fiel, fiel_foto, parecida_angulo, parecida_pose)
              + el pedido de reimaginar de cada parecida
personaje / escenario (igual, reusados)
        │
        ├─ fiel / fiel_foto:  la figura en SU lugar (caja del boceto) → sin espejo
        │                     → la luz de la 820 (niebla, halo, ojos, guía de profundidad)
        │                     → foto_controlnet (respeta / reinterpreta)
        │
        └─ parecida_*:        reimaginar_escena (Qwen, 2 referencias) → lienzo 1280×720
                              → recortar (BiRefNet) → la misma luz de la 820, con la figura
                                donde quedó → foto_controlnet (reinterpreta)
        │
        └─ las 4: controlar luz → recortar → despegar → mate → [devolver ojos si respeta]
                  → color → JPG; sin color + alfa (recolorear sigue andando)
```

Sin la casilla, `armar()` sigue como hoy. La única diferencia es que la acción llega a los textos y a los prompts (D5).

### Spikes (en `scripts/research/840/`, con las piezas de dev de «El monte prohibido»)

| Spike | Script | Cómo | Salida |
|---|---|---|---|
| **S0** | `s0_como_la_dibujaste.py` | Caja del boceto del personaje: los píxeles que se apartan del color del borde. Se compara anclar la pieza (a) a la caja del boceto (escalarla a esa caja) y (b) a la caja de su propia máscara llevada a 1280×720. Luego la luz de la 820 y `foto_controlnet` en respeta y reinterpreta, con los prompts de la tanda 1 | 2 imágenes × 2 anclajes; la superposición con `superponer.py` |
| **S1** | `s1_que_hace.py` | `textos.separar` y `prompts_de_foto` llamados con una copia del input con `figure_action` y el lugar corregido (D6: «la ventana de la izquierda da al monte; a la derecha hay un cuadro»); los pedidos con la acción se arman a mano en el spike (son los borradores de los `.md`) | las opciones fiel y fiel_foto con la acción; los textos y prompts en el informe |
| **S2** | `s2_parecida.py` | Workflow de prueba `reimaginar_escena` (copia de `boceto_a_imagen` con un `LoadImage` más y `image2` en los dos `TextEncodeQwenImageEditPlus`). El latente sale de la referencia del escenario (16:9). Hay que probar el orden de las referencias. 3 pedidos (otro ángulo, otra pose, desde afuera hacia adentro) × 2 semillas, después la luz y la foto | 6 imágenes + los crudos de Qwen; ojos contados |
| — | `superponer.py` | la caja de la figura de cada salida contra la del boceto (% del cuadro) y una hoja con el contorno del boceto encima | números + hoja |

Se cargan como tandas en dev con `scripts/research/820/cargar_tanda.py`. Como la vista solo conoce las claves de las plantillas, en S0–S2 se cargan **con las claves de las plantillas** (la clave dice el lugar, el informe dice qué es cada una) y se publican en el tablero con sus nombres reales. **Checkpoint después de cada spike.**

### Archivos (después de los spikes)

| Archivo | Cambio |
|---|---|
| `src/domain/thumbnail.py` | `ThumbnailInput.en_su_lugar: bool = False` y `figure_action: str = ""` (JSON de `thumbnail.data`, sin esquema nuevo) |
| `config/miniatura/arte.yaml` | bloque `composiciones` (las 4 opciones con la casilla): `fiel {nombre: "Como la dibujaste", modo: respeta}`, `fiel_foto {"Como la dibujaste, más foto", reinterpreta}`, `parecida_angulo {"Parecida: otro ángulo", reinterpreta, reimaginar: angulo}`, `parecida_pose {"Parecida: otra pose", reinterpreta, reimaginar: pose}`; los parámetros que salgan de los spikes (anclaje, fuerza) |
| `src/application/services/miniatura/arte.py` | `Composicion`; valida modos y que las claves no choquen con las plantillas; `Arte.opciones(en_su_lugar)` → las claves y nombres que se arman |
| `src/application/services/miniatura/imagen.py` | `caja_del_boceto(boceto)`; `en_su_lugar(figura, caja, arte)` → (figura, pos) como `ubicar` |
| `src/application/services/miniatura/textos.py` | `pedido()` con la acción; `prompts_de_foto()` con las claves de `Arte.opciones(...)` y, para las parecidas, también el prompt de `reimaginar` (salida estructurada) |
| `src/application/services/miniatura/arnes.py` | `armar()` arma las opciones de `Arte.opciones(i.en_su_lugar)`; la rama fiel (sin `ubicar` ni espejo) y la parecida (`reimaginar_escena` → recortar → luz); los hashes de textos y fotos incluyen `en_su_lugar` y `figure_action` |
| `config/miniatura/workflows/reimaginar_escena/` | `workflow.api.json` + `params.yaml` (`escenario`, `personaje`, `prompt`, `semilla`, `prefijo`) + README con lo medido, según `config/miniatura/README.md` |
| `config/miniatura/prompts/` | `ia_sistema.md` y `ia_pedido.md` (la acción es la fuente de `relacion`; ya no se pide sacar «lo que hace»), `ia_foto_sistema.md`/`ia_foto_pedido.md` (la acción en cada foto; las opciones fieles no mueven nada), `reimaginar.md` (el pedido a Qwen, en positivo) |
| `src/presentation/routers/thumbnail_router.py` | `plantillas` → todas las opciones con su nombre (plantillas + composiciones); la ruta de la imagen acepta las dos |
| `frontend/src/views/miniaturas/historia.ejs` | la casilla y el campo con autoguardado (`data-campo`) y las pistas nuevas de la P4 |
| `tests/fixtures/snapshots/thumbnail_prompts.json` | actualizado a propósito (la acción; los pedidos con la casilla) |
| `config/miniatura/README.md`, `CLAUDE.md` (Spec-790) | la casilla, el campo y «Parecida» en pocas líneas |

### Riesgos

- **El anclaje.** La pieza sale más ancha que el boceto (pelo). Si se escala a la caja del boceto, la criatura queda más flaca; si se usa la caja de la máscara, puede correrse. S0 compara las dos.
- **Qwen con dos referencias puede mezclar:** la criatura con textura de pared, dos ventanas, la criatura repetida. Hay que probar el orden de las referencias y la redacción del pedido; el chequeo de ojos (tanda 18) rehace una vez. Si S2 no da en 6 intentos, se lo cuento al usuario con las imágenes antes de seguir probando.
- **Render en vez de foto** (E11). Lo cubre la pasada de Z-Image en reinterpreta; si no alcanza, se sube el `cambio` solo en las parecidas.
- **Tiempo y VRAM:** 2 llamadas de Qwen más (~56 s cada una, ~10,5 GB de pico, el mismo `VRAM_NECESARIA_MB`). Con las piezas reusadas: ~6–8 min las 4; desde cero, ~12–13 min. `estimated_seconds.thumbnail_build` se revisa con lo medido.
- **La rama:** hoy está `feat/spec-830-calabaza-presenta` con cambios sin commitear. `feat/spec-840-composicion-de-yael` se crea desde `development` al empezar los spikes, con esos cambios guardados antes (commit o stash, según diga el usuario).

## TASKS

Aprobado el PLAN el 2026-12-01. Rama `feat/spec-840-composicion-de-yael` (desde `origin/development`). Cada spike termina con un **checkpoint**: la tanda en dev, la publicación en el tablero y qué mirar. Las tareas del flujo (T4 en adelante) arrancan solo con el OK de los spikes.

### Spikes (sin tocar `src/` ni `config/`)

- [x] **T0 — Preparar:** respaldar el registro `thumbnail` de «El monte prohibido» en dev (`scripts/research/840/respaldo_tanda1.json`); `superponer.py` (caja de la figura de una imagen contra la del boceto, en % del cuadro, y hoja con el contorno del boceto) con un test chico sobre imágenes sintéticas; `.gitignore` para `scripts/research/840/**/salidas/`.
- [x] **T1 — S0, como la dibujaste:** `s0_como_la_dibujaste.py` con anclaje (a) caja del boceto y (b) caja de la máscara, cada uno en respeta y reinterpreta, con los prompts de la tanda 1 → 4 imágenes, luz (`820/luz.py`) y superposición en el informe. Cargar la mejor pareja como tanda en dev y publicar en el tablero. **Checkpoint:** qué anclaje queda y si «más foto» se distingue de la fiel.
- [x] **T2 — S1, qué está haciendo:** `s1_que_hace.py` con la acción y el lugar corregido (D6). Borradores de `ia_pedido`/`ia_sistema`/`ia_foto_*` en `scripts/research/840/prompts/`; los textos y prompts que salen, en el informe. Fiel y fiel_foto con el anclaje de T1. **Checkpoint:** ¿se lee «entrando por la ventana» sin mover nada?
- [x] **T3 — S2, parecida:** workflow de prueba `scripts/research/840/workflows/reimaginar_escena/` (copia de `boceto_a_imagen` con dos referencias; probar el orden). Pedidos «otro ángulo», «otra pose» y «desde afuera hacia adentro» × 2 semillas → Qwen → lienzo → recortar → luz → foto (reinterpreta) → mate. Ojos contados, tiempo y VRAM por llamada. Una tanda con las 2 mejores + las 2 fieles de T2 (las 4 de la casilla) en dev y en el tablero. **Checkpoint con el usuario y Yael:** qué 2 variaciones quedan, con qué textos y parámetros. Decisiones a §11 y el informe cerrado.

### El flujo (con el OK de T3)

- [x] **T4 — Dominio y `arte.yaml`:** el tono `gris_azul` más acentuado (D8, con los colores y la fuerza que elijan en el tablero; `test_arte` con el tinte medido); `ThumbnailInput.en_su_lugar`/`figure_action`; bloque `composiciones` con los nombres de la P4 y lo medido; `Composicion` y `Arte.opciones(en_su_lugar)` en `arte.py`. Tests: carga, modo inexistente → error, clave que choca con una plantilla → error, `opciones(False)` = las 4 plantillas y `opciones(True)` = las 4 composiciones.
- [x] **T5 — `imagen.py`:** `caja_del_boceto` y `en_su_lugar`, portadas de S0. Tests con sintéticas: la caja de un boceto con fondo gris y de uno con fondo blanco; la figura queda dentro de ± 5 % de la caja.
- [x] **T6 — El workflow `reimaginar_escena`:** exportado a `config/miniatura/workflows/` con `params.yaml` y README (modelos, licencia, lo medido), según `config/miniatura/README.md`. Test: `cargar_workflow` encuentra los nodos de `params.yaml`; `fake_comfy` lo conoce.
- [x] **T7 — Textos y prompts:** `ia_*.md` con la acción (fuente de `relacion`; ya no se pide sacar «lo que hace») y las opciones fieles «no mueven nada»; `reimaginar.md`; `prompts_de_foto` con las claves de `Arte.opciones` y el pedido de reimaginar de las parecidas (salida estructurada, chequeo de `se_dibujan` y el fijo de respaldo); hashes con `en_su_lugar` y `figure_action`. Tests: snapshot `thumbnail_prompts.json` (a propósito, con un test que falle si falta la acción), `test_prompts_fuera_del_codigo` en verde, sin la casilla el pedido de foto solo suma la acción.
- [x] **T8 — `armar()`:** las ramas fiel y parecida. `test_thumbnail_api.py` (fake_comfy + IA de mentira):
  - con la casilla: 4 imágenes con las claves de `composiciones`, sin espejo, `reimaginar_escena` 2 veces, `foto_controlnet` 4 veces, la caja de la figura de las fieles dentro de lo esperado;
  - sin la casilla: idéntico a hoy (mismas llamadas y claves);
  - recolorear anda en las dos.
- [x] **T9 — Router y vista:** `plantillas` del estado con las 8 opciones y su nombre; la ruta de la imagen acepta las composiciones; en `historia.ejs`, la casilla, el campo y las pistas de la P4, con autoguardado. Tests: el router (404 con una clave que no existe), Vitest de la vista (casilla y campo presentes, sin colores fijos, sin jerga) y el E2E de miniaturas, que guarda los dos campos.
- [x] **T10 — Documentación y estimación:** `config/miniatura/README.md`, la sección de la 790 en `CLAUDE.md` y `estimated_seconds.thumbnail_build` revisado con lo medido.
- [x] **T11 — Tanda real en dev** (hecha desde cero el 2026-12-03; falta Yael con otra historia) de «El monte prohibido» con «Armar las 4» (casilla marcada, piezas reusadas). `make test`, `make lint`, `cd frontend && npm test`, `make dev-status` en verde. **Checkpoint:** la URL `https://storymaker.test/miniaturas/7c1518a2-…` y qué mirar; después, que Yael pruebe con otra historia.
- [ ] **T12 — Cierre** (tandas limpias; faltan el commit y el PR)**:** limpiar las tandas de prueba de dev (con OK), PR a `development`. El deploy va aparte, con `make deploy` y el OK del usuario.

### Notas de la implementación (2026-12-02)

- **Dominio:** `ThumbnailInput.figure_action` y `en_su_lugar`; `ImageTexts.accion` (en el hash de los textos). Sin cambio de esquema (JSON de `thumbnail.data`).
- **`arte.yaml`:** `composiciones` (las 4, con los nombres de la P4, el modo y la `variacion` sin IA), `en_su_lugar` (umbral y ensanche de la silueta), `gris_azul` más acentuado (D8), `sketch` e `illustration` en `se_dibujan`. `Arte.opciones(en_su_lugar)` y `Arte.nombres()` (las 8 para la vista y las rutas).
- **`imagen.py`:** `figura_del_boceto`, `silueta_del_boceto`, `en_su_lugar`, `guia_bocetos`, `lineas_de_escena`, `sobre_gris`, `sin_calidos_afuera`, `lienzo_rgba`; dan lo mismo que el spike, píxel a píxel.
- **Prompts:** `ia_foto_sistema.md` = lo común + `{tomas}` (`ia_foto_tomas_plantillas.md`, sin cambios en el texto, o `ia_foto_tomas_en_su_lugar.md`); la acción en `ia_sistema`, `ia_pedido` e `ia_foto_pedido`; `reimaginar.md` y `reimaginar_sin_accion.md` sin IA.
- **Arnés:** `armar()` recorre `Arte.opciones(...)`; con la casilla, `_componer_en_su_lugar` (fiel o «Parecida»). Sin la casilla, las mismas llamadas que antes.
- **Tests:** 1410 del Core, 524 de Vitest y los 5 E2E de miniaturas en verde.
