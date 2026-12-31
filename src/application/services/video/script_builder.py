"""De la respuesta de la IA al paquete guardado (Spec-610 §3.2), con sus chequeos.

Nada de esto llama a la IA: revisa lo que devolvió y, si algo no cumple, devuelve la
lista de problemas (para el reintento). Si cumple, arma el `VideoScript`: énfasis a
posiciones, tipos al azar con la semilla de la variante, transiciones de la lista y el
lector propuesto según quién narra.
"""

import hashlib
import re
from uuid import UUID

from src.application.services.narrative_acts import NarrativeActs, structure_of_acts
from src.application.services.template_loader import TemplateLoader
from src.application.services.video import type_mix
from src.application.services.video.config import VideoConfig
from src.application.services.video.schema import BloqueIA, MomentoIA, PaqueteIA
from src.domain.video import Mark, PresenterLines, ReadingBlock, VideoScript, VisualMoment

# Un largo de la calabaza fuera del rango se acepta hasta este margen: el modelo cuenta
# palabras a ojo, y una intro de 85 palabras en vez de 80 no justifica rearmar todo.
MARGEN_LARGO = 0.25


def tope(hasta: int) -> int:
    """Desde cuántas palabras se considera largo (también lo avisa «Lo que dice», Spec-920)."""
    return int(hasta * (1 + MARGEN_LARGO))


_NEGATED = re.compile(r"\b(?:no|without)\s+\w+", re.I)


def narrative_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]


def words_of(text: str) -> list[str]:
    return text.split()


def _key(word: str) -> str:
    """Una palabra para comparar: minúsculas y sin signos alrededor («¿Qué?» → «qué»)."""
    return re.sub(r"^\W+|\W+$", "", word.lower())


def find_phrase(tokens: list[str], phrase: str, taken: set[int]) -> tuple[int, int] | None:
    """Primera aparición de `phrase` en `tokens` que no pisa posiciones ya marcadas."""
    wanted = [_key(w) for w in phrase.split() if _key(w)]
    if not wanted:
        return None
    keys = [_key(t) for t in tokens]
    for start in range(len(keys) - len(wanted) + 1):
        span = range(start, start + len(wanted))
        if keys[start : start + len(wanted)] == wanted and not taken.intersection(span):
            return start, start + len(wanted) - 1
    return None


def _cover(items: list, counts: dict[int, int]) -> list | None:
    """Los mismos ítems, con rangos que cubren cada acto entero, en orden y sin pisarse. Un
    párrafo que nadie tomó va con el ítem de antes (los primeros, con el primero). None si un
    acto no tiene ninguno."""
    out: list = []
    for act, total in counts.items():
        if not total:
            continue
        own = sorted((x for x in items if x.acto == act), key=lambda x: (x.desde, x.hasta))
        own = [x for x in own if x.desde <= total and x.hasta >= 1]
        starts: list[tuple[int, object]] = []
        for x in own:
            start = max(x.desde, starts[-1][0] + 1 if starts else 1)
            if start <= min(x.hasta, total):
                starts.append((start, x))
        if not starts:
            return None
        for k, (start, x) in enumerate(starts):
            end = starts[k + 1][0] - 1 if k + 1 < len(starts) else total
            out.append(x.model_copy(update={"desde": 1 if k == 0 else start, "hasta": end}))
    return out


def _spread(items: list, counts: dict[int, int]) -> list:
    """Si ningún ítem de un acto cae en sus párrafos (los numeró de corrido con los de antes), se
    reparten por orden. Los de un acto que no existe se van."""
    out: list = []
    for act, total in counts.items():
        own = [x for x in items if x.acto == act]
        if own and total and not any(max(x.desde, 1) <= min(x.hasta, total) for x in own):
            own = sorted(own, key=lambda x: (x.desde, x.hasta))[:total]
            starts = [1 + k * total // len(own) for k in range(len(own))]
            own = [
                x.model_copy(update={"desde": s, "hasta": e - 1})
                for x, s, e in zip(own, starts, [*starts[1:], total + 1], strict=True)
            ]
        out += own
    return out


class VideoScriptBuilder:
    def __init__(self, config: VideoConfig, templates: TemplateLoader | None = None) -> None:
        self.config = config
        self.templates = templates or TemplateLoader()

    # ── Chequeos ─────────────────────────────────────────────────────────────

    def check(self, paquete: PaqueteIA, narrative: NarrativeActs) -> list[str]:
        """Lo que no cumple (texto para la IA en el reintento); vacío si está todo bien."""
        f = self.templates.fragment
        problems: list[str] = []
        counts = {n: len(narrative.paragraphs(n)) for n in narrative.numbers()}
        for label, items in (
            ("video/problemas/bloques_cobertura", paquete.bloques),
            ("video/problemas/momentos_cobertura", paquete.momentos),
        ):
            problems += self._coverage(label, items, counts)
        # Spec-930: un énfasis mal copiado no es un problema; `build` saltea esa marca.
        total = sum(counts.values())
        # Spec-650/750: los momentos según el largo del relato.
        rango = self.config.biblia.para(structure_of_acts(narrative)).momentos
        desde, hasta = min(rango.desde, total), min(rango.hasta, total)
        if not desde <= len(paquete.momentos) <= hasta:
            problems.append(
                f(
                    "video/problemas/momentos_cantidad",
                    cantidad=len(paquete.momentos),
                    desde=desde,
                    hasta=hasta,
                )
            )
        for i, m in enumerate(paquete.momentos, start=1):
            word = self._forbidden(f"{m.prompt_imagen} {m.prompt_movimiento}")
            if word:
                problems.append(f("video/problemas/prohibida", momento=i, palabra=word))
        problems += self._presenter_checks(paquete)
        return problems

    def _coverage(self, label: str, items, counts: dict[int, int]) -> list[str]:
        f = self.templates.fragment
        problems = []
        per_act: dict[int, list[int]] = {}
        for item in items:
            if item.acto not in counts:
                problems.append(f("video/problemas/acto_inexistente", acto=item.acto))
                continue
            per_act.setdefault(item.acto, []).extend(range(item.desde, item.hasta + 1))
        for act, total in counts.items():
            covered = per_act.get(act, [])
            details = []
            missing = [n for n in range(1, total + 1) if n not in covered]
            repeated = sorted({n for n in covered if covered.count(n) > 1})
            beyond = sorted({n for n in covered if n > total})
            if missing:
                details.append(f("video/problemas/faltan", numeros=_numbers(missing)))
            if repeated:
                details.append(f("video/problemas/repetidos", numeros=_numbers(repeated)))
            for n in beyond:
                details.append(f("video/problemas/no_existe", numero=n, total=total))
            if details:
                problems.append(f(label, acto=act, detalle="; ".join(details)))
        return problems

    def _forbidden(self, prompt: str) -> str | None:
        """Una palabra prohibida del prompt, sin contar las negadas («no people»)."""
        text = _NEGATED.sub(" ", prompt)
        for word in self.config.biblia.palabras_prohibidas:
            if re.search(rf"\b{re.escape(word)}\b", text, re.I):
                return word
        return None

    def _presenter_checks(self, paquete: PaqueteIA) -> list[str]:
        f = self.templates.fragment
        p = self.config.presentador
        problems = []
        for part, campo, rango in (
            ("largo_intro", "intro", p.intro.palabras),
            ("largo_outro", "outro_publico", p.outro.palabras),
            ("largo_outro", "outro_consejo", p.outro.palabras),
        ):
            n = len(getattr(paquete, campo).split())
            if not rango.desde * (1 - MARGEN_LARGO) <= n <= tope(rango.hasta):
                problems.append(
                    f(
                        f"video/problemas/{part}",
                        campo=campo,
                        palabras=n,
                        desde=rango.desde,
                        hasta=rango.hasta,
                    )
                )
        return problems

    @staticmethod
    def _block_tokens(block, narrative: NarrativeActs) -> list[str]:
        paragraphs = narrative.paragraphs(block.acto)[block.desde - 1 : block.hasta]
        return [w for p in paragraphs for w in words_of(p)]

    # ── Arreglo sin IA (Spec-930) ────────────────────────────────────────────

    def repair(
        self, paquete: PaqueteIA, narrative: NarrativeActs, *, last: bool = False
    ) -> PaqueteIA | None:
        """El paquete con los rangos acomodados para que cada párrafo quede en un solo bloque y
        en un solo momento. None si conviene volver a pedirlo: a un acto le falta todo, o un
        prompt pide algo que no puede salir en pantalla. En el `last` intento, a ese prompt se le
        saca la parte que lo pide, lo mal numerado se reparte por orden y a un acto vacío se lo
        completa. Lo demás (un momento de
        más, un texto largo) se ve y se cambia en la página."""
        counts = {n: len(narrative.paragraphs(n)) for n in narrative.numbers()}
        bloques = list(paquete.bloques)
        momentos = list(paquete.momentos)
        if last:
            momentos = [self._clean_moment(m) for m in momentos]
            momentos = _spread(momentos, counts)
            bloques = _spread(bloques, counts)
            bloques += [
                BloqueIA(acto=n, desde=1, hasta=t, indicacion="", enfasis=[], pausa="larga")
                for n, t in counts.items()
                if t and not any(b.acto == n for b in bloques)
            ]
            # Un acto sin ninguna imagen toma la del acto más cercano: se cambia en la página.
            momentos += [
                min(momentos, key=lambda m: abs(m.acto - n)).model_copy(
                    update={"acto": n, "desde": 1, "hasta": t}
                )
                for n, t in counts.items()
                if t and momentos and not any(m.acto == n for m in momentos)
            ]
        if any(self._forbidden(f"{m.prompt_imagen} {m.prompt_movimiento}") for m in momentos):
            return None
        bloques, momentos = _cover(bloques, counts), _cover(momentos, counts)
        if bloques is None or momentos is None:
            return None
        return paquete.model_copy(update={"bloques": bloques, "momentos": momentos})

    def _clean_moment(self, m: MomentoIA) -> MomentoIA:
        """El momento sin las partes de sus prompts (entre comas o puntos) que piden a alguien.
        Si no queda nada, va el lugar."""

        def clean(prompt: str) -> str:
            if not self._forbidden(prompt):
                return prompt
            parts = re.split(r"(?<=[,.;])\s+", prompt)
            return " ".join(p for p in parts if not self._forbidden(p)).strip(" ,;") or m.lugar

        return m.model_copy(
            update={
                "prompt_imagen": clean(m.prompt_imagen),
                "prompt_movimiento": clean(m.prompt_movimiento),
            }
        )

    # ── Armado ───────────────────────────────────────────────────────────────

    def build(
        self, paquete: PaqueteIA, narrative: NarrativeActs, narrative_id: UUID, content: str
    ) -> VideoScript:
        """El paquete listo para guardar. Se llama solo si `check()` no dio problemas."""
        cfg = self.config
        bloques = sorted(paquete.bloques, key=lambda b: (b.acto, b.desde))
        momentos = sorted(paquete.momentos, key=lambda m: (m.acto, m.desde))
        seed = type_mix.seed_for(narrative_id)
        biblia = cfg.biblia.para(structure_of_acts(narrative))  # Spec-650/750
        tipos = type_mix.assign([m.fuerte for m in momentos], biblia, seed)
        transiciones = {t.lower(): t for t in cfg.biblia.transiciones}
        return VideoScript(
            narrative_id=narrative_id,
            narra=paquete.narra,
            lector=cfg.lectores.propuesto(paquete.narra),
            bloques=[self._block(b, narrative) for b in bloques],
            momentos=[
                VisualMoment(
                    acto=m.acto,
                    desde=m.desde,
                    hasta=m.hasta,
                    fuerte=m.fuerte,
                    tipo=tipo,
                    que_se_ve=m.que_se_ve.strip(),
                    lugar=m.lugar.strip(),
                    prompt_imagen=m.prompt_imagen.strip(),
                    prompt_movimiento=m.prompt_movimiento.strip(),
                    transicion=transiciones.get(m.transicion.strip().lower(), "Corte"),
                    sonido=m.sonido.strip(),
                )
                for m, tipo in zip(momentos, tipos, strict=True)
            ],
            calabaza=PresenterLines(
                intro=paquete.intro.strip(),
                outro=paquete.outro_publico.strip(),  # la primera; Lucas puede pasar a la otra
                outros={
                    "publico": paquete.outro_publico.strip(),
                    "consejo": paquete.outro_consejo.strip(),
                },
            ),
            parrafos_por_acto={n: len(narrative.paragraphs(n)) for n in narrative.numbers()},
            narrative_hash=narrative_hash(content),
            seed=seed,
        )

    def _block(self, b: BloqueIA, narrative: NarrativeActs) -> ReadingBlock:
        tokens = self._block_tokens(b, narrative)
        taken: set[int] = set()
        marks = []
        for phrase in b.enfasis:
            found = find_phrase(tokens, phrase, taken)
            if found is None:
                continue
            taken.update(range(found[0], found[1] + 1))
            marks.append(
                Mark(
                    desde_palabra=found[0],
                    hasta_palabra=found[1],
                    texto=" ".join(tokens[found[0] : found[1] + 1]),
                )
            )
        return ReadingBlock(
            acto=b.acto,
            desde=b.desde,
            hasta=b.hasta,
            indicacion=b.indicacion.strip(),
            pausa=b.pausa,
            marcas=sorted(marks, key=lambda m: m.desde_palabra),
        )


def _numbers(numbers: list[int]) -> str:
    return ", ".join(str(n) for n in numbers)
