# Spec-980 — «Ideas»: el anotador

**Estado:** aprobada (usuario, 2027-01-01), construida en dev (2027-01-01); falta que la prueben Yael y Vale.

## 1. Para qué
Las ideas de relatos se pierden o quedan repartidas. Hace falta un lugar para anotarlas en el momento, ordenarlas y ver cuál sigue. **Es un organizador que manejan Yael y Vale: no usa IA y no cuesta nada.**

La sinopsis la arman afuera, con la IA que elijan: les da más variantes. «Ideas» cubre el antes (de la ocurrencia al esbozo) y el después (de la sinopsis a «Tu idea»).

Reemplaza lo pensado el 2026-12-16 (entrega `ideas-de-terror-la-seccion`): de ahí quedan los niveles, la hoja para llevar y la vuelta a «Tu idea».

## 2. El recorrido
1. **Anotar.** Arriba de todo, un campo, «¿Qué se te ocurrió?», y «Guardar». Una línea alcanza. La idea entra en «Está verde».
2. **Ordenar.** Tres columnas: «Para contar ya» · «Tiene algo» · «Está verde». La tarjeta se arrastra entre columnas y dentro de cada una.
3. **Darle forma.** Al abrir la tarjeta: la idea, cuatro preguntas opcionales y las pistas (§4).
4. **Llevarla.** «Copiar la idea» deja en el portapapeles la idea y lo respondido, listo para pegar afuera.
5. **Traerla.** Se pega la sinopsis en «¿Cómo quedó la sinopsis?» y «Empezar el relato» crea la historia y abre «Tu idea» con «¿De qué trata?» completo.

## 3. Decisiones
- **D1 — Sin IA.** Ningún job, ninguna llamada y ningún texto escrito por un modelo. Lo cuida un test.
- **D2 — Una sola lista, sin cuentas ni nombres.** Vale el último cambio.
- **D3 — Lo único obligatorio es la idea.** Las preguntas nunca frenan: ni para mover, ni para copiar, ni para empezar el relato.
- **D4 — Los puntos de referencia.** Cuatro preguntas, en `config/ideas.yaml` para cambiarlas sin tocar código (cada una con un `id` estable; si se saca una, lo respondido se conserva):
  - ¿A quién le pasa?
  - ¿Qué es lo raro?
  - ¿Qué es lo que da miedo de verdad?
  - ¿Qué la hace distinta?

  La tarjeta muestra cuántas están respondidas («2 de 4»). Es una ayuda, no una nota.
- **D5 — El nivel lo ponen ellas.** El sistema nunca mueve una tarjeta ni sugiere un nivel.
- **D6 — Mover sin arrastrar.** En el celular y con teclado, la tarjeta trae botones para cambiar de nivel, subir y bajar. Sin dependencias nuevas.
- **D7 — Copiar.** Solo lo que escribieron ellas, con las preguntas respondidas. No agrega instrucciones para la IA de afuera.
- **D8 — Empezar el relato.** Pide la sinopsis. La historia nace como un borrador común: la sinopsis va entera a «¿De qué trata?» y el título es el comienzo de la idea, para cambiar en «Tu idea». No arranca ninguna IA. Crear la historia y enlazarla es una sola operación: un doble clic no crea dos.
- **D9 — «Ya son relatos».** Una idea con historia sale de las columnas y queda abajo, plegada, con el link. Si se elimina la historia, la idea vuelve a su nivel con la sinopsis intacta. Si la historia se empezó por otro lado, «Ya es un relato» deja elegirla de la lista; «Volver a la lista» deshace el enlace.
- **D10 — Borrar.** Un tacho, con la confirmación de siempre (`ForgeConfirm`), también en las que ya son relatos. Borrar la idea no toca la historia.
- **D11 — Guardado.** Anotar es con botón. Lo de adentro de la tarjeta se guarda solo, como en el asistente.
- **D12 — Los topes.** La idea y cada respuesta, 2 000 caracteres; la sinopsis, los 20 000 de «¿De qué trata?». Pasado el tope se avisa; nunca se corta en silencio.

## 4. Las pistas, sin IA
Dentro de la tarjeta, como notas chicas. **Informan; no frenan ni puntúan.**
- **«Se parece a…»** (hasta 3, con link): palabras importantes en común con las historias (título y «¿De qué trata?») y con las otras ideas. Pesa más una palabra rara que una que está en todas. Dice cuáles comparten («las dos tienen: *cementerio*, *cuidador*»), para que se juzgue de un vistazo. Con menos de 3 palabras en común no dice nada.
- **«Esto ya se usó mucho»:** los `hechos` de `config/recursos_gastados.yaml` (Spec-680).

**Límite conocido:** compara palabras, no significados. La misma historia contada con otras palabras no aparece. La pantalla no promete «es original»: si no encuentra nada, no muestra nada.

## 5. Dónde va
- En el menú, grupo «Escribir»: **«Ideas»**, primero. URL `/ideas`. El inicio sigue con sus tres puertas.
- La tarjeta se abre en la misma página, en un panel.
- En el celular el menú del sitio arranca plegado (en todas las páginas, si nadie eligió otra cosa): abierto ocupaba media pantalla.

## 6. Datos y API
- **Tabla nueva `idea`:** `id`, `texto`, `respuestas` (JSON por id de pregunta), `sinopsis`, `nivel` (`ya` | `algo` | `verde`), `orden`, `story_id` (FK, `ON DELETE SET NULL`), `created_at`, `updated_at`. Se crea sola en `init_db()`; no toca las tablas que hay, así que producción no necesita rehacer la base.
- **`/api/v1/ideas`:** `GET` (lista y preguntas), `POST`, `PATCH /{id}`, `PUT /{id}/lugar` (nivel y posición), `DELETE /{id}`, `GET /{id}/pistas`, `POST /{id}/historia` (crea; 409 si ya tiene una), `PUT /{id}/historia` (enlaza una que existe, o ninguna).
- Los mensajes, en `core_messages.yaml` (Spec-620).

## 7. Afuera de esta spec
Opinión o puntaje de la IA, leyendas o historias de internet, cara a cara, votos, cuentas, adjuntos, etiquetas y buscador. Se suman solo si los piden después de usarlo.

## 8. Tareas
- [x] **T1 — Core:** tabla, repositorio, API y crear la historia desde la idea. Tests: orden al mover, doble clic, borrar la historia devuelve la idea.
- [x] **T2 — Pistas:** parecido y recursos usados. Se prueba con las historias reales en la PC, sin subir esos textos al repo, y se ajusta el mínimo para que no avise de más.
- [x] **T3 — Pantalla:** anotar, columnas, arrastre y botones, panel, copiar, empezar el relato. Vitest y E2E en Firefox, también en ancho de celular.
- [x] **T4 — Cierre:** `CLAUDE.md`, dev en verde y a probar en `https://storymaker.test/ideas`.

**Medición de T2** (29 historias reales, en la PC): con el comienzo de cada historia como idea, la encuentra en 26 de 29 y da 5 parecidos de más. De 7 ideas inventadas, la del bosque con una criatura encontró dos de las tres de wendigos y otra historia de bosque; la de la conejita y la del taxista también encontraron las suyas; las otras cuatro no dieron ningún aviso.

## 9. Está bien si
1. Anotar una idea lleva un campo y un botón.
2. Se recorre de la ocurrencia a «Tu idea» sin escribir nada dos veces.
3. Se usa entera desde el celular.
4. No hay ninguna llamada a una IA en todo el recorrido.
5. Yael y Vale la entienden sin que nadie les explique.

## 10. Decidido
- Se sale con estas cuatro preguntas; se cambian según lo que pidan Yael y Vale al usarla (usuario, 2027-01-01).
