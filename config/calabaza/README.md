# El video de la Calabaza (Spec-830)

El intro y el outro de cada relato, en video, con la Calabaza de la Cripta hablando. **Lo guía Lucas** desde «Para el video» → «La calabaza», debajo de cada texto: escuchar la voz → armar las tomas → mirar cada tramo y quedarse con una toma («Otra toma» si ninguna va) → armar para DaVinci → descargar el MP4 y el zip.

## Qué hay acá

| Archivo | Qué es |
|---|---|
| `calabaza.yaml` | Todo lo que se aprendió en los spikes (S1–S4, S3 v3): la voz de audiogen, las reglas del plan, LTX (receta, semillas, dos por tramo, zoom máximo, VRAM), el armado (1920 × 1080 a 24, la voz 0,12 s antes) y lo que tarda cada paso |
| `prompts/habla.md` | Lo que lee LTX en una toma hablada (en positivo: estos modelos no entienden el «no»). `{plano}` se llena con `plano_medio.md` o `plano_cerca.md` |
| `workflows/ltx_boca/` | La receta de ComfyUI: LTX-2.3 con la compuerta del audio (D20, el nodo propio `custom_nodes/narrative_audio_gate`). `params.yaml` dice qué nodo recibe cada valor |

## La biblioteca (fuera de git)

`data/banco/calabaza/` (uno para dev y prod, montado de solo lectura en los contenedores): `banco.yaml` con las poses de entrada de las tomas habladas por plano (y la caja de la cabeza de cada una, para el chequeo de escala), la cripta (el fondo de la cortina) y los ojos que se apagan (el final del outro). La armó `scripts/research/830/c0_biblioteca.py` con lo aprobado en el tablero (S4).

- **Una pose de entrada tiene que tener la boca abierta** (los dientes separados): una boca tallada como una raya no se anima («Divertido», S3 v3).
- Para cambiar la biblioteca (lo que traigan los chicos: su escenario, otras poses): reemplazar los archivos y `banco.yaml`. Las tomas se reconocen por la huella de su pose: las que usaban una pose cambiada se rehacen solas al «Seguir armando».

## Cómo anda

- **La voz:** una oración por pedido a audiogen (`[voice=calabaza-grave]`, D15), cada WAV guardado por el hash de su texto; la voz entera la arma Python con 0,3 s entre oraciones. Cambiar una frase pide solo esa.
- **El plan:** una toma por oración; más de 6 s se corta en el silencio del medio. La primera en plano medio, como mucho 2 medios; plano y pose salen del hash del texto del tramo (sin repetir la pose de al lado), así un tramo que no cambió conserva sus tomas.
- **Las tomas:** una llamada a ComfyUI por toma; hasta 4 semillas para tener 2 que no se acercan ni se corren (la boca la juzga Lucas: no hay detector confiable). Ningún tramo queda vacío: si ninguna sirve, se muestran las mejores con su nota. «Otra toma» suma, nunca reemplaza.
- **El armado:** la cortina (el título letra por letra) y el glitch en el intro, los ojos que se apagan en el outro; FCPXML con las elegidas en V1 y la otra apagada en V2, la voz en su pista; el MP4 para mirar. Sin GPU, ~1 min.
- **Dónde queda:** `data/<env>/calabaza/<narrative_id>/<intro|outro>/` (`estado.json`, `voz/`, `guias/`, `tomas/`, `armado/`).
- **La GPU:** espera su turno como las miniaturas (`src/application/services/gpu.py`); audiogen se duerme solo al minuto.

## Si algo falla

- «La compu de los videos no está lista»: ComfyUI apagado (`sudo systemctl restart comfyui`) o sin el nodo de la compuerta.
- «La compu de la voz no está lista»: audiogen de producción (:8020) apagado.
- Ensayar sin GPU: `tests/integration/test_calabaza_api.py` (ComfyUI y audiogen de mentira).
