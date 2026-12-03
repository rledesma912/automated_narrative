# SPEC-850: El texto en la miniatura

**Fecha:** 2026-12-02
**Tipo:** SDD: spike de imagen (Python, sin placa de video) y después cambio en «Miniaturas»
**Estado:** IMPLEMENT (Yael y Lucas aprobaron el S0 en el tablero, 2026-12-03)
**Rama:** se crea al pasar a PLAN, después de cerrar la Spec-860
**Usa:** Spec-790 (miniaturas; spikes C2 y C3; fuente Noto Serif SC ExtraBold), Spec-820 y Spec-840 (las 4 opciones).
**Cambia:** Spec-790 D22 («el texto lo pone Yael»). Las 4 opciones sin texto siguen igual; se suman 2 con texto.
**Caso de prueba:** «El monte prohibido» (`7c1518a2-4091-467a-8837-5b645e00000d`).

---

## ASSUMPTIONS

1. Lo pidió el usuario (2026-12-02): Yael escribe el texto y el sistema lo ubica de forma inteligente en imágenes ya generadas.
2. Poner o cambiar el texto **no genera imágenes**. Solo dibuja texto sobre las que ya están.
3. El texto lo dibuja Python. Un modelo de imagen puede equivocar las letras o cambiar una imagen aprobada.
4. Tampoco se usa un LLM: en C2 las reglas de Python ganaron a qwen2.5 y gemma3, que además cambiaron palabras.
5. Sin paso nuevo: un campo y dos imágenes más en `/miniaturas/{id}`.
6. Sin cambio de esquema: todo va en `thumbnail.data` (JSON).
7. El texto es exactamente el que escribe Yael, con sus acentos y signos. Solo se pasa a mayúsculas.

## OBJECTIVE

Que Yael escriba una frase y reciba, sin esperar a la placa, dos miniaturas con texto listas para YouTube. Las cuatro sin texto quedan disponibles.

**Éxito:**
- Se lee a 120 px de ancho (lo juzgan Yael y el usuario).
- No tapa la cara ni los ojos. Tampoco las garras cuando hay otro lugar posible.
- Ningún píxel del texto, contorno incluido, cae en la esquina de la duración.
- Contraste entre el blanco y el contorno ≥ 7:1 (el umbral de la 790).
- Las dos salen en ≤ 5 s. Las 4 sin texto no cambian ni un byte.

## 1. Lo que ya sabemos

- **C2:** las reglas reparten bien los renglones (23/23 con las mismas palabras; misma cantidad de renglones, ±1).
- **C3:** Python encuentra una esquina libre sin tapar la cara, la figura ni lo importante.
- **Faltó (C3):** el texto salió chico (~35 % del ancho; Yael usa ~45 %) y con sombra en vez de contorno negro.
- La criatura ya está recortada en cada opción (`<opción>_alfa.png`). En las «Parecida», el resto de lo importante se busca en su propia imagen.

## 2. Reglas del texto

### 2.1 El aspecto (regla del usuario, D1)

- **Blanco con contorno oscuro. Siempre**, también en Halloween y en blanco y negro.
- El contorno es proporcional a la letra. Sin caja, sin pincelada y sin color automático.
- Mayúsculas, Noto Serif SC ExtraBold (OFL, ya en `assets/fonts/`).
- Los números y estilos (grosor, tamaños, márgenes) viven en `config/miniatura/arte.yaml`.

### 2.2 Dónde va

1. Se prueban varios lugares, tamaños y cortes de renglón.
2. Se descartan los que tocan la cara, los ojos, el margen o la esquina de la duración.
3. De los que quedan, gana el que menos tapa (las garras pesan más que el resto del cuerpo, y después lo importante del lugar), el más grande y el de fondo más parejo.
4. Si no entra a un tamaño legible, la imagen no lleva texto y se avisa con una nota. Nunca se achica hasta que no se lea.

**Cómo se ubican la cara, los ojos y las garras:** hoy solo hay una silueta. La cara es la parte de arriba (C3) y los ojos se buscan por su brillo. Las garras no se detectan: el spike prueba si alcanza con cuidar toda la silueta.

### 2.3 Los dos diseños (D3)

| Opción | Cómo es |
|---|---|
| **Letra grande** | ~45 % del ancho, 2 a 4 renglones, palabras de enlace más chicas |
| **Sobrio** | más chico, 1 o 2 renglones, todas las palabras iguales |

### 2.4 Sobre cuáles imágenes (D2)

El sistema evalúa las 4 y elige **dos imágenes distintas**: la mejor para cada diseño. La elección se guarda, así no cambia al azar.

## 3. La pantalla

- Campo **«El texto de la miniatura»**, opcional, con autoguardado. Ayuda: «De 2 a 4 palabras se lee mejor en el celular». Aviso desde 6. Tope: 60 caracteres.
- Botón **«Poner el texto»**, junto a las miniaturas. Hace falta una tanda hecha y un texto. Al armar las 4 con un texto cargado, se pone solo al final.
- Las dos imágenes van debajo de las cuatro, con **«Descargar»** y **«Probar otro lugar»** (pasa al siguiente mejor lugar de esa imagen).
- Si cambió el texto después de ponerlo, una nota avisa: «Cambiaste el texto».
- Cambiar el color o el tono vuelve a poner el texto encima.
- Sin texto, se ven solo las cuatro. La pista «Salen 4 opciones sin texto: el título lo ponés vos» se actualiza.

## 4. Fases

1. **S0, spike:** con las imágenes existentes, los dos diseños en las 4 y a 120 px, con 3 frases (corta, larga, con número). Se publica en el tablero. **Para acá y espera el OK de Yael.**
2. **S1:** las reglas en Python y sus tests.
3. **S2:** guardar, servir y volver a colorear.
4. **S3:** la pantalla y los E2E.

## 5. Fuera de esta spec

- Que la IA proponga la frase.
- Arrastrar el texto, elegir letra o color.
- Franja de serie, sello o logo.

## 6. Decisiones

- **D1** (usuario, 2026-12-02): texto blanco con contorno oscuro. Todo el texto: sin palabra de acento en color, aunque Yael la use en sus miniaturas.
- **D2** (usuario, 2026-12-03): el sistema elige las dos imágenes.
- **D3** (usuario, 2026-12-03): un diseño grande y uno sobrio.
- **D4** (usuario, 2026-12-03): «Probar otro lugar», sin arrastrar.
- **D5** (usuario, 2026-12-03): números del mismo tamaño que el resto en la primera versión (Q2).
- **D6** (usuario, 2026-12-03): el S0 se hace sobre las imágenes nocturnas de la Spec-860.
- **D7** (usuario, 2026-12-03; corrige D1): faltan las palabras en rojo o naranja, como en el canal. El resto sigue blanco con contorno oscuro. El sistema marca la última palabra fuerte; Yael la cambia tocando las palabras de su frase (una, varias o ninguna) y elige naranja o rojo. Naranja con el tono Halloween, rojo en el resto.
- **D8** (usuario, 2026-12-03): sin mancha negra detrás del texto. El número gigante, después (D5).
- **D9** (Yael y Lucas, vía el usuario, 2026-12-03): aprobado el tablero `2026-12-03-titulos-color` con los dos diseños.
