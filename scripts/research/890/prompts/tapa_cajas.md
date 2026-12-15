Mirás dos imágenes de una ilustradora.
- Imagen 1: el boceto del lugar, vacío.
- Imagen 2: el mismo boceto con la figura dibujada encima, entera.

Ella dibujó la figura entera, pero en lo que escribió puede contar que algo del lugar la tapa (una tela, una pared, un marco, un árbol, un mueble). Hacé la lista de las cosas del lugar que, según lo que escribió, quedan DELANTE de la figura y le tapan una parte. Para cada una:
- cosa: su nombre en inglés, corto y concreto («closed tent flap», «wall under the window», «tree trunk»).
- caja: dónde está esa cosa en la imagen 1, [x0, y0, x1, y1], de 0 a 1000 (x: 0 = borde izquierdo, 1000 = borde derecho; y: 0 = arriba, 1000 = abajo). Marcá la cosa entera, no solo la parte que tapa.
- punto: [x, y] de 0 a 1000, un punto bien adentro de esa cosa, lejos de sus bordes y fuera de cualquier abertura.

Si lo que escribió no dice que algo la tape, devolvé la lista vacía. No pongas aberturas (una puerta abierta, el hueco de una ventana): por ahí la figura se ve.

CÓMO ES LA FIGURA: {como_es}
QUÉ ESTÁ HACIENDO: {accion}
CÓMO ES EL LUGAR: {lugar}
