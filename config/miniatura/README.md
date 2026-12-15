# Miniaturas (Spec-790, Spec-890)

Todo lo que decide cómo se ven las miniaturas vive acá, fuera del código (D17):

- `arte.yaml`: las 4 plantillas, las 4 composiciones de la casilla, la quinta con niebla, las luces, lo que tapa, los tonos y el texto. Lo valida `src/application/services/miniatura/arte.py` al arrancar.
- `prompts/<paso>.md`: un prompt por paso. Los modelos de imagen dibujan todo lo que se nombra: en positivo (D27).
- `workflows/<receta>/`: los grafos de ComfyUI, uno por tarea (D15).

## Cómo se arma una tanda (Spec-890)

1. **Los textos** (`ia_sistema`, `ia_pedido`, `ia_lugar`): cómo es la figura, qué hace y desde dónde se ve el lugar.
2. **La figura** (`personaje`, `fotografiar_personaje`): boceto → imagen → foto → recorte.
3. **Lo que tapa** (`ia_nombrar`, `ia_elegir_tapa`): la IA nombra, SAM 3 recorta, la IA elige por mayoría.
4. **La foto** (`foto_klein`): los dos bocetos juntos, sin lo tapado, y la figura hecha → Klein. Una por opción, y la primera repetida con un poco de niebla (`con_niebla`).
5. **El color**, en Python. La foto no se retoca.

## Cambiar el arte

1. Tocar `arte.yaml` o el prompt del paso.
2. `uv run pytest tests/unit/test_miniatura_imagen.py tests/unit/application/miniatura` (con `SNAPSHOT_UPDATE=1` si cambió un prompt a propósito).
3. Armar una tanda en dev. La figura y lo que tapa se rehacen solos si cambió su prompt o su número (van en su hash); si solo cambió el color o el tono, se recolorea sin GPU.

## Sumar o reexportar un workflow

Cada receta es una carpeta con:

- `workflow.api.json`: el grafo exportado de ComfyUI con «Export (API)».
- `params.yaml`: lo único que el código cambia del grafo, `nombre: { node, input }`. Las imágenes de entrada son `LoadImage` (el cliente las sube y pone el nombre); `prefijo` es el `filename_prefix` del `SaveImage`.
- `README.md`: de qué spike sale, modelos, parámetros y cuánto tarda en la RTX 3060.

Para reexportar: abrir `workflow.api.json` en ComfyUI, cambiar, «Export (API)» y verificar que los nodos de `params.yaml` sigan existiendo. Lo cuida `tests/unit/test_comfy_client.py::test_los_workflows_tienen_los_nodos_de_sus_params`. Una receta nueva se usa con `ComfyClient.correr("<receta>", valores, entradas, destino)` y se agrega a `tests/support/fake_comfy.py` si devuelve otra cosa que la imagen de entrada.

| Receta | Qué hace | Modelo |
|---|---|---|
| `boceto_a_imagen` | boceto → personaje | Qwen-Image-Edit 2511 + Lightning |
| `foto_img2img` | el personaje de Qwen → foto con flash (0,50) | Z-Image Turbo |
| `klein_bocetos` | sus dos bocetos juntos + la figura hecha → la foto de la miniatura | FLUX.2 Klein 4B |
| `sam3_texto` | una cosa del boceto del lugar, por su nombre → máscara | SAM 3.1 |
| `recortar` | la figura → máscara | BiRefNet |
