# klein_bocetos

Spec-890: **la foto de la miniatura**. FLUX.2 Klein 4B recibe dos referencias: la composición de la autora (sus dos bocetos juntos, sin las partes de la figura que quedan tapadas) y la figura ya hecha. Saca la foto en un paso, respetando el encuadre, el punto de vista y el tamaño de su dibujo. Sale de la ronda 6 del juez y de P1–P3 (`scripts/research/890/`, spec §9–§11).

- **Modelos** (Apache-2.0):
  - `diffusion_models/flux-2-klein-4b.safetensors` (destilado: 4 pasos, cfg 1);
  - `text_encoders/qwen_3_4b.safetensors` (tipo `flux2`);
  - `vae/flux2-vae.safetensors`.
- **Salida:** 1344 × 768; el arnés la lleva a 1280 × 720.
- **Medido en la RTX 3060:** ~25–30 s por foto ya cargado.
- Sin LoRA: Anything2Real para Klein no cambiaba nada (H4).
