# Miniaturas (Spec-790)

Todo lo que decide cómo se ven las miniaturas vive acá, fuera del código (D17):

- `arte.yaml`: las 4 plantillas (y las 4 composiciones de la casilla, Spec-840), los tonos por lugar y los números de cada paso. Lo valida `src/application/services/miniatura/arte.py` al arrancar.
- `prompts/<paso>.md`: un prompt por paso. `{descripcion}` lo llena el arnés con lo que separó la IA (en inglés y en positivo: con cfg 1 el «no» trae lo que se niega, D27).
- `workflows/<receta>/`: los grafos de ComfyUI, uno por tarea (D15).
- `referencias/`: miniaturas de Yael que la IA mira **solo para la luz** cuando escribe los prompts de la foto (Spec-820 S2).

## Cómo se arman las 4 (Spec-820)

Por plantilla, Python compone con la luz de Yael (la niebla clara, la figura en silueta, el halo detrás, los ojos y, si está escondida, un tronco delante) y arma una **guía de profundidad** (figura cerca, halo lejos, tronco lo más cerca). Z-Image saca **una sola foto** con `foto_controlnet` (`modos` de `arte.yaml`: respeta en las A, reinterpreta en C y B). Después Python ajusta niveles, `recortar` marca la figura en la foto y Python la despega (anillo de niebla) y le aplasta los reflejos (mate). El prompt de cada foto lo escribe la IA (`prompts/ia_foto_sistema.md`); sin IA o si nombra algo que se dibuja (`se_dibujan`), va `prompts/una_foto.md`.

## Con la casilla «Lo dibujé en el lugar donde va» (Spec-840)

Las 4 opciones son las `composiciones` de `arte.yaml` en vez de las plantillas:

- **Como la dibujaste** (respeta) y **más foto** (reinterpreta): la figura queda donde salió la pieza (Qwen ya respeta el lugar del boceto), cortada con la silueta del boceto (`en_su_lugar`: lo que la pieza inventó, como una pierna que queda detrás de la pared, se va). El escenario va sin espejo y la guía de la foto son **sus dos bocetos juntos** (`imagen.guia_bocetos`): la guía de profundidad de la 820 reacomodaba los interiores.
- **Parecida: otro ángulo / otra pose**: `reimaginar_escena` (Qwen con el escenario y el personaje ya hechos) arma otra escena, que **sigue el mismo camino** que las fieles: la criatura pasa por `foto_img2img` como la pieza del personaje, la IA escribe la foto mirando la escena y la guía son sus líneas grandes (`imagen.lineas_de_escena`). Con atajos (sin la luz, sin la foto del personaje, con los bordes crudos) quedaban muy por debajo (S2–S2c).
- «¿Qué está haciendo?» llega siempre a la IA (`accion`, en inglés y en positivo) y a cada prompt de la foto. Las luces cálidas solo se conservan dentro de la figura (`imagen.sin_calidos_afuera`).
- **Dónde va cada cosa (D18):** la IA marca cada cosa del boceto del lugar con una caja (`ia_ubicar.md`) y Python calcula izquierda, centro o derecha (`ubicacion` en `arte.yaml`). Esa lista es el escenario.
- **Después de la foto:** si el recorte no es la figura, vale la de la composición (D17); los ojos rojos se copian de la foto (D14) y las manchas naranjas toman el tono (D15, `retoque`).
- La guía de la IA se arma con `ia_foto_sistema.md` + `ia_foto_tomas_plantillas.md` o `ia_foto_tomas_en_su_lugar.md` (que también pide los `reimaginar_*`); sin IA, `reimaginar.md` con la `variacion` de cada composición.

## Cambiar el arte

1. Tocar `arte.yaml` o el prompt del paso.
2. `uv run pytest tests/unit/test_miniatura_imagen.py tests/unit/application/miniatura` (con `SNAPSHOT_UPDATE=1` si cambió un prompt a propósito).
3. Armar una tanda en dev. El personaje y el escenario se rehacen solos si cambió su prompt o su número (van en el hash de la pieza); si solo cambió el color o el tono, se recolorea sin GPU.

## Sumar o reexportar un workflow

Cada receta es una carpeta con:

- `workflow.api.json`: el grafo exportado de ComfyUI con «Export (API)».
- `params.yaml`: lo único que el código cambia del grafo, `nombre: { node, input }`. Las imágenes de entrada son `LoadImage` (el cliente las sube y pone el nombre); `prefijo` es el `filename_prefix` del `SaveImage`.
- `README.md`: de qué spike sale, modelos, parámetros y cuánto tarda en la RTX 3060.

Para reexportar: abrir `workflow.api.json` en ComfyUI, cambiar, «Export (API)» y verificar que los nodos de `params.yaml` sigan existiendo. Lo cuida `tests/unit/test_comfy_client.py::test_los_workflows_tienen_los_nodos_de_sus_params`. Una receta nueva se usa con `ComfyClient.correr("<receta>", valores, entradas, destino)` y se agrega a `tests/support/fake_comfy.py` si devuelve otra cosa que la imagen de entrada.

| Receta | Qué hace | Modelo |
|---|---|---|
| `boceto_a_imagen` | boceto → personaje o escenario | Qwen-Image-Edit 2511 + Lightning |
| `foto_img2img` | el personaje de Qwen → foto con flash (0,50) | Z-Image Turbo |
| `foto_controlnet` | el escenario de Qwen → foto de noche (0,75, con el boceto de guía a 0,6); y la foto única de cada opción (Spec-820: la composición + la guía de profundidad) | Z-Image Turbo + Fun ControlNet Union |
| `recortar` | la figura, lo importante del escenario o la figura en la foto final → máscara | BiRefNet |
| `reimaginar_escena` | Spec-840: el escenario y el personaje ya hechos → otra escena parecida («Parecida») | Qwen-Image-Edit 2511 + Lightning, dos referencias |
