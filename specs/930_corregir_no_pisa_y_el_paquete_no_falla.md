# Spec-930 — «Corregir» no pisa otros relatos y el paquete del video no falla por detalles

**Estado:** APROBADA e implementada (usuario, 2026-12-31: «arreglá las tres cosas para que nunca vuelva a fallar y pasalas a prd»; y sobre «Corregir»: «¿no se resuelve con componentes tradicionales, o sea botones de guardar?»).

## 1. «Corregir el relato» escribía en otro relato
**Qué pasó:** con hx-boost, `corregir-relato.js` se ejecutaba en cada visita y los listeners de la anterior seguían vivos, con su relato. Lo escrito se guardaba solo en todos los relatos abiertos para corregir en esa pestaña. En producción, dos relatos quedaron con el texto de un tercero. Se reprodujo en un E2E.

**Decisiones**
- **D1 — Un botón, no guardado automático (usuario).** «Guardar los cambios» guarda los actos que cambiaron en el relato que se ve. Apagado si no hay cambios; «Hay cambios sin guardar» a la vista; irse sin guardar se pregunta. El asistente sigue guardando solo: sus listeners se ponen una sola vez y cada formulario lleva su historia.
- **D2 — Los listeners, una sola vez** (`window.ForgeCorregir`), y a «Corregir» se entra con una carga completa (`hx-boost="false"`).
- **D3 — El Core no pisa a ciegas.** `PUT …/acts/{n}` exige `base`: lo que la página cree que hay guardado. Si no coincide, 412; si falta (una pestaña con el código de antes), 422. Los dos piden copiar lo escrito y recargar.
- **D4 — De a un guardado por vez** (`asyncio.Lock`): guardar es leer el relato, cambiar un acto y escribirlo entero, y dos a la vez se pisaban.
- **D5 —** `hx-history="false"`: «Atrás» trae lo guardado, no la copia vieja del navegador.

## 2. Los párrafos pegados
13 de los 27 relatos de producción separan los párrafos con un solo salto. Para el Core cada acto era un párrafo; la IA veía tres o cuatro, y el paquete no cerraba (o salía con 3 imágenes).
- **D6 —** Un salto simple es párrafo nuevo si lo de antes cerró la oración, si sigue un diálogo o si alguna de las dos líneas es un separador. Una oración partida al medio sigue siendo un párrafo. Regla en `narrative_acts.normalize` y `parrafosDe` (front), con los mismos casos (`tests/fixtures/video/parrafos_casos.json`).
- **D7 —** La Voz guarda los párrafos ya separados. Los relatos viejos no se tocan: se leen bien.
- El `.md` para el TTS queda como estaba.

## 3. El paquete se tiraba entero por un detalle
- **D8 —** Una frase para remarcar mal copiada se saltea. Era la causa de 7 de las 8 fallas medidas con los párrafos ya separados.
- **D9 —** Desde el segundo intento, `VideoScriptBuilder.repair` acomoda sin IA los rangos (huecos, pisadas, párrafos o actos que no existen) y acepta un momento de más o un texto largo, que se ven y se cambian en la página.
- **D10 —** Hasta tres intentos. Si ninguno alcanza, se toma el que menos problemas tuvo y se acomoda como se pueda: a un prompt que pide una persona se le saca esa parte (si no queda nada, va el lugar), lo numerado de corrido se reparte por orden, un acto sin bloques queda en uno solo y un acto sin imágenes toma la del más cercano. Falla solo si la IA no manda ninguna imagen, o si no atiende. Un test lo prueba con 500 respuestas al azar.

## 4. El tope de gasto no es «saturada»
OpenAI manda el tope de gasto de la cuenta como 429 con `type: insufficient_quota`. Se mostraba «está saturada, probá en unos minutos». Ahora dice que es el crédito o el tope.

## 5. Datos
Los dos relatos pisados se restauran desde `macro_beat` (el texto que escribió la IA), con una copia de la base antes.
