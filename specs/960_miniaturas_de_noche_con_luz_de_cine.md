# Spec-960 — Miniaturas de noche con luz de cine, que cuentan la idea de la autora

**Estado:** aprobada (usuario, 2026-12-31: «sí, construí la 960 completa y dejala en dev»). C1–C5 hechos en dev; falta el pase a producción.
**Reemplazado por la 970:** D10 (las libres y la mirada de la IA), D12 (el control, ahora también de manos) y D14 (lo que la tapa). Siguen la noche, la luz, el color, «La escena» y «Para editar».
**Pedido (usuario, 2026-12-31):** las miniaturas no salen atractivas, «muy oscura y parece toda una mancha». «El 98 % de las imágenes tienen que ser de noche, con luces tenues de luces débiles, velas o la luna, pero que tengan una luz artificial falseada que permita entender bien la composición y el personaje.» «Seguramente sea un patrón requerido siempre.»

**Ampliación (usuario, mismo día):** «¿eso le llega al prompt o como idea a la generación?»; «un par de imágenes más que no sean completamente igual a su boceto pero que respeten el sentido o idea buscada»; «que le dejemos también la imagen con luz para que ella la lleve y la edite».

## 1. Qué pasa
El modelo alcanza; fallan el pedido y el color.
- **El pedido** dice «very low light» y «deep blacks», no pide que la figura se lea ni nombra texturas. «Desde atrás» pide directamente «a dark silhouette».
- **El color** apaga más: el tono azul lleva los medios a [52, 86, 108]. En «Los excursionistas» las zonas claras (p95) pasan de 61 a 46; en el canal rondan 201 (contando el texto).
- **La idea no llega.** `ia_lugar.md` le prohíbe a la IA hablar de la luz y del cielo: «es una noche oscura» se pierde. Qué da miedo y de qué trata la historia no se le pasan. Con la casilla, las 4 opciones son el mismo dibujo con otra semilla.

## 2. Decisiones
- **D1 — Siempre de noche.** Cielo negro en todas las luces, sin opción de día.
- **D2 — Dos luces en cada foto.** La que se justifica (la que elige Yael: noche, luna, desde atrás, una luz cerca) y **un relleno disimulado, sin fuente a la vista**, que deja leer la figura. El relleno va siempre: no se elige ni se pregunta.
- **D3 — Detalle.** El pedido nombra texturas reales de la figura y del lugar. La IA que ya escribe el lugar suma dos o tres detalles **de lo que está dibujado o descripto** (corteza, costuras, vetas); no inventa objetos.
- **D4 — El color no apaga.** Tono más suave y contraste al final (negros abajo, claros arriba). Es color sobre toda la foto: Python sigue sin retocar zonas. Los acentos cálidos (velas, lámparas, ojos) se conservan.
- **D5 — «Desde atrás» deja de ser silueta:** borde de luz por detrás, más el relleno de D2.
- **D6 — Una sola figura.** El pedido dice una cabeza y dos brazos.
- **D7 — Fuera de esta spec:** lo que queda detrás de una tela y se ve como sombra. Necesita que alguien marque por dónde pasa la línea; hoy «lo que tapa» recorta esa parte y desaparece. Va en la spec siguiente. Lo que se aprendió: la composición tiene que llevar la tela más clara de ese lado con la sombra pintada, la referencia de la figura solo las partes visibles, y el pedido, qué mano hace qué.

- **D8 — La escena, entendida.** Una llamada de texto lee **todo junto** (los dos bocetos, los tres textos y la premisa de la historia) y devuelve, en castellano, qué entendió y qué da miedo, y, en inglés, el ambiente. El ambiente entra en el pedido de **todas** las fotos. Lo que dibujó y escribió la autora manda sobre la historia.
- **D9 — Yael lo puede corregir.** Sus campos quedan igual. Se suma un solo panel, «La escena», con lo que entendió la IA, editable. No es obligatorio: si no lo tocó, se escribe solo al armar. Si lo corrige, manda lo suyo.
- **D10 — Las cinco (corregida con sus votos).** 2 de su dibujo; 2 **libres** que parten de sus dos bocetos juntos, más cerca y espejada (así no se pierden la pose ni lo que la tapa); y la mirada muy de cerca de la IA (la que gustó en tres de cuatro). Salen la toma de lejos y la de la niebla.
- **D12 — Una sola criatura.** SAM 3 busca las cabezas (`head:4`) en cada foto; con una de más, se repite con otra semilla (hasta 3 intentos). Acertó en las 14 probadas.
- **D13 — De noche como el canal.** La vara son las 131 miniaturas de Yael (lo típico: 18 % de la foto iluminada, 66 % casi negra). `imagen.de_noche` deja la luz en la figura y apaga el resto, sin GPU.
- **D14 — Lo que la tapa se dice.** Lo que la IA eligió como delante de la figura solo se recortaba del dibujo; ahora también va en el pedido (`oculto.md`), en todas las fotos.
- **D11 — «Para editar».** De cada foto se baja: terminada, con su color natural y **más clara** (la terminada con un 35 % de la misma foto iluminada encima; a pedido, ~30 s). La iluminada pareja no va (votada «no va»). Las claras nunca son una opción: «la ambientación será 98 % de las veces una escena DE NOCHE».

Sin dependencias nuevas ni cambios de esquema (los datos van en el JSON de `thumbnail`).

## 3. Prueba (sin tocar el sitio)
Mismos bocetos, figura y modelo; ~27 s por foto. Brillo de las zonas claras (p95), hoy → nueva:

| Historia | Hoy | Nueva | Mirándola |
|---|---|---|---|
| Los excursionistas (composición a mano, D7) | 47 | 166 / 152 | Calavera, garras y sombra en la tela, claras |
| El halloween de Peter | 39 | 129 / 103 | Muy bien en 2; en 1 de 3 salieron **dos cabezas** (la misma semilla falló dos veces, también con D6) |
| El monte prohibido | 60 | 120 | El cuarto, muy bien; la figura sigue bastante oscura contra la ventana |
| El hombre búho | 138 | 91 | Antes lo claro era el cielo y la figura una mancha; ahora se le ve la cara. El cuerpo, poco |
| Los regalos de Navidad | 77 | 146 | Muy bien |

A veces aparece la luna aunque no esté dibujada. Las semillas de «Hoy» y «Nueva» no son las mismas.

**La idea y las tomas (Los excursionistas, una semilla):** GPT-5.6 entendió la escena, incluida la sombra afuera. De las tres tomas, «La entrada cede» sirve; en «Debajo de las astas» aparecen cráneos en el piso y el cuerpo parece un disfraz; en «Ya está adentro» la figura queda de costado. En las tres la figura sale más chica que en el boceto: el pedido tiene que exigir que ocupe el cuadro. **Con luz:** coincide con la original (sin corrimiento medible, pasos de 2 px); en lo muy oscuro el modelo completa el detalle, no lo recupera.

## 4. Plan
- [x] **C1** Pedido: `foto_klein.md` y `luces` en `arte.yaml` (D1, D2, D5, D6) y los detalles en `ia_lugar.md` (D3). Snapshot `thumbnail_prompts.json`.
- [x] **C2** Color: tonos y contraste en `arte.yaml` + `imagen.py` (D4), con pruebas. Halloween conserva su regla. Las tandas guardadas no cambian hasta que se recoloreen.
- [x] **C3** La escena (D8, D9): la llamada, el panel y el ambiente en el pedido.
- [x] **C4** Las dos tomas propias (D10) y «Para editar» (D11).
- [x] **C5** Medir: 5 historias × 2 semillas contra lo de hoy, con la misma semilla y rúbrica (noche, se entiende la figura, detalle, manos y cabezas). Mirar aparte figuras negras y «dos cabezas». Al tablero.
- [ ] **C6** Con OK de Yael y del usuario, a producción.

## 5. Resultado (dev, 2026-12-31)
Seis historias, misma semilla, figura y composición que la tanda anterior; ~2,5 min por tanda si se reusa la figura. p95, antes → ahora: Los excursionistas 47 → 106–148; El monte prohibido 60 → 117–146; Peter 39 → 141–159.

Lo que se corrigió mirando:
- **Cráneos y cuernos sueltos en el piso:** el pedido los nombraba cuatro veces. La figura se describe una sola vez; el ambiente habla solo del lugar y las tomas dicen «the figure», «its head».
- **Dos cabezas y tamaño equivocado (La conejita):** la composición estaba enterrada en el medio del pedido. Va al principio, con «its head exactly where the drawn head is».
- **Halo de neón:** «a thin pale edge» en el contorno. Ahora se pide que lo de atrás sea apenas más claro.

Límites: la luna aparece aunque no esté dibujada (en una, dos lunas); el pelaje negro sobre fondo negro sigue siendo oscuro; `A_izq` da poses raras si el boceto mira para el otro lado; lo que tapa se elige por voto y en la carpa cortó un cuerno y una mano; El hombre búho («Desde atrás») y Los regalos se probaron sin la escena ni las tomas, porque se terminó el crédito de OpenAI.

## 6. Segunda vuelta (2026-12-31)
La primera versión se rechazó: «tienen todas muchísima luz». Se había medido que lo claro brillara, no cuánto de la foto quedaba iluminado, ni se comparó con el canal. Las primeras libres se hicieron con un pedido a mano, sin sus bocetos juntos ni lo que la tapa: el wendigo salió parado, el del monte repetido y el de Peter atravesando el árbol. D10 y D12–D14 salen de ahí.

Queda para probar aparte: un mockup 3D de la criatura para girar la cámara (propuesta del usuario).
