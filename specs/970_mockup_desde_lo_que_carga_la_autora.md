# Spec-970 — El mockup sale de lo que carga la autora, y la foto lo respeta

**Estado:** C0 aprobada (8 de 8). C1–C3 construidos en dev (usuario, 2026-12-31: «construí la 970 en dev»); C4, a la espera de los votos.
**Pedido (usuario, 2026-12-31):** «lo malísimo es la composición y las alucinaciones sobre formas de cuerpo»; mockups para las poses; «tendríamos que poder construirlo con lo que disponemos en la página de miniaturas y completa Yael»; «un porcentaje más de similitud a los bocetos, porque son criaturas fantásticas». «Sí, vamos por este camino, escribí la spec.»
**Depende de:** 950 y 960 (en dev, sin commit). Reemplaza de la 960: D10 (las libres), D14 (lo que la tapa, en el pedido) y el camino de la composición. **No toca** la noche, la luz ni el detalle, que gustaron.

## 1. Qué pasa
- El modelo de la foto (Klein) recibe el dibujo a lápiz y vuelve a inventar el cuerpo: piernas que faltan, manos de más, cosas que atraviesan.
- La figura terminada de su dibujo sale bien, pero siempre entera y en la pose dibujada. Si el texto pide otra cosa («semi escondido»), nadie resuelve la diferencia.
- Nadie avisa que lo cargado se contradice (§2): el sistema elige en silencio.

**Lo probado:**

| Camino | Votos |
|---|---|
| Boceto a lápiz → Klein (hoy) | 7 de 20 |
| Figura entera pegada → Klein | 0 de 9 |
| Mockup por capas → Klein (wendigo) | 0 de 2 |
| Mockup + figura terminada → Qwen-Edit | Peter gustó; wendigo no: «la carpa no está cerrada como corresponde. La sombra sobre la tela está mal» |

Qwen respeta la pose y lo que tapa, pero hubo que elegir la mejor de dos. En Peter falta «aplicar la estrategia y filtros que venimos hablando».

## 2. Lo cargado hoy: qué se contradice y qué falta

**Los bocetos van por separado a propósito.** Yael dibuja el personaje completo y el lugar vacío para que el sistema pueda componer. Que el personaje esté entero **no es una contradicción** con «semi escondido»: el boceto dice cómo es, el texto dice qué se ve, y juntarlos bien es trabajo del sistema. Nunca se le pide que lo redibuje recortado o escondido.

### El halloween de Peter
| Dónde | Qué choca |
|---|---|
| **Falla del sistema**, no de lo cargado | Superpone los dos bocetos tal cual: el tronco cae sobre el pecho y la cabeza y los brazos quedan libres; por eso «atraviesa el árbol». Tiene que ubicarlo detrás, adaptar la pose y ajustar el tamaño del tronco |
| Campo equivocado | Lo del árbol está en «Cómo es»; «¿Qué está haciendo?» está vacío |
| Texto ↔ sistema | Pide niebla blanquecina para que resalte; el sistema la descarta sin avisar |
| Texto ↔ luz | Piel oscura, de noche y «Casi a oscuras»: sin la niebla, nada lo separa del fondo |
| Texto | «Esbelta y robusta» |
| Historia ↔ miniatura | La historia es la de un nene fantasma en una casa; no hay criatura ni bosque. La IA lee las dos cosas |
| Solo se habló acá | Una sola mano, asoma por un solo lado, encuadre de cerca |

### Los excursionistas (wendigo)
| Dónde | Qué choca |
|---|---|
| Texto ↔ luz | Quiere el cuerpo como sombra en la tela, vista desde adentro: la luz tiene que estar **afuera, detrás**. Está elegido «Casi a oscuras»; corresponde «Desde atrás» |
| Texto ↔ boceto | «Con una mano dobla la tela»: una mano está apoyada en el piso y la otra cuelga; ninguna agarra la tela |
| Texto ↔ boceto | «Extremadamente delgada, se le notan las costillas»: el cuerpo dibujado es macizo, y las costillas quedarían tapadas |
| Texto ↔ boceto | «Dientes pequeños»: están dibujados grandes |
| Boceto | La hoja cerrada y la abertura se distinguen solo por el tono de verde: el sistema las confundió |
| Boceto en dev | Es la copia pintada de marrón; hay que volver al original de Yael |
| Historia ↔ miniatura | En la historia la carpa está cerrada con cierre y nunca entra. No molesta: manda lo suyo |
| Solo se habló acá | Entran solo la cabeza y las garras; la carpa está casi cerrada; sin cuernos sueltos |

### El monte prohibido
La más clara de las cuatro. «Por la ventana se ve un monte», pero la ventana está vacía y el paisaje está en un **cuadro con sol**, que se puede leer como otra ventana de día. El líquido y las costillas negras sobre piel negra no se van a ver.

### La conejita
- La figura está en el centro y **tapa casi toda la mansión**, la escalera y las calabazas que el texto describe.
- «Árboles pelados», pero están dibujados con hojas. Hay velas dibujadas que el texto no nombra.
- No dice si la calabaza está encendida, y de eso depende el naranja de Halloween.
- «Una nena»; en la historia es una chica que se hace pasar por una de 18.

### ¿Se descartan?
- **Ningún boceto se descarta ni se rehace.**
- **Peter: los dos bocetos se quedan.** Se ordenan los textos; la pose y el tamaño del tronco los resuelve el sistema (D4), como en la foto que gustó.
- **Wendigo: el boceto se queda.** Se corrigen los textos y la luz.
- **Monte y conejita: se quedan.** En la conejita está marcada «Lo dibujé en el lugar donde va»: si taparla no era la idea, se desmarca y la ubica el sistema.
- Las tandas viejas no se borran: sirven para comparar.

## 3. Decisiones
- **D1 — La ficha.** Una lectura de la IA (la misma llamada de «La escena», no una más) devuelve datos además del texto: desde dónde se mira y qué tan cerca; qué la tapa y de qué lado; qué partes se ven; qué hace cada mano visible; qué parte se ve solo como sombra; y si la pose dibujada alcanza. Las opciones son listas cerradas: el código las valida.
- **D2 — Quién manda.** Lo que ella corrige en «La escena» > «¿Qué está haciendo?» > el boceto > «Cómo es» y «Cómo es el lugar» > la historia. El **aspecto** de la criatura sale siempre del boceto.
- **D3 — Avisar lo que se contradice.** La misma lectura devuelve hasta tres choques, solo de los tipos vistos en §2: manos, lo que la tapa, luz y sombra, algo que se tapa, algo que el sistema no hace. Que el personaje esté dibujado entero nunca es un choque. Van como notas en el panel «La escena», cada una con qué choca y qué va a hacer el sistema. No frenan ni cambian nada solas.
- **D4 — El mockup, de dos maneras.**
  - **La pose dibujada alcanza** (wendigo, monte, conejita): su figura terminada en su lugar, por capas: lo de atrás, la sombra, lo que tapa, lo de adelante.
  - **Pide otra pose** (Peter): un muñeco de Blender en la PC, con las proporciones de su figura y una pose de un banco corto. Empieza con «asomado detrás de algo vertical»; se suman poses solo cuando una historia las pida.
  - **Cómo se decide** (propuesta, sin probar; en C0 lo decidió Claude a mano):
    1. Con «Lo dibujé en el lugar donde va» marcada, se usa su figura.
    2. Sin marcar, la IA solo llena la ficha: qué se ve, qué se tapa, cuántas manos y de qué lado. No elige el camino.
    3. El código prueba su figura detrás de lo que la tapa, corriéndola y cambiando el tamaño, y compara con la ficha: la cabeza a la vista, las manos que corresponden, lo demás tapado. Si alguna ubicación cumple, se usa su figura.
    4. Si ninguna cumple, va el muñeco con la pose del banco que coincide con la ficha. Si no hay ninguna, se usa su figura en la mejor ubicación y se avisa.
    5. Ella ve el mockup y lo puede cambiar por el otro (D7).
- **D5 — La foto en un paso (corregida con C0).** Qwen-Edit arma la escena con el mockup y su criatura, y Python pone el color de noche de la 960. El segundo paso con Klein no hizo falta.
- **D6 — El control.** Sobre cada foto se cuentan cabezas y manos y se comparan con la ficha. Si no coincide, otra semilla, hasta 3 intentos; si ninguna sirve, se muestra la mejor con su nota.
- **D7 — Se elige sobre el mockup.** En «La escena» se ven dos mockups con distinto encuadre y ella puede elegir uno; si no elige, se usan los dos. Sin campos ni pasos nuevos.
- **D8 — Las opciones.** Cuatro: dos encuadres por dos semillas. Se van las libres y la mirada de la IA.
- **D9 — La niebla, si ella la pide.** Baja y detrás de la figura, para separarla del fondo. Sin pedirla, no hay.
- **D10 — La sombra necesita luz de atrás.** Si la ficha tiene una sombra en una tela, el sistema usa «Desde atrás» y lo avisa (D3).

Sin dependencias, modelos ni tablas nuevas. Las imágenes siguen siendo locales.

## 4. Riesgos
- **La carpa cerrada y la sombra no están resueltas.** Es lo primero que se prueba (C0). La hipótesis es la luz (D10), y que la hoja cerrada llegue ya como tela, no como línea.
- **Tiempo:** Qwen tarda ~95 s por foto contra 27 s. Cuatro fotos son unos 6–7 min, más los reintentos.
- **Contar manos con SAM:** medido, 14 de 14 fotos bien, incluidas las que tienen una de más.
- **La lectura de la IA necesita crédito de OpenAI.** C0 se hace con fichas escritas a mano, con el mismo formato.

## 5. Plan
- [x] **C0 Prueba, sin tocar el sitio.** Incluye que la regla de D4 elija sola: muñeco en Peter y su figura en las otras tres. Las cuatro historias, dos semillas cada una, con los textos ordenados según §6; el mockup lo arma un programa desde la ficha, sin marcar nada a mano. **Seguimos solo si** gustan al menos 6 de 8 y la carpa del wendigo queda aprobada.
- [x] **C1** La ficha y los avisos (D1–D3), con pruebas y snapshot.
- [x] **C2** El mockup (D4, D7) y su lugar en «La escena».
- [x] **C3** La foto y el control (D5, D6, D8–D10). Se borra lo que reemplaza.
- [ ] **C4** Las cuatro historias por el sitio, votos de Yael, `CLAUDE.md` y la 960 al día.
- [ ] **C5** A producción, con OK.

## 6. Qué completa la autora
La guía sale de comparar lo que se cargó con la foto que gustó. Va en la ayuda de cada campo, sin campos nuevos (se confirma con C0):
- **Boceto del personaje:** entero. **Boceto del lugar:** vacío.
- **Cómo es:** solo cómo se ve. Nada de dónde está ni qué hace.
- **Qué está haciendo**, cinco cosas: 1) qué hace y hacia dónde mira; 2) qué lo tapa; 3) por qué lado asoma; 4) qué se ve, y cuántas manos; 5) si lo vemos de cerca o de lejos.
- **Cómo es el lugar:** qué hay, qué queda adelante, qué queda al fondo y lo que se pueda confundir.

Los textos de las cuatro historias se reordenaron así en dev; no se copian acá (repo público). Ejemplo inventado para «Qué está haciendo»: «Está escondido detrás del árbol grueso y nos mira. Asoma por la derecha: se ven la cara y una mano. Lo vemos de cerca».

## 7. A confirmar
1. ¿La criatura de Peter es de esta historia, o se usó la historia para probar?

Confirmado: las manos del wendigo van como en el dibujo.

## 8. Lo que mostró C0 hasta ahora
- **Peter:** 2 de 2 con una sola mano y su árbol. El usuario: «salieron muy bien».
- **Wendigo, datos viejos contra nuevos** (mismo mockup y semillas, 2 y 2): con los viejos el modelo cumple el texto y contradice el mockup: carpa abierta (2/2), costillas (2/2) y una tercera mano que agarra la tela (2/2). Con los nuevos, ninguna de las tres. **El texto le gana al mockup:** los avisos de D3 no son un adorno.
- **La hoja cerrada** se resuelve si llega como tela lisa, sin la línea interna de la puerta. **La sombra** sale del cuerpo sin la cabeza, las astas ni las manos; todavía no se controla cuán fuerte queda.
- Al suavizar la sombra, en 1 de 2 apareció una garra de más: D6 hace falta.
- **La regla de D4 acertó las cuatro:** muñeco en Peter (ninguna de 1236 ubicaciones de su figura cumple la ficha, aun sin exigir la mano apoyada) y su figura en las otras tres. Los límites los puso quien ya sabía la respuesta: falta probarla con historias nuevas.
- **El segundo paso (D5) no hace falta:** las seis fotos nuevas salieron con Qwen y el color de noche. Queda un solo paso, ~100 s por foto.
- **Manos de metal en el wendigo** (lo vio el usuario): venían de la figura. Se arregla diciendo de qué están hechas («piel seca y mate, pelo corto, garras de asta gastada»). **Un prompt negativo no tiene efecto:** Qwen y Z-Image corren con `cfg 1`. La lectura de la IA tiene que nombrar el material de las manos.
- **La sombra del wendigo** quedó intermedia en 2 de 2 al pedirla gris, medio transparente y con las costuras a la vista.
- **SAM no encuentra una ventana dibujada** con líneas; el hueco sale de las líneas cerradas alrededor de la cabeza.
- Seis fotos nuevas en el tablero `2026-12-31-la-prueba-completa`: gustaron las seis. Textos en inglés y nombres de las partes, todavía a mano.

## 9. Lo que se decidió al construir
- **Una lectura para la escena y otra, aparte, para cómo es la figura**: así cambiar qué hace no rehace la figura terminada (~3 min). Se fueron la lámina numerada y sus tres votos: la ficha ya dice qué la tapa.
- **Las manos van como las dibujó** (salvo con el muñeco): el programa no puede cambiarle la pose, así que el aviso lo dice en vez de prometerlo.
- **El muñeco va ya renderizado** en `config/miniatura/poses/`: no hace falta Blender en el servidor ni reinstalar el servicio. Lleva orejas y nariz de la prueba de Peter; con otra criatura hay que mirar si se copian.
- **El control espera lo que él mismo ve en el mockup**, no lo que dice la ficha: si no reconoce unas manos, no repite de balde.
- **«Que la IA la lea» ahora también arma la maqueta** y por eso usa la GPU (~3 min la primera vez; después, segundos). Con la compu de las imágenes apagada queda solo la lectura.
- **Medido con los textos originales de Yael:** la ficha salió bien en las cuatro. Avisó que la conejita tapa la mansión (3 de 3) y que en el wendigo ninguna mano dobla la tela (2 de 2 desde que se le pide comparar). Con los textos nuevos, ningún aviso.

## 10. El estilo del canal (votos del 2026-12-31 a la tarde)
La primera tanda por el sitio respetaba los dibujos pero perdió el estilo, y el wendigo salió «sin cuerpo». La causa estaba en lo que recibía el modelo:
- **La maqueta cortaba los brazos y apagaba el cuerpo** (negro sobre negro), y la sombra era una mancha. Ahora lo que entró queda unido a la mano, la figura va más clara, la sombra tiene la forma del cuerpo y la tela brilla de ese lado.
- **Afuera era negro.** Ahora hay noche con un claro arriba, y la IA cuenta qué se ve por la abertura.
- **La luz era pareja y sin fuente.** Ahora es una sola, dura (la luna, desde atrás o de un lado), con borde en la figura, el resto negro y un relleno que deja leer la cara y las manos. «Horror film still, strong contrast» va en todas.
- **Las manos siguen al brazo:** mismo pelo o piel y mismo color.
- **«Más de cerca»** acepta también las manos del encuadre entero (el borde corta alguna y repetía fotos buenas).
- **El control ya no repite la foto, solo avisa** (`control.intentos: 1`): repetir salvó 1 de 12 y llevaba la espera de ~8 a 25 minutos.

La vara: `2026-12-31-la-idea-de-yael/final.jpg` y el canal.

## 11. Criaturas vivas, nunca robots
Regla del usuario (2026-12-31): nunca van criaturas robóticas; siempre hay que definirles piel, pelo o cuero.
- **De qué está cubierta se dice siempre** (`ia_personaje.md`), aunque la autora no lo escriba. «Black skin» solo salía de goma, con articulaciones redondas.
- **La figura se pide como un ser vivo** (`personaje.md`, `fotografiar_personaje.md`), con luz de costado suave; el repaso con Z-Image baja de 0,50 a 0,35, porque agregaba agujeros y aros en los hombros.
- **Cada mano se cuenta en la punta de su brazo** (`ia_escena.md`). «Its hands hang separately over the wall» dibujaba manos sueltas en la pared; con la misma semilla y el texto corregido desaparecieron.
- **De qué es cada parte de la cara:** la nariz es de la misma piel (la de Peter salió como un pico blanco) y los ojos huecos son negro liso (a la conejita se le veían los ojos de la nena). Los tendones y las costillas, solo si la autora los pide.
