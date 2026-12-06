# Spec-830: prueba del intro en la cripta y en DaVinci (2026-12-03)

Scripts: `s0v_imagenes.py`, `s0v_planos.py`, `s0v_video.py`, `s2_davinci.py`. Entrega: `2026-12-03-intro-calabaza-cripta`.

- Intro de «El monte prohibido» (dev), 5 oraciones ya hechas en audiogen. Cripta temporal de Z-Image; la figura de la lámina definitiva compuesta con Python (sin regenerarla).
- LTX 832 × 448, hasta 7,7 s por toma: 94–223 s por toma, pico 11,5 GB de 12, unos 11–12 min por versión. Semillas 11 y 7. La 7 falla en la toma 3 (se acerca y sale borrosa).
- DaVinci Resolve 21.2.1 gratis en Ubuntu 26.04: instala con `SKIP_PACKAGE_CHECK=1`, libapr1t64, libaprutil1t64 y las glib propias apartadas.
- **S2 PASA (usuario):** el FCPXML 1.9 escrito a mano (sin opentimelineio) con DNxHR HQ + PCM importa; se ven y se escuchan las 5 tomas.
- Boca: el usuario ve el lip sync bien salvo una parte, sin decir cuál. Falta la opinión de Yael y Lucas.
- Mejoras posibles: rehacer solo la toma que falla, tomas más cortas, varias semillas y elegir, más resolución de la cara.
