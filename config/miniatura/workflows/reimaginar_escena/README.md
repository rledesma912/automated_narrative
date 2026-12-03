# reimaginar_escena

Spec-840 (S2): **«Parecida»**. Qwen-Edit 2511 recibe dos fotos, el escenario ya hecho y el personaje ya hecho, y arma **otra escena parecida**: el mismo personaje haciendo lo mismo, con otra toma («otro ángulo», «otra pose»). Es una sola tarea por llamada (Spec-790 D15). La escena que sale **no es la miniatura**: se usa como un boceto nuevo y sigue el mismo camino que «Como la dibujaste» (foto del personaje, la luz, la foto guiada por sus líneas, el mate y el color, S2d).

- **Plantilla de origen:** la de `boceto_a_imagen` (Qwen-Image-Edit 2511 de Comfy-Org, con la LoRA Lightning de 4 pasos). Tiene un `LoadImage` más (nodo 17), escalado con `FluxKontextImageScale` (18), y entra como `image2` en los dos `TextEncodeQwenImageEditPlus` (9 y 10).
- **El orden importa:** `image1` es el escenario, que define el tamaño del latente (16:9); `image2` es el personaje sobre gris (`imagen.sobre_gris`). El pedido los nombra así: «The creature from image 2 … in the place from image 1 …».
- **Modelos** (todos Apache-2.0): los mismos de `boceto_a_imagen`.
- **Medido en la RTX 3060** (S2, 2026-12-01): ~140 s dentro de la tanda; el mismo pico de VRAM que `boceto_a_imagen` (~10,5 GB).
- **El pedido** lo escribe la IA (rol `miniatura`, `ia_foto_tomas_en_su_lugar.md`, campos `reimaginar_*`); sin IA, `prompts/reimaginar.md` con la `variacion` de `arte.yaml`.
- **Lo que no funcionó:** pedir la toma «desde afuera hacia adentro» (Qwen dejó la cámara adentro).
