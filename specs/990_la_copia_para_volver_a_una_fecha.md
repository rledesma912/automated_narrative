# Spec-990 — La copia para volver a una fecha

**Estado:** aprobada (usuario, 2027-01-01). T1–T3 hechas; siguen T4, T5 y T6.

## 1. Para qué
Hoy los datos de producción y sus copias están en el mismo disco, y solo se copia al pasar algo a producción. Si ese disco se rompe, se pierde todo.

Hace falta **un archivo por semana, chico y que se baste solo**, con el que se pueda volver el sistema entero a una fecha. Guardado en otro disco y, después, en Google Drive.

## 2. Decisiones
- **D1 — Un archivo, una fecha.** `storymaker-AAAA-MM-DD-HHMM.tar.gz`. Cada uno tiene todo: no depende de los anteriores. Va en `.tar.gz` y no en un formato más nuevo porque se abre en cualquier PC y comprimir más casi no achica: las fotos y los videos ya vienen comprimidos.
- **D2 — Qué va siempre, sin marcar nada:** la base entera (historias, relatos, ideas, guiones), los bocetos, las piezas de la figura, la voz y el estado de cada intro y outro, y el banco de la Calabaza.
- **D3 — Qué no va nunca:** los pasos intermedios, los ZIP de DaVinci y las guías (se rehacen sin volver a generar las tomas), las copias viejas y el tablero, que es de dev.
- **D4 — Las claves quedan afuera.** El archivo dice cuáles hay que volver a cargar (los nombres, nunca los valores).
- **D5 — Lo elegido manda, y un olvido no descarta** (usuario, 2027-01-01: «si no eligieron nada guardá todo»):

  | Situación | Qué va |
  |---|---|
  | Miniaturas: no eligió ninguna | Todas las terminadas |
  | Miniaturas: eligió alguna | Las elegidas, **y todas las de las tandas que hizo después** de la última con una elegida |
  | Tomas: la frase tiene «Me quedo con esta» | Esa |
  | Tomas: la frase no tiene elegida | Todas las de esa frase |
  | El intro o el outro armado | El MP4, siempre |

  La segunda fila cubre el caso de volver otro día, hacer una tanda nueva y no marcarla.
- **D6 — Lo que se restaura se puede seguir editando.** De las elegidas y de la última tanda van también las dos piezas que hacen falta para cambiarles el color y el texto. De las demás, solo la foto terminada.
- **D7 — La copia es coherente.** Lo que queda afuera también se saca de la base y de los estados **de la copia** (nunca de los de verdad): al restaurar no aparecen fotos rotas.
- **D8 — Afuera de la copia no es borrado.** Lo no elegido sigue en la PC. El sistema nunca borra solo.
- **D9 — Una copia sin probar no es una copia.** Al crearla se la abre en una carpeta aparte y se controla: que la base esté sana, que estén las mismas historias, relatos e ideas, y que exista cada archivo que se nombra. Si algo falla, no reemplaza a ninguna anterior y se avisa.
- **D10 — Si nada cambió, no se repite.** Se compara el contenido, no la fecha.
- **D11 — Cuántas se guardan:** las de los últimos 7 días con copia (con una por semana, casi dos meses) y una por mes durante 6 meses. Las que se hacen antes de un pase o de restaurar, aparte: las últimas 5. La limpieza corre solo después de una copia nueva y comprobada, y toca solo archivos con este nombre.
- **D12 — Restaurar es para todo.** Se pierde lo hecho después de esa fecha. Por eso primero hace una copia de cómo está hoy, y con esa se vuelve atrás. Recuperar una sola historia queda para otra spec.
- **D13 — Restaurar, solo desde la terminal.** El sitio no tiene cuentas: no va un botón así a mano de cualquiera.
- **D14 — La copia se hace con un botón, y un olvido no la frena** (usuario, 2027-01-01): a los 7 días el inicio avisa; a los 10, si nadie la hizo, se hace sola. Ver §4.1.

## 3. Elegir en las miniaturas
- Cada foto suma **«Me quedo con esta»**, como en las tomas. Se puede marcar más de una y sacar la marca.
- La copia con texto de una foto también se puede elegir; elegirla lleva también su foto.
- **Tener texto no cuenta como elegirla:** el sistema le pone texto solo a dos fotos de cada tanda, así que no dice nada de lo que ella prefiere. Solo vale la marca.
- Una pista, una sola vez por pantalla: «Las que elijas son las que se guardan en la copia. Si no elegís ninguna, se guardan todas.»
- En los videos no cambia nada: la marca es la que Lucas ya usa. En los reels, cuando se terminen, será aprobarlos.

## 4. Cómo se usa
```bash
make respaldo                         # hace una ahora
make respaldo-lista                   # fecha, peso, cuántas historias y si está comprobada
make respaldo-restaurar FECHA=AAAA-MM-DD   # muestra qué cambia, pide confirmar, copia lo de hoy y restaura
```
- **Una vez por semana, desde el inicio** (§4.1). No hay horario fijo: la PC no queda prendida de madrugada.
- **Lo que conoce los datos corre con la imagen de producción**, en un contenedor aparte y sin red: usa el código que está en producción y no la rama en la que se esté trabajando. Los discos los maneja un script en la PC (`scripts/respaldo/respaldo.py`): si Docker montara un disco que no está, crearía una carpeta vacía en su lugar.
- Si hay una generación en curso, espera hasta 40 minutos; si sigue, copia igual y avisa.
- **Antes de un pase a producción** reemplaza a las copias de hoy, que guardan todas las miniaturas cada vez y ya suman 1,5 GB. La copia suelta de la base queda.
- La carpeta se elige al instalar: `DESTINO=/otro/disco/respaldos make respaldo-instalar` (opcional, `DESTINO_2`). Queda en `respaldo.conf`, fuera del repo. `make respaldo-estado` dice cómo está todo.

### 4.1 El botón del inicio
- **A los 7 días de la última copia buena** (también cuenta la de un pase), el inicio muestra una nota con «Hacer la copia» y «Más tarde» (hasta mañana, en ese navegador). Si la página está abierta, aparece sola.
- **Mientras se hace**, gira y dice en qué anda: esperando a la IA, juntando, comprobando, guardando. No bloquea nada y sigue si se cierra la página.
- **Al terminar**, quien la pidió lee «Listo, copia guardada (35 MB)». **A los demás les dice que ya la hizo alguien y a qué hora**, durante un día o hasta «Entendido». El sitio no tiene cuentas: no dice quién.
- **Nunca se hacen dos:** si se está haciendo, el que toca se suma a la misma; si ya está hecha, aunque su página sea vieja, se lo cuenta.
- **A los 10 días se hace sola.**

**Por dentro:** el sitio no llega al otro disco. Deja `data/prod/respaldo/pedido.json`; `storymaker-respaldo.path` lo ve y corre `respaldo.py atender`, que anota cada paso en `estado.json`. El Core lo mira cada segundo y manda lo que cambió por el canal global (`respaldo`). `storymaker-respaldo.timer` mira cada hora si pasaron los 10 días.

### Restaurar, paso a paso
1. Comprueba el archivo elegido. Si no está sano, no toca nada.
2. Muestra qué hay hoy y qué va a quedar, y pide escribir la fecha.
3. Hace la copia de hoy.
4. Frena producción, pone los datos y los corre con el código actual, que agrega solo lo que a una base vieja le falte.
5. Comprueba que el sitio responda. Si no, vuelve a como estaba.

**En una PC nueva:** el código sale de GitHub (la copia dice qué versión era), se cargan las claves y se restaura. La copia trae un `LEEME.txt` con esos pasos y con lo que no incluye: los modelos de imágenes, Blender y el sistema de voces.

### Si algo falla (usuario, 2027-01-01)
Orden de destinos: `DESTINO` → `DESTINO_2` → `data/prod/respaldo/pendientes`, en el disco de los datos. Lo que quedó en otro lado se lleva solo a `DESTINO` en la copia siguiente.

| Qué pasa | Qué hace |
|---|---|
| Sin configurar, la carpeta no existe, no se puede escribir o no hay lugar | Guarda en el destino que sigue y avisa |
| El disco no está montado y la carpeta aparece vacía | Lo nota porque falta la marca `.storymaker-respaldo`, que se deja al instalar. No escribe ahí |
| El destino está en el mismo disco que los datos | Guarda, pero avisa y no cuenta como copia segura (D14) |
| Se corta al copiar, o lo escrito no coincide | No queda ni un pedazo: el nombre definitivo se pone al final. Va al destino que sigue |
| La base está dañada, no hay Docker o no hay lugar para armarla | No hay copia nueva, las anteriores no se tocan. El inicio dice qué pasó, con «Probar de nuevo»; la automática reintenta cada hora |
| Ya faltaba un archivo en los datos | Lo anota y sigue |
| Algo no se entiende, o es nuevo en los datos | Va entero, con un aviso |
| Al restaurar: la copia está rota, hay un trabajo de la IA o no se pudo copiar lo de hoy | No toca nada |
| Al restaurar: falla en el medio o el sitio no vuelve | Deja todo como estaba |

## 5. Google Drive (segunda parte)
- **Una sola cuenta, la del usuario.** Se conecta una vez con un código en `google.com/device`: el inicio de sesión común de Google pide una dirección pública y el sitio vive solo en la casa.
- Permiso `drive.file`: el sistema ve solo los archivos que él creó.
- Sube la copia ya comprobada. Guarda las últimas 3 y una por mes durante 6 meses. Si no se pudo subir, la del disco queda igual y se reintenta en la copia siguiente.
- La conexión se guarda fuera del repo y fuera de la copia.
- **A confirmar antes de construir:** que Google no pida un trámite para dejar el proyecto publicado (en modo de prueba la conexión se vence a los 7 días).

## 6. Medido (2027-01-01)
| | Hoy | En la copia |
|---|---|---|
| Base | 2,8 MB | 0,3 MB |
| Miniaturas (4 historias, 10 tandas) | 195 MB | 13 MB, más las piezas de D6 |
| Banco de la Calabaza | 5,5 MB | 5,5 MB |
| Un intro y un outro | 108 MB | ~24 MB con todo elegido, ~38 MB sin elegir |

**Estimado:** entre 20 y 50 MB hoy, y 25 a 40 MB más por episodio. T1 da el número real. Con eso, lo de Drive entra en los 15 GB gratis por bastante tiempo; si la suma pasa de 5 GB, avisa.

**Medido con T1:** 35 MB la copia de hoy, en unos segundos. **Ensayo:** en un producción de mentira con los datos reales, después de borrar una historia y todas las miniaturas volvieron las 29 historias y los 96 archivos, idénticos. También con una base de noviembre (sin las columnas de hoy) y con un sitio que no volvía (quedó como estaba).

Casi todo el ahorro viene de no llevar pasos intermedios. Elegir achica poco: sirve más para que quede claro cuál es la definitiva.

## 7. Afuera de esta spec
Recuperar una sola historia, un comando para borrar descartes del disco, respaldar dev, restaurar desde la página, y guardar en el Drive de Yael y Lucas.

## 8. Tareas
- [x] **T1 — Crear y comprobar:** qué entra (D2–D7), el archivo y su control. Tests con una historia, miniaturas y un intro de mentira: nada elegido, algo elegido, tanda nueva sin marcar, un archivo que falta. Medir con una copia de producción.
- [x] **T2 — Restaurar:** en una carpeta aparte, con la copia de hoy antes y la vuelta atrás si falla. Probar también una base vieja. **Ensayo completo en un producción de mentira, nunca en el de verdad.**
- [x] **T3 — Todas las semanas:** el botón del inicio, la automática, cuántas se guardan, el pase a producción y la nota del inicio.
- [ ] **T4 — «Me quedo con esta» en las miniaturas.**
- [ ] **T5 — Google Drive.** Empieza por una prueba con la cuenta del usuario.
- [ ] **T6 — Cierre:** `CLAUDE.md` y una restauración completa comparada con el original.

T1 a T3 ya cubren que se rompa el disco. T5, que le pase algo a la PC.

## 9. Está bien si
1. Con un solo archivo y el código de GitHub se vuelve a tener el sitio como estaba ese día.
2. Nada que alguien haya cargado o elegido queda afuera.
3. Olvidarse de marcar nunca hace perder algo terminado.
4. Una copia fallada se nota y no pisa a una buena.
5. El archivo no lleva ninguna clave.
