# SPEC-860: Las miniaturas, siempre de noche y con niebla

**Fecha:** 2026-12-03
**Tipo:** SDD: spike corto de imagen (ComfyUI, modelos locales) y después cambio en «Miniaturas»
**Estado:** S0 corrida (2026-12-03); falta que el usuario y Yael elijan en el tablero
**Rama:** `feat/spec-860-siempre-de-noche` (desde `development`, se crea al pasar a PLAN)
**Cambia:** Spec-820 (el fondo de niebla blanca y la meta `p95 ≥ 180`) y los prompts de la 820 y la 840.
**Caso de prueba:** la conejita de Halloween (`15c4ead7-aa0f-4f35-9e1a-31bb007f8524`, dev, tanda 1).

## OBJECTIVE

Lo pidió el usuario (2026-12-03): toda miniatura muestra un lugar **con niebla y de noche, con muy poca luz**, sea cual sea el color o el tono elegido. La tanda de la conejita salió de día: la mansión blanca y el cielo claro.

La referencia son las miniaturas del canal (`scripts/research/790/insumos/canal_yt/`). Una es una conejita de Halloween: mansión casi negra, la calabaza es la única luz.

## 1. Qué pasó (medido)

Brillo de 0 (negro) a 255 (blanco). Las del canal llevan título blanco, así que sin él son más oscuras.

| Imagen | Brillo medio | Muy oscuro (< 40) |
|---|---|---|
| Canal, mediana de los archivos bajados | 34 | 74 % |
| Canal, mediana de las 40 más recientes | 49 | 64 % |
| Canal, la conejita de Halloween (`dW0nYhKpfqg`) | 39 | 72 % |
| Pieza «escenario» de la conejita | 11 | 98 % |
| La misma después de nuestra niebla (`fiel_comp`) | 57 | 47 % |
| «Como la dibujaste» final | 75 | 39 % |
| «Como la dibujaste, más foto» final | 88 | 31 % |
| «Parecida: otro ángulo» final | 71 | 50 % |
| «Parecida: otra pose» final | 44 | 65 % |

**La mansión ya estaba de noche. La aclaramos nosotros después, en cuatro pasos:**

1. `imagen.iluminar_fondo`: estira los claros de una imagen nocturna y los vuelve niebla casi blanca (gris 200).
2. Los prompts: las 4 de la conejita no dicen «night» ni «fog». `una_foto.md` pide «overcast day» y «bright fog». `ia_foto_sistema.md` pide un «fondo claro».
3. `imagen.controlar_luz`: estira hasta el blanco y vuelve a aclarar la niebla, sea cual sea la foto.
4. La Spec-820 ponía como meta un blanco fuerte (p95 ≥ 180). Copiaba a un solo caso claro: `peter_yael.jpg` (media 96).

## 2. Qué cambia

| # | Cambio | Dónde |
|---|---|---|
| C1 | Un texto fijo de noche y niebla, que el **código** suma a cada prompt de foto y de «Parecida». No depende de que la IA lo escriba | `prompts/noche.md` (nuevo), `textos.py` |
| C2 | Fuera lo que pide día o niebla brillante | `una_foto.md`, `ia_foto_sistema.md`, `ia_foto_tomas_*.md`, `reimaginar.md` |
| C3 | Si la IA nombra luz de día («daylight», «overcast day», «sunlight», «bright fog»), se reintenta una vez; si insiste, va el prompt fijo | `arte.yaml`, `textos.py` |
| C4 | La niebla de Python pasa a gris oscuro y no estira los claros | `luz.niebla`, `iluminar_fondo` |
| C5 | El ajuste final tiene un techo de brillo: puede oscurecer, nunca aclarar de más | `luz.control`, `controlar_luz` |
| C6 | Si la foto igual sale de día, se rehace una vez con otra semilla; si insiste, se baja con una curva. Ojos, velas y calabazas conservan su brillo | `arnes.py`, `imagen.py` |
| C7 | Las referencias que ve la IA son todas de noche: sale `peter_yael.jpg`, entra la conejita del canal | `config/miniatura/referencias/` |

La figura se sigue viendo: se separa con un borde fino de niebla apenas más clara y con sus propias luces. El fondo no se aclara para eso.

En un interior también es de noche: la niebla queda afuera, en la ventana.

## 3. Cómo sabemos que está bien

Medido en el JPG final, sin título:
- brillo medio ≤ 40 y muy oscuro (< 40) ≥ 65 % del cuadro;
- cielo y fondo, sin la figura: ningún área grande por encima de 110;
- la figura se distingue en 120 px de ancho.

Los números son la alarma. Deciden el usuario y Yael mirando.

## 4. El spike (S0)

1. Conejita y «El monte prohibido» (interior), con las piezas ya hechas. Las 2 fieles, 2 semillas cada una.
2. Tres niveles de niebla (gris 60, 85 y 110) para elegir.
3. Al tablero, al lado de la tanda de hoy y de la conejita del canal.

Después del OK: PLAN, TASKS e implementación. Al final, una tanda real en dev de la conejita, con las «Parecida».

## 5. Testing

Unitarios con imágenes sintéticas (un fondo de noche sigue de noche; una foto clara baja; los ojos y la calabaza quedan). Un test de que **toda** opción lleva el texto de noche, con IA y sin IA. Snapshot `thumbnail_prompts.json`. Después `make test`, `make lint` y `make dev-status`.

## 6. Boundaries

- **Siempre:** imágenes solo con modelos locales; prompts en positivo; respaldar el registro `thumbnail` antes de cargar una tanda a mano.
- **Preguntar antes:** tocar `src/` o `config/` (hasta el OK del spike), prod, modelos nuevos.
- **Nunca:** pisar la tanda 1 de la conejita.

## 7. Decisiones

- **D1 (usuario, 2026-12-03):** se corrió la prueba con el texto de noche, la niebla gris y sin estirar los claros.
- **D2 (usuario):** en Halloween el naranja sale solo de la calabaza y de lo que ella alumbra.
- **D3 (usuario):** siempre de noche, aunque Yael escriba «de día».

## 8. S0: resultados (26 fotos, ~79 s cada una)

- Coneja: brillo medio 26–35 (antes 75–88) y 66–83 % muy oscuro. Todas cumplen la meta y en ninguna hizo falta oscurecer después (la curva de C6 quedó en 1,0).
- El monte (interior): 14–19, demasiado oscuro en los tres niveles. Con un piso de brillo en Python (S0b, multiplica, sin placa) sube a 23–24.
- La figura clara (máscara blanca) se lee mejor clara que en silueta: con fondo oscuro, la silueta se pierde.
- En «Parecida» y las plantillas sin casilla no se probó todavía.
- Propuesta: niebla 110, piso de brillo y figura clara cuando la descripción es clara. Elige el usuario con Yael.

## 9. S1: la niebla que se ve (2026-12-03)

- **D4 (usuario):** le gusta la claridad del nivel «bastante» (110), pero en S0 no hay niebla: pide algo como humo o una nube clara. «dark grey fog» salió como penumbra pareja; S0 no cumplía el pedido.
- Tres formas sobre 110: a = la hace la foto (composición con bancos + prompt «pale mist … like smoke»), b = capa de Python, c = las dos. La (a) da humo real en la conejita; (b) se nota poco.
- La meta de brillo de §3 (media ≤ 40) no vale con niebla: la conejita queda en 48–49 (a); se revisa al elegir.
- Pendiente: en el interior se ve poco; en «más foto» (a, c) sale humo de la cabeza de la nena.

## 10. S2 y decisiones (2026-12-03)

- **D5 (usuario):** la niebla es la **B** (Python, después de la foto), igual de espesa. No usa la placa: se puede rehacer al recolorear.
- **D6 (usuario):** en un interior entra por la ventana. S2: sale de la ventana, cae por el alféizar y se pierde en el piso; sobre la figura, solo un velo (12 %). Brillo medio 30–31. La caja de la ventana fue a mano.

## 11. PLAN (falta el OK del usuario)

1. Prompts: `noche.md` sumado por el código; fuera «día» y «niebla brillante» (C1–C3).
2. Antes de la foto: niebla base gris 110, sin estirar claros; figura clara si lo es (C4).
3. Después: sin estirar a blanco, piso (28) y tope (≤ 50 con niebla), bancos de niebla (exterior) o desde la ventana (interior). Reemplaza C5–C6.
4. La caja de la ventana: la de `ubicar` (D18). Sin caja: niebla solo al ras del piso.
5. Halloween: el naranja sale de la calabaza (D2).
6. Referencias nocturnas (C7).
7. Probar las «Parecida» y las 4 plantillas sin casilla, tests, y una tanda real en dev.

## 12. Implementación (2026-12-03)

Hecho el plan 1–6, con tests (1442 del Core, 527 de Vitest). La figura clara se detecta midiendo la pieza (percentil 75 ≥ 75), sin IA. Dónde entra la niebla: `interior` (lo dice la IA de los textos) y `ventana` (la caja más grande de `ubicar`). Tanda 2 de la conejita en dev, con las «Parecida». Falta: mirar las tandas del monte y de Peter, commit, PR y deploy.

Tandas reales (2026-12-03): monte 3 y Peter 21, completas por el sitio y con título. Sin casas en Peter y sin criatura repetida en el monte. Queda visto y sin arreglar: ojos apagados en «otra pose» del monte; en «Manda el lugar» de Peter la figura parece una persona. Falta el OK del usuario para PR y deploy.
