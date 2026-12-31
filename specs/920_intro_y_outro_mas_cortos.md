# Spec-920 — Intro y outro más cortos

**Estado:** APROBADA (usuario, 2026-12-31: «1. Sí · 2. Sí, pero ¿y si presentamos dos textos para que Lucas elija? · 3. Sí»). **T1 a T4 hechas en dev, sin commit; T5 hecha: espera que el usuario mire los videos.**
**Origen (usuario, 2026-12-31):** «dura mucho tanto el intro como el outro, ¿se puede planificar spec para reducirlo?»
**Toca:** Spec-610 (§3.3, lo que dice la Calabaza), Spec-830 y Spec-910 (sus tomas).

## 1. Qué pasa hoy (medido)

| | Palabras que se piden | «El monte prohibido» | Dura | Frases (tomas) | Se tarda en hacer |
|---|---|---|---|---|---|
| Intro | 50–80 | 63 palabras | 27,8 s de voz, 32,6 s de video | 7 | ~18 min |
| Outro | 100–140 | 120 palabras | 50,7 s de voz, 52,7 s de video | 12 | 34 min |

- Los otros dos relatos dan lo mismo: intros de 62 y 65 palabras, outros de 119 y 131. **El largo lo fija la consigna**, no la historia.
- La Calabaza dice **~2,4 palabras por segundo**, pausas incluidas.
- **El outro son cuatro piezas** (comentario, pulla al público, consejo y frase inquietante) y los tres ejemplos que lee la IA tienen ese largo: aunque se pida menos, tiende a copiarlos.
- **Las oraciones de más de 6 s (~14 palabras) se parten en dos tomas.** Un corte en medio de la oración, y el doble de trabajo.

## 2. Qué se quiere

| | Palabras | Dura | Frases | Se tarda en hacer |
|---|---|---|---|---|
| **Intro** | **25–35** | ~11 a 15 s de voz, ~16 a 20 s de video | 3 o 4 | ~9 a 11 min |
| **Outro** | **45–60** | ~19 a 25 s de voz, ~21 a 27 s de video | 4 o 5 | ~12 a 14 min |

El outro queda en la mitad y el intro casi. Entre los dos, de ~52 minutos de máquina a ~21–25.

### 2.1 Qué dice cada uno
- **Intro:** bienvenida con humor macabro · una pista del lugar o del título · presenta la historia. Una oración para cada cosa.
- **Outro:** un comentario irónico sobre lo que pasó · **una sola** broma · la frase inquietante, con una despedida corta. **La IA escribe dos versiones** (idea del usuario): una se ríe del público y la otra da un consejo. Lucas elige y le puede cambiar lo que quiera.
- **Oraciones de hasta 14 palabras:** cada una entra en una toma. Es una guía para la IA; si una sale más larga, se parte como hoy.

### 2.2 Cómo podrían quedar (muestra, para opinar)
**Intro de «El monte prohibido» (31 palabras, ~13 s):**
> Bienvenidos a la cripta... donde el café siempre está negro. Esta noche miramos de lejos un monte que conviene respetar. Hasta que alguien toma un atajo. Les presento... El monte prohibido.

**Outro (45 palabras, ~19 s):**
> La familia salió del monte rezando... pero una rama llegó hasta la cama. Conozco a algunos de ustedes: la guardarían de recuerdo. Si oyen ramas en la pared... no miren por la ventana. Tal vez el monte solo esperaba que ustedes llegaran primero. Buenas noches.

## 3. Cómo se hace
- **`config/video/presentador.yaml`:** los rangos nuevos, la forma del outro con tres piezas, la guía de oraciones cortas y **los tres ejemplos acortados** a 45–60 palabras (sin eso, el cambio de rango no alcanza).
- **El chequeo que ya existe** (`largo_intro`, `largo_outro` en `script_builder.py`) usa el rango nuevo, con su tolerancia, y pide de nuevo una vez si se pasa.
- **La pantalla «Lo que dice»:** cambia la ayuda («Unos 15 segundos» / «Unos 25 segundos») y, si el texto se pasa, una nota: «Quedó largo: ≈ 50 s. Lo ideal son unos 25. Acortalo antes de hacer la voz». No bloquea: Lucas decide.
- **Las dos versiones del outro** se ven arriba del texto como dos opciones; queda puesta la primera. Si Lucas cambió el texto a mano y pasa a la otra, se le pregunta antes. Se guardan en `calabaza.outros`; los paquetes de antes no traen y se ven como siempre.
- **El tope de la nota sale de la misma config** que lee la IA: un solo lugar.
- **La última frase del outro, siempre de lejos** (pendiente de la 910): los planos se cuentan desde el final, y el paso a los ojos que se apagan deja de saltar. Se incluye acá porque los outros se rehacen igual.

**No cambia:** los intros y outros ya hechos (sus videos se siguen bajando), el título y la cortina del intro (~5 s), los ojos del outro (~2 s), el ritmo de la voz, los movimientos.

**No entra:** un botón que acorte solo un texto ya escrito (Lucas lo edita, o «Volver a empezar» pide uno nuevo); acelerar la voz.

## 4. Decisiones para el usuario
1. **El largo:** intro ~15 s y outro ~25 s. *Recomendado.* Más corto (10 y 15 s) deja al outro sin lugar para la broma.
2. **El outro con una sola broma** (pulla o consejo) en vez de las dos.
3. **Los planos contados desde el final** en el outro.

## 5. Plan
| | Tarea | Se comprueba con |
|---|---|---|
| T1 | Config: rangos, forma, oraciones cortas y ejemplos acortados | tests de `presentador.yaml` (cada ejemplo cumple su propio rango) y snapshot `video_prompts.json` |
| T2 | Nota de «Quedó largo» y ayudas en «Lo que dice» | Vitest y E2E `calabaza-pasos` |
| T3 | Planos desde el final en el outro | tests de `movimientos.py`: alterna, y la última es de lejos |
| T4 | Medir: textos nuevos para tres relatos en dev (solo IA de texto, centavos) | todos en rango; el usuario lee los tres |
| T5 | Rehacer el intro y el outro de «El monte prohibido» en dev con esos textos (~25 min) | el usuario los mira; después Lucas (C6 de la 910) |

**Riesgo:** con menos palabras la IA puede quedar seca y perder el humor. Por eso T4 va antes de gastar placa.

## 6. T4 — los textos de tres relatos (2026-12-31)
Con GPT-5.6 Sol, sin guardar: **los 4 intros (23 a 28 palabras) y los 8 outros (41 a 53) que salieron pasaron el chequeo**, con oraciones de hasta 14 palabras: ninguna debería partirse en dos tomas.

**Aparte, sin arreglar:** «La conejita» tiene cada acto en un solo párrafo, y ahí el paquete del video falla seguido (2 de 4 intentos) por el reparto de imágenes y de lectura, no por estos textos. No se comprobó si ya pasaba antes.

## 7. T5 — «El monte prohibido» rehecho en dev (2026-12-31)
Con el OK del usuario a los textos «para las pruebas». Voz: intro 27,8 → **12,9 s**, outro 50,7 → **26,1 s**. 3 y 7 frases, ninguna partida, movimientos sin repetir. Los videos de antes quedaron en `tmp/920/antes/`. Aparecieron y se arreglaron:
- **Método:** un intro o un outro del método viejo pasa al muñeco si no le queda ninguna frase de antes (si queda alguna, sigue como estaba: esas tomas se cuidan).
- **Boca violeta:** en los planos de lejos el control medía la capa, porque el fondo con velas contaba como cabeza. Ahora busca el naranja fuerte. En 54 tomas: buenas ≤ 0,53; malas 2,1 · 9,5 · 13,1 · 18,9; `violeta_max: 1.0`. La primera toma del intro se rehizo por esto.
- **Título:** la cortina escribía también la fecha de la versión del relato («… · 2026-11-06 20:07»). Ya no.
