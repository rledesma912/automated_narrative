"""Spec-870 §2.2: qué versión del relato mira cada tarjeta de «Para el video».

- La versión que se mira: la más nueva **con guion**; si ninguna tiene, la más nueva.
- `nueva_sin_guion_id` (D3): la versión más nueva de la historia, si es más nueva que la
  que tiene guion y no tiene guion (la tarjeta ofrece armarlo).
- Orden: por la versión más nueva de cada historia, de la más nueva a la más vieja.

Sin I/O: recibe las versiones (una fila por `generated_narrative`) y decide.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Version:
    story_id: str
    title: str
    structure: str
    narrative_id: str
    created_at: str  # ISO: se ordena como texto
    con_guion: bool


@dataclass(frozen=True)
class HistoriaVideo:
    story_id: str
    title: str
    structure: str
    narrative_id: str
    con_guion: bool
    nueva_sin_guion_id: str | None


def elegir(versiones: list[Version]) -> list[HistoriaVideo]:
    por_historia: dict[str, list[Version]] = {}
    for v in versiones:
        por_historia.setdefault(v.story_id, []).append(v)

    historias: list[tuple[str, HistoriaVideo]] = []
    for vs in por_historia.values():
        vs.sort(key=lambda v: v.created_at, reverse=True)
        mas_nueva = vs[0]
        con_guion = next((v for v in vs if v.con_guion), None)
        mirada = con_guion or mas_nueva
        nueva = mas_nueva.narrative_id if con_guion and mas_nueva is not con_guion else None
        historias.append(
            (
                mas_nueva.created_at,
                HistoriaVideo(
                    story_id=mas_nueva.story_id,
                    title=mas_nueva.title,
                    structure=mas_nueva.structure,
                    narrative_id=mirada.narrative_id,
                    con_guion=mirada.con_guion,
                    nueva_sin_guion_id=nueva,
                ),
            )
        )
    historias.sort(key=lambda par: par[0], reverse=True)
    return [h for _, h in historias]
