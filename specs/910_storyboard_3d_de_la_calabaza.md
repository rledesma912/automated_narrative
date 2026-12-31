# Spec-910: el storyboard 3D de la Calabaza

**Estado:** spike. P1 (el storyboard de una frase) aprobado y P2 (LTX lo copia) aprobados; P3 (el intro completo, con plano medio y otras poses) hecho, espera el OK del usuario, 2026-12-30. No se toca el sitio ni producción.
**Relacionadas:** Spec-830 (el video de la Calabaza), Spec-880 (el reel), Spec-900 (las pantallas de Lucas).

## 1. El problema

Del intro de «El monte prohibido» gusta todo menos la boca (usuario, 2026-12-30). LTX inventa el movimiento de la boca desde el audio; semillas, prompts y la compuerta del audio (Spec-830, D20) mejoraron, pero no alcanza. Además, los errores se ven recién después de generar: ~26 s de GPU por segundo de toma, dos tomas por frase.

## 2. La idea (usuario, 2026-12-30)

Armar las tomas en 3D **como storyboard**, aprobarlas, y que LTX genere el video **copiando** esas tomas.

1. La voz, como hoy.
2. El storyboard animado (Blender, sin GPU de IA): boca, gestos, mirada, cámara y cortes, con la voz.
3. Se aprueba, o se corrige solo esa toma.
4. LTX genera la toma final: el movimiento sale del storyboard; el aspecto, de la imagen de la Calabaza en esa posición.
5. El armado para DaVinci, como hoy.

## 3. Cómo se dirige

- **Un script fijo** (`calabaza3d.py`, Blender en segundo plano) sabe armar y mover la Calabaza.
- **Una hojita por toma** (`tomas/*.yaml`): voz, pose y las indicaciones con su segundo (`gira`, `asiente`, `ladea`, `mira`, `mano`).
- **La boca no se dirige:** sale de la voz (la fuerza de las vocales, cuadro a cuadro).
- La IA no hace falta por episodio: el mismo texto y la misma hojita dan siempre la misma animación.

## 4. Las pruebas

| | Qué | Sigue si |
|---|---|---|
| **P1 el storyboard** | Intro 2 («donde el café siempre está negro…», 5,8 s, de cerca): cabeza, mandíbula, micrófono y hombros simples sobre la pose `quieto_cerca` | El usuario lo aprueba: se ve hablar y el movimiento gusta |
| **P2 LTX la copia** | La misma voz e imagen de hoy más la guía (`LTX-2.3 IC-LoRA Union Control`, 0,65 GB). Al tablero, al lado de la toma actual | La boca sigue al storyboard y la cara no cambia |
| **P3 lo difícil** | Plano medio (la boca es chica) y otra pose | Igual que P2 |
| **P4 el personaje** | Cuerpo, capa y manos completos; después, el reel | — |

Si P2 falla: la misma guía con Wan o con LTX-2.5, antes de descartar.

## 5. Riesgos

- **La boca se pierde en la guía:** entra a la mitad de la resolución de salida. Es la duda principal; P2 la contesta.
- **La imagen y el 3D no coinciden** y la cara se deforma: el muñeco se arma sobre la pose, con la misma cámara, y los agujeros de la cara se calcan de ella.
- **Límites de la familia que siguen valiendo** (Spec-830): la boca se abre a medias, el cuerpo quieto y calmo, la cámara a la misma distancia.

## 6. Resultados

### P1 el storyboard (2026-12-30) — HECHO; la boca gustó, el resto se rehízo
- `calcar.py` saca de la pose el contorno de los ojos, la nariz y la boca; `calabaza3d.py` arma la calabaza hueca, los talla y separa la mandíbula, que gira en su bisagra. Cuerpo, manos, micrófono y auriculares, simples y calcados de la pose, con la misma cámara.
- **139 cuadros (832 × 448) en 26 s**, contando el armado del muñeco; una prueba de tres cuadros, 4–8 s. Sin IA.
- **La boca:** la fuerza de la voz entre 250 y 2 200 Hz (las vocales), menos las eses; cierra en los silencios. Por dentro va oscura: con la pulpa clara no se distinguía abierta de cerrada.
- Tropiezos: las tapas de los cortadores con dientes se triangulaban mal sin `normal_update()`, y el contorno de la boca traía astillas.
- **Queda simple a propósito:** sin arrugas ni cejas que se muevan, y una línea fina de la mandíbula hasta el auricular. Si P2 lo necesita, se suman.
- Tablero de dev: `2026-12-30-calabaza-storyboard-3d`.

### P1, segunda vuelta (2026-12-30) — la mano sí, la cabeza no
- **La boca, aprobada** (usuario: «el lip sync está bien, me gusta»). No se tocó.
- **Pidió más movimiento de cabeza:** hasta ~16° de giro (antes 9°), más ladeo, y `marca` (nuevo, sale sola de la voz): un golpe corto de cabeza en las sílabas fuertes, separados al menos 14 cuadros. Revisa el «cuerpo quieto y calmo» de la Spec-830: aquel límite era por lo que inventaba LTX (se veía un cuello humano); en P2 hay que mirar el cuello.
- **El agarre raro:** los dedos estaban al revés de la pose. Rehechos calcados de la imagen (nudillos, pulgar por detrás, el mango sale por debajo) y fundidos en un guante. El micrófono acompaña al mentón cuando la cabeza gira.
- Tablero de dev: `2026-12-30-calabaza-storyboard-3d-v2`.

### P1, tercera vuelta (2026-12-30) — reemplazada por la cuarta
- **La mano, aprobada** («mejoró al 100%»). **La cabeza de la v2, no:** «un movimiento muy extraño, casi de glitch». Eran los golpes automáticos (`marca`): hasta 2,4° en un cuadro y el ladeo cambiaba de signo en mitad del golpe. Se sacaron.
- **Ahora:** pocas indicaciones y amplias (al menos un segundo entre una y otra), todas las curvas suavizadas, y la cabeza baja apenas con la energía de la voz, no con cada sílaba.
- **`medir_cabeza.py`:** el tirón (cuánto cambia la velocidad de un cuadro al otro) pasó de 1,69 / 2,24 / 0,29° (asiente / ladea / gira) a 0,03 / 0,03 / 0,06°. Referencia: por encima de ~0,3° se ve como un glitch (provisoria, sale de una sola toma).
- Tablero de dev: `2026-12-30-calabaza-storyboard-3d-v3`.

### P1, cuarta vuelta (2026-12-30) — «está bueno», con un ajuste
- **Pedido:** «en vez de abrir y cerrar mandíbula, animar la boca sin que se deforme por completo la cabeza». **Se fue la bisagra:** la calabaza queda de una pieza y la boca es una deformación (shape key `abre`): los dientes de abajo bajan hasta 11 px, los de arriba suben hasta 5 y la cáscara de alrededor acompaña cada vez menos; el mentón, la nariz y las puntas no se mueven.
- **El mismo ritmo** (`boca.json` idéntico al de la v3); la abertura máxima es algo menor (~16 px contra ~20). Se regula con `BAJA` y `SUBE`.
- De paso: ya no hay corte hasta el auricular, y la sonrisa sigue detrás del micrófono cuando la cabeza gira.
- 44 s la toma (antes 27): la malla tiene cuatro veces más puntos.
- Tablero de dev: `2026-12-30-calabaza-storyboard-3d-v4`.

### P1, quinta vuelta (2026-12-30) — APROBADA (usuario: «Perfect!»)
- **Pedido:** «¿no puede quedar la boca más unida cuando la cierra?». Los dientes estaban calcados de una pose con la boca entreabierta. Deformación nueva (`cierra`): cada columna de la boca lleva el borde de abajo hacia el de arriba (70 % los de abajo, 30 % los de arriba, que tienen la nariz cerca) y queda una luz de ~2 px (`LUZ`).
- **En una pausa cierra del todo** (4–5 cuadros); entre sílabas se junta sin llegar, para que no castañetee. El ritmo (`boca.json`) no cambió.
- El primer cuadro sigue siendo la pose exacta (boca entreabierta): lo necesita P2.
- Quedan unas arrugas suaves en la cáscara de abajo con la boca cerrada.
- Tablero de dev: `2026-12-30-calabaza-storyboard-3d-v5`.

### P2, LTX copia el storyboard (2026-12-30) — con dos pedidos: boca más abierta y brazos
- **Funciona a la primera.** `copiar.py`: la receta de hoy (`ltx_boca`: imagen, voz, prompt, compuerta 0,93, semilla 11) más Union Control a fuerza 1. Los nodos vienen con ComfyUI (`GetICLoRAParameters`, `LTXVAddGuide`): no se instaló nada, solo el complemento (0,65 GB, en `models/loras`).
- **Una sola pasada a 832 × 448:** la guía entra a la mitad; en la pasada chica (416 × 224) los dientes se pierden y la medida no divide justo.
- **Profundidad, la elegida** (`profundidad.py`, material único por distancia a la cámara, sin pupilas): copia el giro, el ladeo, el agarre y la boca, y conserva la cara y el vestuario. Boca más nítida que la toma de hoy, que se ablanda en varios cuadros.
- **Contornos, descartada:** pinta una franja violeta adentro de la boca.
- **Tiempo:** 250 s la primera (con la carga del modelo), 149 s la segunda, para 5,8 s de toma: ~26 s por segundo, como hoy.
- **A mirar:** la boca abre menos que en la de hoy (se regula con `BAJA` y `SUBE`); se ve piel en el cuello por detrás de la camisa; una sola frase y una sola semilla.
- Tablero de dev: `2026-12-30-calabaza-ltx-copia-el-storyboard`.

### P2, segunda vuelta: el brazo y la boca (2026-12-30) — APROBADA (usuario: «excelent!»)
- **Pedido:** «un poco más abierta la boca» y «más expresivo con movimiento de brazos».
- **El brazo libre** (`GESTOS` en `calabaza3d.py`): codo, muñeca, tres falanges por dedo y pulgar. En la hojita, `brazo: pecho | abierta | afuera | senala`, listo en ese segundo. Los gestos salen de las poses de la biblioteca (`quieto`, `bienvenida`, `senala`): no hizo falta otra referencia. Cada cuadro guarda su mano (shape key), así la guía de profundidad la lee del `.blend`.
- **El prompt** decía «His head and body stay steady and calm»: `copiar.py` lo cambia por lo que hace la mano.
- **1,25 s por gesto:** con 0,75 s LTX deshacía la mano unos seis cuadros.
- **La boca:** el recorrido se perdía en la curva de la calabaza (como antes en `cierra`); corregido, `BAJA` 14 y `SUBE` 6 abren claramente más. Con 20 los dientes llegan al mentón.
- **Dos semillas (11 y 23), casi iguales:** el storyboard manda. Si se sostiene, alcanza con una toma por frase (hoy son dos, hasta cuatro intentos).
- **A mirar:** el guante negro se pierde unos cuadros al pasar delante de la capa negra; los momentos de los gestos están puestos a ojo; «senala» apunta algo hacia la izquierda, no justo a cámara.
- Tablero de dev: `2026-12-30-calabaza-con-brazos`.

### P3, el intro completo (2026-12-30) — ESPERA EL OK DEL USUARIO
- **Las siete frases del intro de «El monte prohibido»**, una hojita por tramo (`tomas/intro_N.yaml`, con `tramo`, `pose` y `gesto`), una sola semilla (11) y ninguna repetida por la boca o los gestos. `armar_intro.py` usa el armado del sitio sobre una copia.
- **Los gestos caen en su palabra:** los segundos salen del Whisper local (:8055), no a ojo. Gesto nuevo: `advierte`.
- **El mismo muñeco sirve para todas las poses:** la cabeza y el micrófono están en el mismo lugar en la biblioteca. El plano medio es la misma cámara con otro encuadre, la capa hasta abajo y el brazo de arriba. La boca se lee también ahí.
- **El fondo del plano medio:** con la guía lisa atrás, LTX tomaba el giro de la cabeza por un giro de cámara e inventaba pasillo, arcos y velas. `cripta()` le pone a la guía el pasillo, las columnas y las repisas: quieto en las dos.
- **La voz va sin adelanto** (`voz_antes_s` 0; hoy 0,12): el storyboard ya adelanta la boca un cuadro.
- **Tiempo:** ~1 min de Blender y ~2 min de LTX por frase; el intro entero, ~18 min (hoy ~28, con dos tomas por frase).
- **Cambia respecto del plan del sitio:** el tramo 6 usa `bienvenida` en vez de `capa` (el muñeco no tiene la capa estirada).
- **Para llevarlo al sitio, falta decidir:** quién escribe la hojita (los gestos por frase; hoy la escribí a mano) y dónde corre Blender (no está en los contenedores).
- Tablero de dev: `2026-12-30-calabaza-intro-completo`.

### Decisión de rumbo (usuario, 2026-12-30): un banco de movimientos de presentador
«Un conjunto de escenas con poses y movimientos de stand-up como banco de referencia: salvo tomas particulares, siempre serían movimientos genéricos de un presentador.» **Responde quién escribe la hojita: nadie, sale del banco.**

**Propuesta (falta el OK):**
- **Qué guarda:** movimientos, no videos. Cada uno es una hojita (cabeza, brazo, cuerpo) sin texto ni voz; la boca sale de la voz de cada episodio y LTX genera la toma cada vez.
- **Ficha de cada movimiento:** nombre, para qué sirve (`saludar`, `contar`, `advertir`, `preguntar`, `señalar al público`, `remate`, `presentar el título`, `despedirse`), plano, pose de arranque, cuánto puede durar, y el **momento fuerte**, que se apoya en la palabra importante de la frase.
- **Se estira** a lo que dura la frase sin acelerar los gestos (1,25 s cada uno): lo que se alarga es la espera.
- **Quién elige:** por el tipo de frase, sin repetir uno ya usado en el video ni el del episodio anterior. Lucas lo cambia de una lista con vistas previas.
- **Las vistas previas** son el muñeco de Blender, hechas una sola vez.
- **Tomas particulares:** una hojita propia para esa frase, como hasta ahora.
- **Tamaño para empezar:** ~16 (2 o 3 por tipo). Los gestos aprobados de este intro son los primeros.
- **Referencias:** presentadores y comediantes, mirados para sacar qué hacen y cuándo (no se copia el video); o Lucas grabándose con el celular.
- **Riesgo:** cada movimiento se prueba una vez con LTX (cinco dedos, fondo quieto, mano entera en cuadro) antes de entrar al banco; así el control de manos se hace una sola vez y no en cada episodio.

**El banco, aprobado para armar (usuario, 2026-12-30: «sí, armá el banco con los 16 movimientos»).** `scripts/research/910/banco.yaml` + `banco.py` (`storyboard.py mov_<nombre> --tramo N --palabra S`): los pasos se cuentan desde la palabra fuerte. Los 16 en el tablero, con el muñeco y la misma frase; **espera que elijan** (usuario y Lucas) antes de pasarlos por LTX.

### P3, segunda vuelta (2026-12-30) — ESPERA EL OK DEL USUARIO
Pedido: «repite un poco los movimientos, además en una toma tiene SEIS dedos».
- **Seis dedos:** en la frase 6. La mano de la foto `bienvenida` y la del muñeco tenían el pulgar en lados distintos, y LTX dejaba el dedo viejo y sumaba el nuevo. Esa frase arranca ahora de `senala`; **las poses de arranque del banco son solo `pecho` y `senala`**, que coinciden con su foto.
- **Repetición:** un gesto propio por frase y la cabeza hacia lados distintos. La frase 2 (aprobada) no se tocó.
- **Boca violeta:** en las frases 1 y 3 LTX encendía la boca por dentro. Se sumó al prompt que solo brillan los ojos; con la semilla 11 bajó pero no desapareció, con la 23 quedó limpia. **Hay que mirarlo en cada toma.**
- Controlado por muestreo (8 a 20 cuadros por frase): manos y bocas; tirón de la cabeza ≤ 0,14° por cuadro.

### El banco, primera ronda (usuario, 2026-12-30): 10 quedan, 6 no
- **Quedan:** charla, descarta, encoge, mirada, presenta, puno, reverencia, secreto, vengan, vos.
- **No iban** («mano irreal», «movimiento raro del brazo y la mano»): a_lo_lejos, alto, brazo_abierto, dedo, despedida, escucha.
- **Causa:** se interpolaban puntos sueltos; al levantar la mano desde el pecho, giraba de golpe (~4 cuadros) y se doblaba más que una muñeca.
- **Arreglo:** `brazo.py` (`articula: true` en el banco): codo respecto del hombro, antebrazo de largo fijo que gira en arco y tres ángulos de muñeca con límites humanos; primero el codo, después el antebrazo, la mano y los dedos. Los seis, publicados de nuevo: **esperan el OK**. Los diez aprobados siguen con el recorrido anterior.
- **El intro de la segunda vuelta** usa movimientos rechazados en las frases 4 (escucha, a lo lejos, dedo) y 5 (alto): se rehacen con el brazo nuevo cuando se aprueben.

### Segunda ronda del banco e intro (usuario, 2026-12-30)
- **Intro, segunda vuelta:** «en general está muy bien», «el corte de 0:11 es muy brusco», «faltan más movimientos porque repite».
- **Regla de cortes:** dos frases seguidas nunca con el mismo encuadre (a 0:11, 0:23 y 0:26 la cabeza saltaba). Planos alternados, lejos y cerca.
- **Regla de repetición:** ningún movimiento ni final de brazo parecido dos veces en el mismo video.
- **Banco:** de los seis corregidos con `brazo.py`, cinco aprobados. **`escucha` se sacó** (rechazado dos veces). Ocho nuevos (barrido, menton, atras, calma, poquito, garra, cuenta, ola): esperan sus votos. Aprobados hasta acá: 15.
- **Los ocho nuevos, aprobados (usuario, 2026-12-30). El banco queda en 23 movimientos.** Sigue: probar cada uno una vez con LTX (cinco dedos, boca sin violeta, mano en cuadro), después del intro.

### P3, tercera vuelta (2026-12-30) — APROBADA («Me gustó!»)
Frases 3 a 7 rehechas: a lo lejos · secreto y dedo · alto · garra · brazo abierto. Planos: lejos, cerca, lejos, cerca, lejos, cerca, lejos. Semilla 23 (la 11 en la frase 2). En los cuadros revisados, manos y bocas bien.

## P4 — Llevarlo a la página de Lucas (decisiones APROBADAS 2026-12-30: «ok a los 3»)
**Qué cambia para Lucas:** casi nada. Los mismos cuatro pasos; en «Las tomas», cada frase muestra además qué movimiento hace.
1. **La voz**, como hoy.
2. **El sitio propone un movimiento por frase.** La IA de texto lee las frases y elige del banco el movimiento y la palabra fuerte (una llamada). El código cuida las reglas: planos alternados, ninguno repetido en el video, y evitar los del último episodio.
3. **Lucas mira y cambia** antes de gastar placa: cada frase con la vista previa del movimiento (los videos del banco, ya hechos) y «Cambiar», que abre los demás.
4. **Hacer las tomas:** por frase, el muñeco (~50 s) y LTX (~100 s). «Hacer otra toma» cambia la semilla.

**Lo técnico:**
- **Cuándo cae cada palabra:** el Whisper local (:8055), una vez por voz.
- **Blender no está en los contenedores.** Recomendado: un servicio chico en la PC, como ComfyUI y audiogen, que recibe la hojita y devuelve la guía. Meterlo en la imagen la agranda y complica la placa.
- **Si algo falla** (Blender o Whisper apagados), se avisa y no se genera; no se vuelve en silencio al método viejo.
- **El outro** usa el mismo banco. **El reel** (Spec-880), después.

**Decisiones para el usuario:** (1) Blender como servicio en la PC; (2) la IA propone y Lucas cambia; (3) reemplazar el método de hoy en los episodios nuevos, sin tocar los ya hechos.

### Plan (APROBADO 2026-12-30: «sí, arrancá con una toma por frase»)
**Qué se reusa:** los cuatro pasos del job `calabaza_video`, la voz por oración, el corte en tramos, las tomas por huella y semilla, «Otra toma» y el armado. **Qué cambia:** cómo se elige el plano y el movimiento (`plan.py`), y de dónde sale la guía de cada toma (`tomas.py`).

- **`Estado.metodo`:** vacío = el de antes. Un intro u outro ya hecho conserva sus tomas y su video, y sigue con el método viejo; el nuevo es para los que arrancan de cero o si Lucas toca «Volver a empezar».
- **`Tramo.movimiento` y `Tramo.palabra`** (la palabra fuerte y su segundo). Entran en la huella: cambiar el movimiento de una frase rehace solo esa.
- **Una toma por frase** en vez de dos (cambia D13 de la 830): el movimiento ya se eligió antes, y «Otra toma» sigue estando. Con dos, un intro tardaría como hoy o más.
- **Voz 0 s antes** en el armado para este método (el muñeco ya adelanta la boca un cuadro).
- **Semilla 23 primero:** con la 11 la boca salió violeta en dos frases.

| | Tarea | Se comprueba con |
|---|---|---|
| C1 | **El banco, a producción:** `config/calabaza/banco.yaml` validado al arrancar, el muñeco (`calabaza3d.py`, `brazo.py`, `cara.json`) fuera de `scripts/research`, vistas previas en `data/banco/calabaza/movimientos/`. Solo los que pasen la prueba de LTX | tests del banco y de `brazo.py` (muñeca dentro de los límites, antebrazo de largo fijo, sin giros de golpe) |
| C2 | **El servicio del muñeco** en la PC: recibe hojita y voz, devuelve la guía de profundidad (sin render lindo: más rápido). systemd de usuario, como ComfyUI. `MUNECO_URL` | la guía del servicio, igual a la de la frase 4 del intro aprobado |
| C3 | **Elegir movimientos:** tiempos por palabra (Whisper) + una llamada de la IA de texto; el código impone plano alternado, sin repetir en el video y sin los del último episodio. Si la IA no atiende, elige el código por uso | tests con IA y Whisper de mentira; el intro y el outro de «El monte prohibido» |
| C4 | **Las tomas:** receta `ltx_guia` en `workflows/`, controles de cuadro, boca violeta medida sin IA (si aparece, otra semilla) | rehacer una frase aprobada desde el sitio y compararla |
| C5 | **La pantalla:** en «Las tomas», el movimiento de cada frase con su vista previa y «Cambiar» | Vitest + E2E con todo de mentira |
| C6 | **Un intro y un outro completos en dev**, después Lucas lo prueba solo | OK del usuario, y recién ahí producción |

**Riesgos:** los dedos de más no se detectan solos: los juzga Lucas. Las frases muy cortas (menos de ~1,5 s) no alcanzan para un gesto: van con «La mirada fija» o «La reverencia».
**Avance (2026-12-30, en dev, sin commit):**
- **C1–C5 hechos.** Código: `calabaza/banco.py` (el banco), `movimientos.py` (qué va en cada frase), `plan.planificar_banco`, `tomas.py` (guía del muñeco, boca violeta), `muneco/` (el servicio), clientes `adapters/muneco` y `adapters/whisper`; receta `config/calabaza/workflows/ltx_guia` y lo que cambia del método en `calabaza.yaml` → `banco`.
- **El muñeco es un servicio del sistema** (no de usuario): así arranca con la PC y lleva la misma regla de firewall que ComfyUI. `make muneco-install` lo copia a `~/.local/share/storymaker-muneco` (cambiar de rama no lo toca) y dice el comando con sudo. Las guías son idénticas a las aprobadas (frases 3 y 4).
- **Lo elegido no se toca:** si Lucas pone un movimiento que ya usa otra frase, se repite (decide él) y la otra conserva el suyo y su toma. La pantalla avisa «Ya está en la frase N».
- **El gesto entra siempre:** si la palabra fuerte cae al final, se adelanta lo justo; a cada frase se le ofrecen solo los movimientos que alcanzan a hacerse.
- **La pantalla:** después de la voz, «Las tomas» muestra la lista de frases con su movimiento animado y «Cambiar»; recién ahí «Hacer las tomas».
- **Boca violeta:** milésimos de la cabeza que brillan en la boca, el peor cuadro de la toma (el promedio dejó pasar «El secreto»). Las buenas dan hasta 1,1 y las malas 4,0 y 11,6; corte en 2.
- **La IA (GPT-5.6 Sol) con el intro y el outro de «El monte prohibido»:** 12 frases, ninguna repetida, y los gestos caen donde se espera (p. ej. «alto» en «no lo toquen»).
- **El banco por LTX (C1):** los 23 con manos bien en los cuadros revisados; «El secreto» con la boca violeta en esa semilla (en el outro salió limpio).
- **C6, el outro de «El monte prohibido» desde dev:** 12 frases, 34 min (7 de muñeco y 27 de LTX), las 12 buenas a la primera. **Espera el OK del usuario**, y después la prueba de Lucas.
- **Lo que mostró la prueba real, corregido:** la voz fallaba si ComfyUI retenía la placa (ahora espera); el texto de una oración partida en dos no era el que se oía (ahora lo parte Whisper).
- **Para decidir:** el clip de los ojos que se apagan es de cerca y con la mano señalando; si la última frase también es de cerca, el corte salta. Propuesta: contar los planos desde el final para que la última del outro sea siempre de lejos.

**Decisión (usuario, 2026-12-30): el muñeco se hace con Blender.** Se evaluó un motor propio (C++ o Python) y `bpy` en un contenedor, y se descartaron: usar Blender por scripts es como usar los workflows del ComfyUI local, y sacarlo no desacopla de la PC (LTX, la voz y Whisper usan la misma placa).

**No entra:** el reel (Spec-880), movimientos nuevos desde la página, cambiar de escenario.
