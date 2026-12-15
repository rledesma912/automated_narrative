# sam3_texto

Spec-890: **recorta una cosa del boceto del lugar por su nombre** («tent wall», «tree trunk»), todas las que haya, como una máscara. Con eso se arma la lámina numerada en la que la IA elige qué tapa a la figura (P1, ronda 4). Funciona con tinta y con lápiz fino.

- **Modelo:** `checkpoints/sam3.1_multiplex_fp16.safetensors` (SAM 3.1 de Meta, empaquetado por Comfy-Org, 1,7 GB; licencia SAM). Nodo nativo `SAM3_Detect`.
- **Umbral:** 0,4. Refinamiento: 2 pasadas.
- **Medido en la RTX 3060:** unos segundos por cosa, ya cargado.
