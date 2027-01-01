#!/usr/bin/env python3
"""La copia para volver a una fecha (Spec-990): dónde se guarda, cuántas quedan y restaurar.

    respaldo.py hacer [--motivo antes-de-pase]   hace una copia ahora
    respaldo.py atender                          lo que corre el sistema: el botón y los olvidos
    respaldo.py lista                            las que hay y dónde
    respaldo.py estado                           cómo está todo: discos, última copia
    respaldo.py restaurar FECHA | --archivo X    vuelve a esa fecha (pregunta antes)
    respaldo.py preparar                         deja lista la carpeta de cada disco

Solo biblioteca estándar: corre en la PC, afuera de los contenedores. Lo que conoce los datos
(qué entra, comprobar, poner) corre con la imagen de producción: `python -m src respaldo …`.

Configuración: `respaldo.conf` al lado de este archivo, o el que diga RESPALDO_CONF. Ver
`respaldo.conf.ejemplo`.

**Dónde se guarda, en orden:** DESTINO → DESTINO_2 → la carpeta de pendientes, en el disco de los
datos. En cada copia, antes que nada, lo que quedó en otro lado se lleva a DESTINO. Un destino solo se
usa si tiene la marca que deja `preparar`: con el disco sin montar la carpeta puede existir igual,
vacía y en el disco equivocado.

Salida: 0 = copia al día en otro disco · 3 = se guardó, pero no en DESTINO · 1 = no hay copia nueva.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
MARCA = ".storymaker-respaldo"
NOMBRE = re.compile(r"^storymaker-(\d{4}-\d{2}-\d{2})-(\d{6})(?:-([a-z-]+))?\.tar\.gz$")
CUANTAS = {"dia": 7, "semana": 4, "mes": 6, "extra": 5}
MARGEN = 100 * 2**20
ESPERA_IA_S = 40 * 60
TOPE_S = 40 * 60
SOLA_A_LOS_DIAS = 10
AL_DIA, EN_OTRO_LADO, FALLO = 0, 3, 1


class ProblemaError(Exception):
    """Algo que hay que contar. Nunca un traceback."""


def decir(texto: str) -> None:
    print(texto, flush=True)


# ── configuración ──


@dataclass
class Conf:
    datos: Path
    banco: Path
    destino: Path | None = None
    destino_2: Path | None = None
    claves: Path | None = None  # el .env.prod: se leen solo los nombres
    imagen: str = "automated_narrative-backend"
    api: str = "narrative-api"
    ui: str = "narrative-ui"
    url: str = "http://localhost:8010"

    @property
    def propia(self) -> Path:
        return self.datos / "respaldo"

    @property
    def pendientes(self) -> Path:
        return self.propia / "pendientes"


def leer_conf(ruta: Path | None = None) -> Conf:
    """Sin archivo o sin DESTINO no se frena: se guarda en pendientes y se avisa."""
    ruta = ruta or Path(os.environ.get("RESPALDO_CONF") or AQUI / "respaldo.conf")
    valores: dict[str, str] = {}
    try:
        for linea in ruta.read_text("utf-8").splitlines():
            clave, igual, valor = linea.strip().partition("=")
            if igual and not clave.startswith("#"):
                valores[clave.strip()] = valor.strip().strip("\"'")
    except FileNotFoundError:
        decir(f"⚠ No hay configuración ({ruta}): falta correr «make respaldo-instalar».")
    except (OSError, UnicodeDecodeError) as e:
        decir(f"⚠ No se pudo leer la configuración ({ruta}): {e}")
    proyecto = Path(valores.get("PROYECTO") or AQUI.parents[1])

    def camino(clave: str) -> Path | None:
        return Path(valores[clave]).expanduser() if valores.get(clave) else None

    return Conf(
        datos=camino("DATOS") or proyecto / "data" / "prod",
        banco=camino("BANCO") or proyecto / "data" / "banco",
        destino=camino("DESTINO"),
        destino_2=camino("DESTINO_2"),
        claves=camino("CLAVES") or proyecto / ".env.prod",
        **{
            campo: valores[campo.upper()]
            for campo in ("imagen", "api", "ui", "url")
            if valores.get(campo.upper())
        },
    )


# ── destinos ──


def disco_de(ruta: Path) -> int:
    return ruta.stat().st_dev


def por_que_no(destino: Path | None, hacen_falta: int = 0) -> str:
    """El motivo por el que no se puede guardar ahí, o "" si se puede."""
    if destino is None:
        return "no está configurado"
    try:
        if not destino.is_dir():
            return f"no existe {destino} (¿el disco está conectado?)"
        if not (destino / MARCA).is_file():
            return f"{destino} no es la carpeta preparada (¿el disco está montado?)"
        prueba = destino / f".prueba-{os.getpid()}"
        prueba.write_bytes(b"ok")
        prueba.unlink()
        libre = shutil.disk_usage(destino).free
    except OSError as e:
        return f"no se puede escribir en {destino}: {e.strerror or e}"
    if libre < hacen_falta + (MARGEN if hacen_falta else 0):
        return f"no hay lugar en {destino} (quedan {libre // 2**20} MB)"
    return ""


def sha(ruta: Path) -> str:
    with ruta.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def copiar(origen: Path, destino: Path, esperado: str) -> Path:
    """Copia, baja a disco y vuelve a leer. Con el nombre definitivo solo si quedó igual."""
    final, parcial = destino / origen.name, destino / f"{origen.name}.parte"
    try:
        with origen.open("rb") as a, parcial.open("wb") as b:
            shutil.copyfileobj(a, b, 2**20)
            b.flush()
            os.fsync(b.fileno())
        if sha(parcial) != esperado:
            raise ProblemaError(f"{origen.name} no quedó igual en {destino}")
        parcial.replace(final)
    except OSError as e:
        raise ProblemaError(f"falló al escribir en {destino}: {e.strerror or e}") from e
    finally:
        with contextlib.suppress(OSError):
            parcial.unlink(missing_ok=True)
    return final


def copias_en(carpeta: Path | None) -> list[Path]:
    try:
        return sorted(p for p in carpeta.iterdir() if NOMBRE.match(p.name)) if carpeta else []
    except OSError:
        return []


def las_que_sobran(nombres: list[str]) -> list[str]:
    """D11. Cuenta días, semanas y meses que tienen copia: con la PC apagada un mes, las viejas
    siguen ahí."""
    quedan: set[str] = set()
    comunes = sorted((n for n in nombres if not NOMBRE.match(n)[3]), reverse=True)
    extras = sorted((n for n in nombres if NOMBRE.match(n)[3]), reverse=True)
    quedan.update(extras[: CUANTAS["extra"]])

    def una_por(clave: Callable[[datetime], object], tope: int) -> None:
        vistas: dict[object, str] = {}
        for n in comunes:  # de la más nueva a la más vieja
            vistas.setdefault(clave(datetime.strptime(NOMBRE.match(n)[1], "%Y-%m-%d")), n)
        quedan.update(list(vistas.values())[:tope])

    una_por(lambda d: d.date(), CUANTAS["dia"])
    una_por(lambda d: d.isocalendar()[:2], CUANTAS["semana"])
    una_por(lambda d: (d.year, d.month), CUANTAS["mes"])
    return sorted(set(nombres) - quedan)


def limpiar(carpeta: Path) -> None:
    """Solo después de guardar una copia buena en esa misma carpeta."""
    for nombre in las_que_sobran([p.name for p in copias_en(carpeta)]):
        with contextlib.suppress(OSError):
            (carpeta / nombre).unlink()
            decir(f"  · se sacó la vieja {nombre}")


# ── lo que corre con la imagen de producción ──


def imagen(conf: Conf, *orden: str) -> dict:
    """`python -m src respaldo …` en un contenedor aparte, sin red y sin claves."""
    banco = ["-v", f"{conf.banco}:/app/data/banco:ro"] if conf.banco.is_dir() else []
    comando = [
        *("docker", "run", "--rm", "--network", "none", "-v", f"{conf.datos}:/app/data/prod"),
        *(*banco, conf.imagen, ".venv/bin/python", "-m", "src", "respaldo", *orden),
    ]
    respuesta: dict = {}
    with tempfile.TemporaryFile("w+") as errores:
        try:
            p = subprocess.Popen(comando, stdout=subprocess.PIPE, stderr=errores, text=True)
        except FileNotFoundError as e:
            raise ProblemaError("no está Docker") from e
        reloj = threading.Timer(TOPE_S, p.kill)
        reloj.start()
        try:
            for linea in p.stdout:
                with contextlib.suppress(ValueError):
                    dato = json.loads(linea)
                    if isinstance(dato, dict) and set(dato) == {"paso"}:
                        anotar_paso(conf, dato["paso"])
                    elif isinstance(dato, dict):
                        respuesta = dato
            p.wait()
        finally:
            reloj.cancel()
        errores.seek(0)
        motivo = (errores.read().strip().splitlines() or ["se cortó sin decir por qué"])[-1]
    if not respuesta:
        raise ProblemaError(f"no se pudo correr la imagen {conf.imagen}: {motivo}")
    if "error" in respuesta:
        raise ProblemaError(respuesta["error"])
    return respuesta


def nombres_de_claves(conf: Conf) -> list[str]:
    try:
        lineas = conf.claves.read_text("utf-8").splitlines() if conf.claves else []
    except (OSError, UnicodeDecodeError):
        return []
    nombres = [x.partition("=")[0].strip() for x in lineas if "=" in x and x[0] != "#"]
    return [
        n for n in nombres if re.fullmatch(r"[A-Z0-9_]*(KEY|TOKEN|SECRET|PASSWORD)[A-Z0-9_]*", n)
    ]


# ── estado (lo lee el inicio del sitio) ──


def leer_estado(conf: Conf) -> dict:
    try:
        estado = json.loads((conf.propia / "estado.json").read_text("utf-8"))
        return estado if isinstance(estado, dict) else {}
    except (OSError, ValueError):
        return {}


def guardar_estado(conf: Conf, **cambios: object) -> None:
    ruta = conf.propia / "estado.json"
    nuevo = {**leer_estado(conf), **cambios}
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        tmp = ruta.with_suffix(".nuevo")
        tmp.write_text(json.dumps(nuevo, ensure_ascii=False, indent=1), "utf-8")
        tmp.replace(ruta)
    except OSError as e:
        decir(f"⚠ No se pudo anotar el estado: {e}")


def ahora() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def anotar_paso(conf: Conf, paso: str) -> None:
    """Lo que muestra el inicio mientras se hace."""
    guardar_estado(conf, paso=paso, paso_desde=ahora())


@contextlib.contextmanager
def de_a_una(conf: Conf, espera_s: int = 900) -> Iterator[None]:
    """Dos copias a la vez (la semanal y un pase) se esperan."""
    try:
        conf.pendientes.mkdir(parents=True, exist_ok=True)
        cerrojo = (conf.propia / ".cerrojo").open("w")
    except OSError as e:
        raise ProblemaError(f"no se puede escribir en {conf.propia}: {e.strerror or e}") from e
    with cerrojo:
        limite = time.monotonic() + espera_s
        while True:
            try:
                fcntl.flock(cerrojo, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > limite:
                    raise ProblemaError("hay otra copia en curso") from None
                time.sleep(2)
        yield


# ── hacer ──


def otro_disco(conf: Conf, carpeta: Path) -> bool:
    try:
        return disco_de(carpeta) != disco_de(conf.datos)
    except OSError:
        return False


def llevar_las_que_esperan(conf: Conf) -> None:
    """Lo que quedó en otro lado cuando DESTINO no estaba."""
    for carpeta in (conf.destino_2, conf.pendientes):
        for p in copias_en(carpeta):
            if por_que_no(conf.destino, p.stat().st_size):
                return
            try:
                copiar(p, conf.destino, sha(p))
                p.unlink()
                decir(f"  · {p.name} ya está en {conf.destino}")
            except (ProblemaError, OSError) as e:
                decir(f"⚠ No se pudo llevar {p.name}: {e}")


def guardar(conf: Conf, archivo: Path, esperado: str) -> tuple[Path | None, list[str]]:
    """La deja en el primer destino que ande. None = quedó en pendientes."""
    problemas = []
    for nombre, destino in (("DESTINO", conf.destino), ("DESTINO_2", conf.destino_2)):
        motivo = por_que_no(destino, archivo.stat().st_size)
        if not motivo:
            try:
                final = copiar(archivo, destino, esperado)
                with contextlib.suppress(OSError):
                    archivo.unlink()
                limpiar(destino)
                return final, problemas
            except ProblemaError as e:
                motivo = str(e)
        if destino is not None or nombre == "DESTINO":
            problemas.append(f"{nombre}: {motivo}")
    limpiar(conf.pendientes)
    return None, problemas


def _anotar(conf: Conf, donde: Path, problemas: list[str], **mas: object) -> int:
    seguro = otro_disco(conf, donde)
    en_su_lugar = donde == conf.destino
    if en_su_lugar and not seguro:
        problemas = [*problemas, "DESTINO está en el mismo disco que los datos"]
    for p in problemas:
        decir(f"⚠ {p}")
    datos: dict[str, object] = {
        "paso": "",
        "intento": ahora(),
        "resultado": "al_dia" if en_su_lugar and seguro else "en_otro_lado",
        "motivo": " · ".join(problemas),
        "donde": str(donde),
        **mas,
    }
    if seguro:  # la que cuenta para el aviso del inicio: la que sobrevive a este disco
        datos["ultima_buena"] = ahora()
    guardar_estado(conf, **datos)
    return AL_DIA if en_su_lugar and seguro else EN_OTRO_LADO


def hacer(conf: Conf, motivo: str = "", por: str = "", pedido: str = "") -> int:
    """`por`: "pedido" (el botón del inicio), "sola" (nadie la hizo a tiempo) o "" (terminal)."""
    quien = {"por": por, "pedido": pedido}
    try:
        with de_a_una(conf):
            if not por_que_no(conf.destino):
                llevar_las_que_esperan(conf)
            esperar_a_la_ia(conf)
            antes = leer_estado(conf)
            huella = ""
            if anterior := buscar(conf, antes.get("archivo", "")):
                # Si nada cambió no se repite; pero solo si la anterior sigue ahí y entera.
                with contextlib.suppress(OSError):
                    if sha(anterior) == antes.get("sha256"):
                        huella = antes.get("huella", "")
            orden = ["crear", "--datos", "/app/data/prod", "--banco", "/app/data/banco"]
            orden += ["--salida", "/app/data/prod/respaldo/pendientes", "--motivo", motivo]
            orden += ["--version-del-sistema", version(conf), "--si-cambio", huella]
            orden += ["--claves", ",".join(nombres_de_claves(conf))]
            anotar_paso(conf, "juntando")
            r = imagen(conf, *orden)
            if r.get("sin_cambios"):
                decir(f"Nada cambió desde la última copia ({anterior.name}).")
                problema = por_que_no(conf.destino) if anterior.parent != conf.destino else ""
                avisos = [f"DESTINO: {problema}"] if problema else []
                return _anotar(
                    conf, anterior.parent, avisos, bytes=anterior.stat().st_size, **quien
                )
            for aviso in r["avisos"]:
                decir(f"  · {aviso}")
            if r["faltaban"]:
                decir(
                    f"⚠ Ya faltaban {len(r['faltaban'])} archivos en los datos: {r['faltaban'][0]}…"
                )
            anotar_paso(conf, "guardando")
            final, problemas = guardar(conf, conf.pendientes / r["archivo"], r["sha256"])
            donde = final.parent if final else conf.pendientes
            codigo = _anotar(
                conf,
                donde,
                problemas,
                **quien,
                **{k: r[k] for k in ("archivo", "sha256", "huella", "bytes")},
            )
            mb = r["bytes"] / 2**20
            decir(f"{'✓' if codigo == AL_DIA else '⚠'} {r['archivo']} ({mb:.0f} MB) en {donde}")
            if donde == conf.pendientes:
                decir("  Quedó en el disco de los datos: si ese disco falla, se pierde.")
            return codigo
    except (ProblemaError, OSError) as e:
        decir(f"✗ No se hizo la copia: {e}")
        with contextlib.suppress(OSError):
            conf.propia.mkdir(parents=True, exist_ok=True)
        guardar_estado(conf, paso="", intento=ahora(), resultado="fallo", motivo=str(e), **quien)
        return FALLO


def _hace(valor: object) -> timedelta | None:
    try:
        return datetime.now().astimezone() - datetime.fromisoformat(valor)
    except (TypeError, ValueError):
        return None


def se_hace_sola(estado: dict) -> bool:
    """Nadie tocó el botón a tiempo. Si la última quedó en esta PC, se prueba una vez por día."""
    buena, intento = _hace(estado.get("ultima_buena")), _hace(estado.get("intento"))
    if buena is not None and buena < timedelta(days=SOLA_A_LOS_DIAS):
        return False
    en_otro_lado = estado.get("resultado") == "en_otro_lado"
    return not (en_otro_lado and intento is not None and intento < timedelta(days=1))


def atender(conf: Conf) -> int:
    """Lo corre el sistema cuando aparece un pedido y una vez por hora."""
    ruta, pedido = conf.propia / "pedido.json", None
    try:
        crudo = ruta.read_text("utf-8")
        # Se anota antes de sacarlo, para que el inicio no crea por un instante que no pasa nada.
        anotar_paso(conf, "juntando")
        ruta.unlink()  # si quedara, el sistema lo volvería a atender sin fin
        pedido = ""
        with contextlib.suppress(ValueError, AttributeError):
            pedido = str(json.loads(crudo).get("id", ""))
    except FileNotFoundError:
        pass
    except (OSError, UnicodeDecodeError) as e:
        decir(f"✗ No se pudo tomar el pedido: {e}")
        return FALLO
    if pedido is not None:
        guardar_estado(conf, atiende=ahora())
        return hacer(conf, por="pedido", pedido=pedido)
    guardar_estado(conf, atiende=ahora(), paso="")  # si una anterior se cortó, no sigue girando
    if se_hace_sola(leer_estado(conf)):
        return hacer(conf, por="sola")
    return AL_DIA


def version(conf: Conf) -> str:
    try:
        return (conf.propia / "version").read_text("utf-8").strip()
    except OSError:
        return ""


# ── mirar ──


def carpetas(conf: Conf) -> list[Path]:
    return [c for c in (conf.destino, conf.destino_2, conf.pendientes) if c]


def buscar(conf: Conf, nombre: str) -> Path | None:
    if not nombre:
        return None
    return next((c / nombre for c in carpetas(conf) if (c / nombre).is_file()), None)


def lista(conf: Conf) -> int:
    todas = sorted(((p.name, p) for c in carpetas(conf) for p in copias_en(c)), reverse=True)
    for nombre, p in todas:
        fecha, hora, motivo = NOMBRE.match(nombre).groups()
        mb = p.stat().st_size / 2**20
        decir(f"{fecha} {hora[:2]}:{hora[2:4]}  {mb:5.0f} MB  {motivo or '':<20} {p.parent}")
    if not todas:
        decir("Todavía no hay ninguna copia.")
    return 0


def estado(conf: Conf) -> int:
    for nombre, destino in (("DESTINO", conf.destino), ("DESTINO_2", conf.destino_2)):
        if destino is None and nombre == "DESTINO_2":
            continue  # es opcional
        motivo = por_que_no(destino)
        if not motivo and not otro_disco(conf, destino):
            motivo = "está en el mismo disco que los datos"
        decir(f"{'⚠' if motivo else '✓'} {nombre}: {motivo or destino}")
    e = leer_estado(conf)
    decir(f"Última copia en otro disco: {e.get('ultima_buena', 'ninguna')}")
    if e.get("motivo"):
        decir(f"Último aviso: {e['motivo']}")
    decir(f"Copias esperando: {len(copias_en(conf.pendientes))}")
    return 0


def preparar(conf: Conf) -> int:
    codigo = 0
    for nombre, destino in (("DESTINO", conf.destino), ("DESTINO_2", conf.destino_2)):
        if destino is None:
            continue
        try:
            # La carpeta de arriba tiene que existir: crearla toda escondería un disco sin montar.
            destino.mkdir(exist_ok=True)
            (destino / MARCA).write_text(
                "Carpeta de las copias de Storymaker. No borrar.\n", "utf-8"
            )
        except OSError as e:
            decir(f"✗ {nombre}: no se pudo preparar {destino}: {e.strerror or e}")
            codigo = 1
            continue
        mismo = "" if otro_disco(conf, destino) else " (⚠ está en el mismo disco que los datos)"
        decir(f"✓ {nombre}: {destino}{mismo}")
    return codigo


# ── restaurar ──


def docker(*orden: str) -> None:
    r = subprocess.run(["docker", *orden], capture_output=True, text=True)
    if r.returncode:
        raise ProblemaError(f"docker {' '.join(orden)}: {r.stderr.strip()}")


def responde(conf: Conf, historias: int, espera_s: int = 90) -> str:
    """ "" si el sitio volvió con las historias de la copia; si no, qué pasó."""
    limite, motivo = time.monotonic() + espera_s, "no respondió"
    while time.monotonic() < limite:
        try:
            with urllib.request.urlopen(f"{conf.url}/api/v1/stories", timeout=5) as r:
                hay = len(json.load(r))
            return "" if hay == historias else f"volvió con {hay} historias y eran {historias}"
        except (OSError, ValueError) as e:
            motivo = f"no respondió ({e})"
            time.sleep(2)
    return motivo


def elegir(conf: Conf, fecha: str | None, archivo: Path | None) -> Path:
    if archivo:
        if not archivo.is_file():
            raise ProblemaError(f"no existe {archivo}")
        return archivo
    if not fecha or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha):
        raise ProblemaError("falta la fecha, así: FECHA=2027-01-31")
    hay = [p for c in carpetas(conf) for p in copias_en(c) if NOMBRE.match(p.name)[1] == fecha]
    if not hay:
        fechas = sorted({NOMBRE.match(p.name)[1] for c in carpetas(conf) for p in copias_en(c)})
        raise ProblemaError(
            f"no hay copia del {fecha}. Hay de: {', '.join(fechas) or 'ninguna fecha'}"
        )
    return max(hay, key=lambda p: p.name)  # la última de ese día


def en_curso(conf: Conf) -> int:
    """Trabajos de la IA sin terminar. Una base que no se puede leer no frena: lo dirá la copia."""
    try:
        con = sqlite3.connect(f"file:{conf.datos / 'stories.db'}?mode=ro", uri=True, timeout=10)
        try:
            return con.execute(
                "SELECT count(*) FROM generation_job WHERE status IN ('queued', 'running')"
            ).fetchone()[0]
        finally:
            con.close()
    except sqlite3.Error:
        return 0


def esperar_a_la_ia(conf: Conf, hasta_s: int = ESPERA_IA_S) -> None:
    """Espera un rato. Si no termina, copia igual: la base sale entera; falta solo lo que se
    está haciendo, que entra en la copia siguiente."""
    limite = time.monotonic() + hasta_s
    while n := en_curso(conf):
        anotar_paso(conf, "esperando")
        if time.monotonic() >= limite:
            decir(
                f"⚠ Siguen {n} trabajo(s) de la IA: se copia igual, sin lo que está a medio hacer"
            )
            return
        time.sleep(30)


def restaurar(
    conf: Conf,
    fecha: str | None,
    archivo: Path | None,
    sin_copia_previa: bool,
    preguntar: Callable[[str], str] = input,
) -> int:
    try:
        elegida = elegir(conf, fecha, archivo)
        conf.pendientes.mkdir(parents=True, exist_ok=True)
        entrada = conf.propia / "entrada"
        entrada.mkdir(exist_ok=True)
        try:
            aca = copiar(elegida, entrada, sha(elegida))
            adentro = f"/app/data/prod/respaldo/entrada/{aca.name}"
            decir(f"Comprobando {elegida.name}…")
            r = imagen(conf, "comprobar", adentro)
            c = r["cuentas"]
            decir(
                f"Es del {r['fecha'][:16].replace('T', ' ')}: {c.get('story', 0)} historias, "
                f"{c.get('generated_narrative', 0)} relatos, {c.get('idea', 0)} ideas, "
                f"{c.get('thumbnail', 0)} miniaturas."
            )
            if n := en_curso(conf):
                raise ProblemaError(f"hay {n} trabajo(s) de la IA en curso: esperá a que terminen")
            decir("Todo lo que se hizo después de esa fecha deja de verse en el sitio.")
            dia = r["fecha"][:10]
            if preguntar(f"Para seguir escribí la fecha ({dia}): ").strip() != dia:
                decir("No se tocó nada.")
                return FALLO
            if sin_copia_previa:
                decir("⚠ Sin copia de cómo está hoy (igual queda guardado aparte).")
            elif hacer(conf, "antes-de-restaurar") == FALLO:
                raise ProblemaError(
                    "no se pudo copiar cómo está hoy, así que no se tocó nada. Si los datos de hoy "
                    "ya están rotos, repetilo con --sin-copia-previa"
                )
            return _mudar(conf, adentro, c.get("story", 0))
        finally:
            shutil.rmtree(entrada, ignore_errors=True)
    except (ProblemaError, OSError) as e:
        decir(f"✗ No se restauró: {e}")
        return FALLO


def _mudar(conf: Conf, adentro: str, historias: int) -> int:
    decir("Frenando el sitio…")
    aparte = ""
    try:
        docker("stop", conf.ui, conf.api)
        aparte = imagen(conf, "poner", adentro, "--datos", "/app/data/prod")["aparte"]
        docker("start", conf.api, conf.ui)
        if problema := responde(conf, historias):
            raise ProblemaError(f"el sitio {problema}")
    except (ProblemaError, KeyboardInterrupt) as e:
        decir(f"✗ {e or 'Se interrumpió'}. Vuelvo a dejar todo como estaba…")
        if aparte:
            docker("stop", conf.ui, conf.api)
            imagen(conf, "deshacer", aparte, "--datos", "/app/data/prod")
        docker("start", conf.api, conf.ui)
        decir("Quedó todo como estaba.")
        return FALLO
    restaurar_banco(conf, adentro)
    decir(f"✓ Listo. Lo que había quedó entero en {conf.datos / aparte}")
    return AL_DIA


def restaurar_banco(conf: Conf, adentro: str) -> None:
    """El banco lo comparten dev y prod: se pone lo que falte y no se pisa lo que haya."""
    import tarfile

    puestos = distintos = 0
    try:
        with tarfile.open(conf.datos / Path(adentro).relative_to("/app/data/prod")) as tar:
            for m in tar.getmembers():
                if not m.isfile() or not m.name.startswith("banco/") or ".." in m.name:
                    continue
                destino = conf.banco / m.name.removeprefix("banco/")
                if destino.exists():
                    distintos += destino.stat().st_size != m.size
                    continue
                destino.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(m) as a, destino.open("wb") as b:
                    shutil.copyfileobj(a, b)
                puestos += 1
    except (OSError, tarfile.TarError) as e:
        decir(f"⚠ No se pudo revisar el banco de la Calabaza: {e}")
    if puestos:
        decir(f"  · se repusieron {puestos} archivos del banco de la Calabaza")
    if distintos:
        decir(f"  · {distintos} archivos del banco cambiaron desde esa copia: quedan los de ahora")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="La copia para volver a una fecha (Spec-990)")
    sub = p.add_subparsers(dest="que", required=True)
    sub.add_parser("hacer").add_argument("--motivo", default="", choices=["", "antes-de-pase"])
    for nombre in ("lista", "estado", "preparar", "atender"):
        sub.add_parser(nombre)
    r = sub.add_parser("restaurar")
    r.add_argument("fecha", nargs="?")
    r.add_argument("--archivo", type=Path)
    r.add_argument("--sin-copia-previa", action="store_true")
    a = p.parse_args(argv)
    conf = leer_conf()
    if a.que == "hacer":
        return hacer(conf, a.motivo)
    if a.que == "restaurar":
        return restaurar(conf, a.fecha, a.archivo, a.sin_copia_previa)
    ordenes = {"lista": lista, "estado": estado, "preparar": preparar, "atender": atender}
    return ordenes[a.que](conf)


if __name__ == "__main__":
    sys.exit(main())
