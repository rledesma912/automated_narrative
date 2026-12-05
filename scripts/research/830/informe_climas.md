# Spec-830: climas por capas (2026-12-03)

Scripts: `s0c_base.py` (máscaras y puerta), `s0c_tomas.py` (LTX en la puerta), `s0c_climas.py` (capas; numpy + OpenCV del venv de ComfyUI). Entrega: `2026-12-03-calabaza-climas`.

- Las máscaras de BiRefNet cuadro a cuadro salen limpias en las muestras miradas: ~16 s de GPU por segundo de video (7,4 min los 28 s del intro). Se hacen una vez por toma; después cambiar el clima no usa la GPU.
- Las capas: ~74 s los 28 s del intro, ~50 s los 15,75 s de la puerta (CPU, dos a la vez).
- Puerta: 2 tomas de LTX, 226 + 116 s.
- El relámpago tiene que aclarar en azul sin multiplicar (si no, las velas parecen un incendio).
- Revisado por cuadros sueltos, no en movimiento. LTX mueve la cámara en la toma 1 de la puerta aunque el prompt pide cámara fija.
- Falta: sonidos del banco, opinión de los chicos.
