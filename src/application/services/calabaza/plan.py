"""El plan de tomas (Spec-830 C2), Python puro y determinístico: la voz en tramos, un plano y una
pose por tramo. El plano y la pose salen del hash del texto del tramo, así una oración que no
cambió conserva su pose y sus tomas aunque cambie otra (principio 4)."""

from pathlib import Path

from src.application.services.calabaza.audio import hash_archivo, silencio_del_medio
from src.application.services.calabaza.config import Biblioteca, Config, prompt
from src.application.services.calabaza.estado import Estado, Tramo, huella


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


def _numero(texto: str) -> int:
    return int(huella(texto), 16)


def planificar(estado: Estado, cual: str, carpeta: Path, cfg: Config, bib: Biblioteca) -> None:
    """Llena `estado.tramos` desde las oraciones. No toca las tomas: las reusa por clave."""
    piezas: list[
        tuple[int, float, float, float, str]
    ] = []  # oración, desde_o, hasta_o, dura, texto
    for k, o in enumerate(estado.oraciones):
        cola = cfg.voz.pausa_s if k < len(estado.oraciones) - 1 else cfg.voz.cola_s.get(cual, 0.5)
        corte = None
        if o.dura > cfg.plan.tramo_max_s:
            corte = silencio_del_medio(carpeta / o.archivo, cfg.plan.silencio_min_s)
        if corte:
            a, b = partir_texto(o.texto, corte / o.dura)
            if b:
                piezas.append((k, 0.0, corte, corte, a))
                piezas.append((k, corte, o.dura, o.dura - corte + cola, b))
                continue
        piezas.append((k, 0.0, o.dura, o.dura + cola, o.texto))

    inicios, t = [], 0.0
    for o in estado.oraciones:
        inicios.append(t)
        t += o.dura + cfg.voz.pausa_s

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
