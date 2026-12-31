# Spec-940 — Eliminar una historia pide escribir su nombre

**Estado:** implementada; pase a producción aprobado (pedido del usuario, 2026-12-31: «además de la confirmación, la estrategia de GitHub, que te pide el nombre del recurso que vas a eliminar»).

## Decisiones
- **D1 — Dónde:** «Eliminar» en «Mis historias», lo único que borra un recurso entero desde la pantalla (con sus actos, relatos, miniatura y video). Borrar un personaje, un lugar o una opinión sigue con la confirmación común: es chico y se vuelve a cargar.
- **D2 — Cómo:** el diálogo muestra el nombre y un campo; el botón rojo está apagado hasta que coincide. No cuentan mayúsculas, acentos ni espacios de más: alcanza con haber leído qué se borra. «Enter» acepta solo si coincide; «Esc» cancela.
- **D3 — Un solo diálogo:** se usa `ForgeConfirm` con `typeName` (o `data-confirmar-nombre` junto a `hx-confirm`). Se fue el cartel aparte (`modal_confirm.ejs` y su ruta).
- **D4 —** El control está en la pantalla; la API borra igual sin nombre.

## Pruebas
`confirm-dialog.test.ts`, `gallery.view.test.ts` y `eliminar-historia.spec.ts` (E2E).
