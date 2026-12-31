"""El plan de tomas (Spec-830 C2), Python puro y determinístico: la voz en tramos, un plano y una
pose por tramo. El plano y la pose salen del hash del texto del tramo, así una oración que no
cambió conserva su pose y sus tomas aunque cambie otra (principio 4)."""

import json
import re
from pathlib import Path

from src.application.services.calabaza.audio import hash_archivo, silencio_del_medio
from src.application.services.calabaza.banco import hojita
from src.application.services.calabaza.config import Biblioteca, Config, prompt, prompt_banco
from src.application.services.calabaza.estado import Estado, Frase, Tramo, huella
from src.application.services.calabaza.movimientos import plano_de


def partir_texto(txt: str, donde: float) -> tuple[str, str]:
    """El texto en dos, en la puntuación más cercana a `donde` (0–1); sin puntuación, la
    palabra más cercana (S2d)."""
    palabras = txt.split()
    if len(palabras) < 2:
        return txt, ""
    largo = len(txt)
    pos, candidatos = 0, []
    for k, p in enumerate(palabras[:-1], start=1):
        pos += len(p) + 1
        pausa = p.endswith((",", "...", "…", ":", ";")) or palabras[k] in ("...", "…")
        extra = 1 if palabras[k] in ("...", "…") and k + 1 < len(palabras) else 0
        candidatos.append((not pausa, abs(pos / largo - donde), k + extra))
    _, _, k = min(candidatos)
    return " ".join(palabras[:k]), " ".join(palabras[k:])


Dichas = list[tuple[str, float, float]]


def _entre(dichas: Dichas, desde: float, hasta: float) -> Dichas:
    """Las palabras de ese pedazo: cada una cae en uno solo, por su mitad."""
    return [d for d in dichas if desde <= (d[1] + d[2]) / 2 < hasta]


def partir_por_lo_dicho(txt: str, corte: float, dichas: Dichas) -> tuple[str, str]:
    """El texto en dos, donde lo parte la voz (Spec-910). Whisper puede oír una palabra de más o
    de menos: se busca la proporción, no el número."""
    palabras = [p for p in txt.split() if re.search(r"\w", p)]
    k = round(len(palabras) * len(_entre(dichas, 0, corte)) / len(dichas))
    k = min(max(k, 1), len(palabras) - 1)
    return " ".join(palabras[:k]), " ".join(palabras[k:])


def _numero(texto: str) -> int:
    return int(huella(texto), 16)


# oración, desde_o, hasta_o, dura, texto
Pieza = tuple[int, float, float, float, str]


def cortar(estado: Estado, cual: str, carpeta: Path, cfg: Config) -> list[Pieza]:
    """La voz en tramos: uno por oración, y las largas en dos por su silencio del medio."""
    piezas: list[Pieza] = []
    for k, o in enumerate(estado.oraciones):
        cola = cfg.voz.pausa_s if k < len(estado.oraciones) - 1 else cfg.voz.cola_s.get(cual, 0.5)
        corte = None
        if o.dura > cfg.plan.tramo_max_s:
            corte = silencio_del_medio(carpeta / o.archivo, cfg.plan.silencio_min_s)
        if corte:
            dichas = estado.escuchadas.get(o.hash)
            if dichas and len(o.texto.split()) > 1:
                a, b = partir_por_lo_dicho(o.texto, corte, dichas)
            else:
                a, b = partir_texto(o.texto, corte / o.dura)
            if b:
                piezas.append((k, 0.0, corte, corte, a))
                piezas.append((k, corte, o.dura, o.dura - corte + cola, b))
                continue
        piezas.append((k, 0.0, o.dura, o.dura + cola, o.texto))
    return piezas


def _inicios(estado: Estado, cfg: Config) -> list[float]:
    """Cuándo empieza cada oración en la voz entera."""
    inicios, t = [], 0.0
    for o in estado.oraciones:
        inicios.append(t)
        t += o.dura + cfg.voz.pausa_s
    return inicios


def planificar(estado: Estado, cual: str, carpeta: Path, cfg: Config, bib: Biblioteca) -> None:
    """Llena `estado.tramos` desde las oraciones. No toca las tomas: las reusa por clave."""
    piezas = cortar(estado, cual, carpeta, cfg)
    inicios = _inicios(estado, cfg)
    tramos: list[Tramo] = []
    medios = 0
    for i, (k, desde_o, hasta_o, dura, texto) in enumerate(piezas):
        h = _numero(texto)
        if i == 0:
            plano = "medio"
        elif (
            h % cfg.plan.medio_cada == 0
            and medios < cfg.plan.tope_medio
            and tramos[-1].plano != "medio"
        ):
            plano = "medio"
        else:
            plano = "cerca"
        medios += plano == "medio"
        poses = [p.pose for p in bib.poses[plano]]
        pose = poses[h % len(poses)]
        if tramos and tramos[-1].pose == pose:
            pose = poses[(h + 1) % len(poses)]
        o = estado.oraciones[k]
        clave = huella(
            o.hash,
            round(desde_o, 3),
            round(hasta_o, 3),
            round(dura, 3),
            plano,
            pose,
            prompt(plano),
            cfg.tomas.model_dump_json(include={"receta", "escala_audio", "ancho_1", "alto_1"}),
            hash_archivo(bib.archivo(bib.pose(plano, pose))),  # cambiar la imagen rehace sus tomas
        )
        tramos.append(
            Tramo(
                n=i + 1,
                oracion=k,
                desde_o=round(desde_o, 3),
                hasta_o=round(hasta_o, 3),
                desde=round(inicios[k] + desde_o, 3),
                dura=round(dura, 3),
                texto=texto,
                plano=plano,
                pose=pose,
                clave=clave,
            )
        )
    estado.tramos = tramos


# ── con el banco de movimientos (Spec-910 P4) ────────────────────────────────


def frases(estado: Estado, cual: str, carpeta: Path, cfg: Config) -> None:
    """Llena `estado.frases` desde la voz; las que no cambiaron conservan su movimiento."""
    antes = {f.clave: f for f in estado.frases}
    nuevas: list[Frase] = []
    veces: dict[str, int] = {}
    for k, desde_o, hasta_o, dura, texto in cortar(estado, cual, carpeta, cfg):
        o = estado.oraciones[k]
        base = huella(o.hash, round(desde_o, 3), round(hasta_o, 3), round(dura, 3))
        veces[base] = veces.get(base, 0) + 1
        clave = f"{base}-{veces[base]}"  # la misma oración dos veces son dos frases
        f = antes.get(clave) or Frase(clave=clave, texto=texto, dura=round(dura, 3))
        f.texto = texto
        f.dichas = [
            (w, round(i - desde_o, 2), round(h - desde_o, 2))
            for w, i, h in _entre(estado.escuchadas.get(o.hash, []), desde_o, hasta_o)
        ]
        nuevas.append(f)
    estado.frases = nuevas


def hojita_de(tramo: Tramo) -> dict:
    return hojita(tramo.movimiento, tramo.dura, tramo.segundo, tramo.plano)


def planificar_banco(
    estado: Estado, cual: str, carpeta: Path, cfg: Config, bib: Biblioteca
) -> None:
    """Llena `estado.tramos` desde las frases ya elegidas. Las tomas se reusan por clave: cambiar
    el movimiento de una frase rehace solo esa."""
    inicios = _inicios(estado, cfg)
    tramos: list[Tramo] = []
    piezas = cortar(estado, cual, carpeta, cfg)
    for i, (f, (k, desde_o, hasta_o, dura, texto)) in enumerate(
        zip(estado.frases, piezas, strict=True)
    ):
        plano = plano_de(i, len(piezas), cual)
        h = hojita(f.movimiento, round(dura, 3), f.segundo, plano)
        pose = h["pose"].rsplit("_", 1)[0]
        clave = huella(
            "banco",
            f.clave,
            json.dumps(h, sort_keys=True, ensure_ascii=False),
            prompt_banco(plano, h["gesto"]),
            cfg.tomas.model_dump_json(include={"receta", "escala_audio", "ancho_1", "alto_1"}),
            hash_archivo(bib.archivo(bib.pose(plano, pose))),
        )
        tramos.append(
            Tramo(
                n=i + 1,
                oracion=k,
                desde_o=round(desde_o, 3),
                hasta_o=round(hasta_o, 3),
                desde=round(inicios[k] + desde_o, 3),
                dura=round(dura, 3),
                texto=texto,
                plano=plano,
                pose=pose,
                clave=clave,
                movimiento=f.movimiento,
                segundo=f.segundo,
            )
        )
    estado.tramos = tramos
