# Spec-840 — Informe de los spikes

Caso: «El monte prohibido» (`7c1518a2-…`), piezas de la tanda 1 reusadas. Salidas en `salidas/` (fuera de git).

## S0 — Como la dibujaste (2026-12-01)

**Hallazgo previo:** la pieza del personaje ya conserva el lugar del boceto (cabeza, ojos y brazos casi al píxel), pero Qwen **inventó una pierna** abajo a la izquierda, donde Yael dibujó la espalda o la capa. La caja de la máscara se aparta un 8 % del boceto por esa pierna, no por la posición.

| Corrida | Anclaje | Guía | Cambio | Desvío foto | p5 / p95 | Lo que se ve |
|---|---|---|---|---|---|---|
| S0a | boceto | profundidad 820 | 0,62 (respeta) | 3,6 % | 3 / 179 | criatura en la ventana; **el cuarto se reacomoda** (otra ventana donde estaba la lámpara) |
| S0a | boceto | profundidad 820 | 0,80 (reinterpreta) | 3,7 % | 5 / 151 | igual, más cambiado |
| S0a | máscara | profundidad 820 | 0,62 / 0,80 | 8,6 / 8,1 % | 3 / 178 · 4 / 160 | más grande, con la pierna inventada; el cuarto también se mueve |
| S0b | boceto | profundidad 820 | 0,50 | 3,5 % | 3 / 195 | el cuarto queda; el halo se ve pegado |
| S0b | boceto | profundidad 820 | 0,40 | 3,4 % | 3 / 204 | más pegado, ojos amarillos |
| **S0c** | boceto | **los dos bocetos (scribble)** | 0,62 (respeta) | **2,9 %** | 3 / 167 | **el cuarto como lo dibujó** (ventana, cómoda con lámpara y portarretrato, cuadro, cama); la criatura agachada en la ventana |
| **S0c** | boceto | los dos bocetos | 0,80 (reinterpreta) | 4,4 % | 4 / 145 | el cuarto queda; la criatura cambia más (de frente, esqueleto marcado) |
| S0c | boceto | los dos bocetos | 0,80 (respeta 0,60) | 4,4 % | 4 / 161 | parecida a la anterior |

**Por qué se movía el cuarto:** la guía de profundidad de la 820 está hecha para bosque y niebla (lo claro = lejos, lo oscuro = cerca). En un interior, la luz de la lámpara queda como un hueco «lejano» (→ otra ventana) y todos los muebles quedan «cerca» por igual.

**Propuesta:** con la casilla, la guía son **sus dos bocetos juntos** (las líneas del escenario sin lo que tapa la criatura + el contorno y las líneas de la criatura), anclada a la **caja del boceto**. Fiel = respeta (0,62); más foto = reinterpreta (0,80).

**Pendiente:** p95 por debajo de 180 en S0c (167 / 145): más oscuras que el criterio de la 820. La acción (entrar por la ventana) no se lee todavía: la criatura está parada delante de la ventana → S1.

Tablero: `2026-12-01-miniatura-como-la-dibujaste`. Dev: tanda 2 (A_der = como la dibujaste, A_izq = más foto, C = guía 820 a 0,50, B = guía 820).

### S0d — Entrando por la ventana (2026-12-01, corrección del usuario)

El boceto de Yael **no tiene piernas**: van afuera, detrás de la pared. Lo generado estaba entero adentro. Cambios:
- **Recorte con la silueta del boceto** (dilatada ~10 px, por el pelo): lo que inventó la pieza (la pierna) se va y queda la pared. La pieza se deja **donde salió** (cabeza y brazos ya coinciden): desvío de la composición **0,8 %**.
- **Prompt con la acción** (borrador a mano, `prompts/foto_entrando.txt`): «climbing in through the open window… head, bony chest and long arms lean in over the windowsill… the rest of its body stays outside, hidden behind the wall».

| Corrida | Desvío foto | p5 / p95 | Lo que se ve |
|---|---|---|---|
| máscara + recorte + guía bocetos + acción, respeta | 3,0 % | 3 / 165 | entra por la ventana: el cuerpo en el marco, los brazos sobre el alféizar, las garras adentro |
| ídem, reinterpreta | 4,5 % | 3 / 135 | igual, más foto; más oscura |

### D8 — El azul (pedido de Yael)

Tinte en los medios tonos (b − r) y saturación media:

| | b − r | sat |
|---|---|---|
| Hoy (`gris_azul`, 0,6) | +10 | 29 |
| **Acentuado** `[[2,6,10],[66,90,104],[208,226,236]]`, 0,9 | +27 | 75 |
| Más acentuado `[[0,8,14],[52,86,108],[196,226,240]]`, 1,0 | +46 | 117 |
| Peter de Yael (referencia) | +23 | 51 |
| «5 relatos» (canal) | +31 | 103 |

Tablero: `2026-12-01-miniatura-entrando-y-tono`. Dev: tanda 3 (A_der = fiel acentuado, A_izq = más foto acentuado, C = fiel con el azul de hoy, B = fiel más acentuado).

## S1 — La acción escrita por la IA (2026-12-01)

Borradores en `prompts/` (`ia_sistema`, `ia_pedido`, `ia_foto_sistema`, `ia_foto_pedido`), input con «¿Qué está haciendo?» y el lugar corregido (D6). Rol `miniatura` (GPT-5.6 Sol): textos 5,1 s, prompts de las 2 tomas 8,6 s. `relacion` = «Entra por la ventana izquierda: asoma la cabeza, el pecho y los brazos…», `a_medio_ver: mucho`. Los prompts nombran la acción y lo tapado («The rest of its body remains outdoors, concealed by the lower wall»), y el cuadro de la derecha como cuadro. Ninguna palabra de `se_dibujan`. Ojo: escribieron «faithful to the sketch» / «preserving the drawn composition» (palabras de dibujo; E11): sacarlas en la guía.

| Toma | Desvío foto | p5 / p95 | Lo que se ve |
|---|---|---|---|
| fiel (respeta) | 4,0 % | 3 / 174 | entra por la ventana; el cuadro de cerros a la derecha |
| fiel_foto (reinterpreta) | 7,4 % | 4 / 159 | igual, cuernos más grandes; **dos manchas naranjas en la pared** (luces que inventó Z-Image y el color respeta como acentos) |

D8: Yael marcó «más acentuado» en las dos filas del tablero.

## S2 — Parecida (2026-12-01/02)

`workflows/reimaginar_escena/`: Qwen-Edit 2511, image1 = la pieza del escenario (manda el 16:9), image2 = la pieza del personaje sobre gris. ~140 s por llamada en frío dentro de la tanda.

| Pedido | Qwen | Después |
|---|---|---|
| otro ángulo | no cambia el ángulo, pero la escena es otra: ventana más chica y alta, pasa sobre el alféizar, sombra en la pared | — |
| otra pose | la más fuerte: primer plano, una mano en el marco y otra entrando (s2: la mano del marco salió **humana**) | — |
| desde afuera | **no funcionó**: la cámara sigue adentro, casi igual a la fiel | se descarta |

- **Con la luz de la 820** (silueta + halo + niebla) **empeoran**: se borran los ojos (0 en las 6), la pared y la sombra; nube blanca en «otro ángulo».
- **S2b sin esa luz** (solo `foto_img2img` 0,5, controlar, despegar, mate, `devolver_ojos`, azul más acentuado): ojos de vuelta, se ve foto. Defectos: manchas naranjas alrededor de la lámpara (acentos), un objeto negro junto a la cortina (angulo_s1); «otro ángulo» oscura (p95 107–145).
- **Tiempo:** Qwen ~140 s + foto ~50 s por parecida.

Tablero: `2026-12-02-miniatura-las-cuatro`. Dev: tanda 4 (A_der = como la dibujaste, A_izq = más foto, C = otra pose, B = otro ángulo).

**Para pulir en la implementación:** las luces cálidas que no son ojos (la lámpara, las de la pared) no se respetan como acentos con la casilla, o solo dentro de la figura; la guía de la IA sin palabras de dibujo; el pedido de «otro ángulo» más claro (que de verdad cambie la vista).

### S2c / S2d — Parecida por el mismo camino que las fieles (2026-12-02)

El usuario: las parecidas de la tanda 4 quedaron muy por debajo de las fieles. Causa: no pasaron por el mismo flujo (Qwen de una vez + img2img sin guía, sin la luz). S2c (bordes crudos de la escena como guía) salió como grabado: descartada.

**S2d = el flujo de las fieles, con la escena de Qwen como boceto nuevo** (`s2d_parecida_definitiva.py`): la criatura recortada → paso de foto del personaje (Z-Image 0,50, `fotografiar_personaje`) → recortar; el prompt lo escribe la IA (borradores de S1) mirando el boceto de Yael y la escena; `componer_con_luz`; guía = líneas grandes de la escena (achicada y suavizada, sin texturas) + contorno de la criatura; `foto_controlnet` respeta; controlar, recortar, despegar, mate, devolver ojos, cálidos solo en la criatura, azul D8. ~137 s por parecida (+ ~140 s de Qwen).

| | p95 | Lo que se ve |
|---|---|---|
| otro ángulo s1 | 147 | al nivel de la fiel; pasa por la ventana con los brazos colgando; se perdió la lámpara |
| otro ángulo s2 | 172 | **defecto**: un hueco en forma de arco en la pared del medio |
| otra pose s1 | 214 | la más fuerte: primer plano, garra en el marco |
| otra pose s2 | 188 | buena, la garra entrando hacia la cámara |

Tablero: `2026-12-02-miniatura-las-cuatro-definitivas`. Dev: tanda 5.

**Lección:** «Parecida» = Qwen propone la composición; el resto es el camino de las fieles, completo. Nada de atajos.

## La IA local para el rol `miniatura` (2026-12-02)

OpenAI se quedó sin crédito (429 `You have no credits remaining`) y la tanda real (T11) no corrió. Se comparan los textos de gemma3:12b (Ollama, perfil `ollama-gemma3-12b`) con los de GPT-5.6 Sol, con el código y los prompts de `config/` y el mismo input que S1 (`comparar_ia.py`, `salidas/ia_ollama-gemma3-12b/textos.json`).

| | GPT-5.6 Sol | gemma3:12b |
|---|---|---|
| Tiempo por llamada | 5–9 s | 22–30 s (+ la GPU: ~9 GB, hay que descargarla antes de ComfyUI) |
| `accion` / `relacion` / `a_medio_ver` | bien | bien (la acción copia casi el ejemplo de la guía) |
| `escenario` | el cuarto como es: ventana, cómoda con lámpara, cama, cuadro de cerros | bien, pero **termina con «deep in the fog, only more trees fading into darkness»** (el ejemplo de bosque de la guía, dentro de un dormitorio): cambia el hash y rehace el escenario con eso |
| Tomas fieles | nombran los muebles; fiel y fiel_foto distintas | **«sparsely furnished»** (saca la cómoda, la lámpara y la cama que dibujó); fiel y fiel_foto casi iguales |
| `reimaginar_angulo` | (en S2 fue a mano) | **cambia la acción**: «emerges from a doorway… seen through another window», «claws dangling over the floor» |
| `reimaginar_pose` | (a mano) | bien: una mano en el marco, la otra entrando, el resto detrás de la pared |
| Foto de las parecidas | describen la escena | genéricas; **«plum down»** (tradujo «plumón» como ciruela: se dibuja) |

**Lectura:** gemma entiende la tarea pero comete los errores que ya conocíamos de ella (copia los ejemplos, no respeta del todo lo dibujado, inventa en las variaciones). Cuatro de ellos pueden verse en la imagen (árboles y niebla en el cuarto, muebles que desaparecen, una puerta en vez de la ventana, ciruelas). No se armó una tanda con gemma.

## S3 a S11 — El cierre con la IA local (2026-12-02/03)

- **S3 («hogar») y S4 (Python copia la acción): afuera.** El usuario las rechazó: bajaron la calidad. S3 cambió varias cosas a la vez, así que no alcanza para decidir si sirve.
- **S5 (ojos) y S6 (manchas): en el flujo** (D14, D15). S7 comprobó que la app daba lo mismo sobre la tanda 7 y que no cambiaba las otras dos historias.
- **Tanda 8:** la búsqueda de ojos perdía algunos y, en «otra pose», el recortador eligió la lámpara. Corregido (D17; S8, S9).
- **S10 y S11 (posiciones): en el flujo** (D18). gemma4 escribía «cama a la izquierda»; con cajas, la cama salió a la derecha en 4 de 4 pruebas.
- **Tanda final, desde cero (22 min):** la cama y los dos ojos bien en las cuatro. Como la dibujaste, más foto y otro ángulo, buenas a juicio de Claude; **otra pose es floja** (una pierna adentro, humo en la lámpara). Falta la opinión de Yael y otra historia con la casilla.
- Las tandas 1 a 8, las entregas del tablero y las salidas de los spikes se borraron a pedido del usuario: S3 a S9 ya no se pueden volver a correr tal cual.
