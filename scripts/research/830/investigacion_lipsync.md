# Spec-830: cómo se resuelve el lip sync (investigación, 2026-12-05)

Búsqueda en internet sobre LTX-2.3 con audio, herramientas de lip sync abiertas y bocas de personajes no humanos. Nada de esto se probó todavía.

## 1. Lo que más nos toca: nuestro grafo de LTX

- **El audio fijo podría estar frenando la boca.** La guía de Mickmumpitz (LTX 2.3 VID2VID Lip Sync) dice que fijar el audio con `SetLatentNoiseMask(0)` «cierra una compuerta dentro del modelo» y que sin su nodo `AudioTimestepOverride` (pack ComfyUI-Mickmumpitz-Nodes) «no hay movimiento de labios». Nosotros fijamos el audio así (nodos 11–12). La plantilla oficial de Comfy hace lo mismo y sin ese nodo, y nuestra boca se mueve: puede que la compuerta quede **entreabierta** y por eso se mueva poco. Una sola fuente, sin verificar.
- **Lo que difiere de la plantilla oficial** (`video_ltx2_3_ia2v` en comfy.org):
  - sampler `euler_ancestral_cfg_pp` (1.ª pasada) y `euler_cfg_pp` (2.ª); nosotros usamos `euler`;
  - primera pasada a 1280 × 720; nosotros a 416 × 224 (por los 12 GB);
  - LoRA destilada `distilled-lora-384` a 0,5; nosotros `distilled_1.1_lora_dynamic_fro09` a 0,5.
- **La boca necesita tamaño:** Mickmumpitz usa el camino normal cuando la boca tiene **≥ ~80 px de alto**; si no, recorta la cara, la genera y la vuelve a coser (`InpaintCropImproved` / `InpaintStitchImproved`). En nuestra primera pasada la boca del primer plano mide ~43 px y la del plano medio, menos.
- **La fuerza de la imagen inicial:** más baja = más movimiento, más alta = más parecido (RunComfy; Mickmumpitz usa `image_noise` 0,5: «más bajo traba la fuente y la boca no se puede mover»). Nosotros: 0,7 en la primera pasada y 1,0 en la segunda.
- **Otros consejos repetidos:** cámara quieta (la cámara compite con la señal de la boca), cara de frente y sin sombra en la boca, «talking/speaking» en el prompt, pausas entre frases (la boca vuelve a reposo), voz limpia normalizada a −1 dB de pico, CFG bajo (1).

## 2. Re-sincronizar después (video → video)

- **Mickmumpitz VID2VID con LTX 2.3:** toma un video ya hecho y regenera **solo boca y mentón** (máscara de DWPose agrandada 40 px); el resto queda igual. Con DWPose, que busca puntos de una cara humana: con la calabaza probablemente no encuentre la boca, pero la máscara se puede dar a mano (la boca está siempre en el mismo lugar de la cabeza).
- **LatentSync 1.6** (calidad, 512², ~18 GB: no entra; la 1.5 pide ~8 GB) y **MuseTalk** (rápido, 256², licencia MIT): pensados para caras humanas; dependen de detectar la cara.
- **OmniSync** (NeurIPS 2025) dice funcionar con personajes estilizados y no humanos, pero no encontré código ni pesos publicados, y otro grupo (UniSync) dice que falla con dibujos.

## 3. La vía clásica de la animación

- **Rhubarb Lip Sync** (libre): del audio saca qué forma de boca va en cada momento (6 a 9 formas). Sirve con bocas dibujadas o poses en Blender. Para la calabaza serían 6–9 bocas talladas que se intercambian: sincronía exacta pero aspecto de animación por recortes, no de LTX.

## 4. Qué probar (en orden, una cosa por vez sobre la toma 2)

1. **La fuerza de la imagen inicial** 0,7 → 0,5 (sin instalar nada).
2. **El sampler** de la plantilla oficial (`euler_ancestral_cfg_pp` / `euler_cfg_pp`) (sin instalar nada).
3. **`AudioTimestepOverride`** (pide instalar un pack de nodos: revisar licencia y código antes).
4. **Recortar la cara y coserla con inpainting de la boca** (la máscara a mano): la versión «bien hecha» de lo que falló en la 810.

## Fuentes

- [LTX 2.3 VID2VID Lip Sync (Mickmumpitz)](https://mickmumpitz.ai/posts/free-workflow-2-155607570?synced=1)
- [LTX-2.3 Image Audio to Video (Comfy)](https://comfy.org/hub/workflows/ltx-2-3-image-audio-to-video-adca306765ce/)
- [LTX 2.3 Talking and Singing Lip Sync (RunComfy)](https://www.runcomfy.com/comfyui-workflows/ltx-2-3-talking-and-singing-lip-sync-in-comfyui-portrait2video-sync)
- [Audio-Synced Video Generation with LTX 2.3 (ltxworkflow.com, sin verificar)](https://ltxworkflow.com/resources/tutorials/audio-synced-video-generation-comfyui)
- [Audio Timestep Override (comfy.icu)](https://comfy.icu/node/AudioTimestepOverride)
- [Open-Source Lip Sync Models Compared in 2026 (Instavar)](https://instavar.com/research/ai-video/open-source-lip-sync-models)
- [MuseTalk explicado (sync.so)](https://sync.so/blog/what-is-musetalk)
- [LatentSync (arXiv)](https://arxiv.org/pdf/2412.09262)
- [OmniSync (proyecto)](https://ziqiaopeng.github.io/OmniSync/) y [paper](https://arxiv.org/pdf/2505.21448)
- [Rhubarb Lip Sync](https://github.com/meshonline/rhubarb-lip-sync)
