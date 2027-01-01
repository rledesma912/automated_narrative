# Spec-950 — El texto de la miniatura: siempre entra y se acomoda a mano

**Estado:** aprobada (usuario, 2026-12-31: «sí, construilo así y dejalo en dev»). C0–C2 hechos en dev; falta el pase a producción.
**Pedido (usuario, 2026-12-31):** la página «hace scroll y queda inaccesible la parte superior»; con un personaje que ocupa casi todo el cuadro («Los excursionistas») «me dice que no entra el texto»; «¿no hay chance que se pueda editar en el sitio el lugar donde se pega el texto?».

## 1. Qué pasa
- **La página se corre.** Los campos ocultos de «Subir el boceto» se posicionan contra la página y no contra el panel: en Chrome la estiran por debajo de la pantalla, y al volver al texto se corre todo, sin forma de subir. Además se bajaba antes de que cargaran las fotos y quedaba parada en «5. Las miniaturas».
- **«No entra».** La regla da por cara el 48 % de arriba de la figura y no deja apoyar nada ahí. Con un wendigo agachado eso es medio cuadro de pelo negro: 0 lugares en las 5 fotos, a ningún tamaño.

## 2. Decisiones
- **D1 —** `<main>` es el marco de lo que se posiciona adentro (en todo el sitio) y cada foto reserva su lugar antes de cargar.
- **D2 — El texto siempre se pone.** Primero la regla de hoy. Si no hay lugar, se cuida solo **lo que se ve** de la figura (lo claro de su parte de arriba: la calavera, los cuernos, los ojos) y el texto puede ir sobre el cuerpo oscuro. Si tampoco, el lugar que menos tapa, con el aviso «Fijate que no tape nada importante: lo podés mover».
- **D3 — Se acomoda a mano.** «Acomodar» abre la foto grande con el texto encima: se arrastra, se agranda o se achica, se eligen los renglones y se cambia de foto. «Guardar» lo deja así; «Cancelar» no toca nada. Con las flechas del teclado también se mueve.
- **D4 — A mano manda la persona.** Puede tapar lo que quiera. Solo se le marca la esquina donde YouTube pone la duración, y el texto no se sale del cuadro.
- **D5 — Lo que se ve es lo que se guarda.** El texto que se arrastra es la imagen que dibuja Python (transparente), no una letra parecida del navegador.
- **D6 —** Lo acomodado a mano se conserva al cambiar los colores. Al cambiar la frase o armar otra tanda se vuelve a ubicar solo.
- **D7 —** Una palabra de enlace corta («Y», «EN») no queda sola en un renglón si hay otro corte posible.

## 3. Plan
- [x] **C0** El salto de la página (D1), con su E2E.
- [x] **C1** D2 y D7 en `titulo.py`: la segunda regla, con `arte.yaml` y pruebas con una figura que ocupa todo. Las miniaturas donde hoy entra quedan igual.
- [x] **C2** D3–D6: `GET …/titles/{diseño}/text.png` (el texto transparente para esos renglones y tamaño), `PUT …/titles/{diseño}` (foto, renglones, tamaño, lugar; 422 fuera de rango), el diálogo y su E2E.
- [ ] **C3** Prueba en dev con «Los excursionistas» y pase a producción con OK.

Sin GPU, sin IA y sin cambios de esquema.

## 4. Resultado
En las 8 miniaturas guardadas (dev y prod), con dos frases cada una: donde ya entraba, el lugar es idéntico; «Los excursionistas» de dev pasa de 0 a 2 diseños, en menos de un segundo.
