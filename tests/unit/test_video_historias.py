"""Spec-870 T1.1: qué versión del relato mira cada tarjeta de «Para el video» (§2.2, D3)."""

from src.application.services.video.historias import Version, elegir


def _v(story: str, nid: str, fecha: str, guion: bool = False, structure: str = "medio") -> Version:
    return Version(
        story_id=story,
        title=f"Historia {story}",
        structure=structure,
        narrative_id=nid,
        created_at=fecha,
        con_guion=guion,
    )


def test_sin_versiones_no_hay_tarjetas():
    assert elegir([]) == []


def test_una_version_sin_guion():
    [h] = elegir([_v("a", "a1", "2026-12-01T10:00")])
    assert (h.narrative_id, h.con_guion, h.nueva_sin_guion_id) == ("a1", False, None)


def test_la_vieja_con_guion_y_una_nueva_sin_guion():
    [h] = elegir([_v("a", "a1", "2026-12-01T10:00", guion=True), _v("a", "a2", "2026-12-02T10:00")])
    assert (h.narrative_id, h.con_guion, h.nueva_sin_guion_id) == ("a1", True, "a2")


def test_la_nueva_con_guion_y_una_vieja_sin_guion():
    [h] = elegir([_v("a", "a1", "2026-12-01T10:00"), _v("a", "a2", "2026-12-02T10:00", guion=True)])
    assert (h.narrative_id, h.con_guion, h.nueva_sin_guion_id) == ("a2", True, None)


def test_dos_con_guion_mira_la_mas_nueva():
    [h] = elegir(
        [
            _v("a", "a2", "2026-12-02T10:00", guion=True),
            _v("a", "a1", "2026-12-01T10:00", guion=True),
        ]
    )
    assert (h.narrative_id, h.nueva_sin_guion_id) == ("a2", None)


def test_sin_guion_mira_la_mas_nueva():
    [h] = elegir([_v("a", "a1", "2026-12-01T10:00"), _v("a", "a2", "2026-12-02T10:00")])
    assert (h.narrative_id, h.con_guion) == ("a2", False)


def test_orden_por_la_version_mas_nueva_de_cada_historia():
    historias = elegir(
        [
            _v("vieja", "v1", "2026-11-01T10:00"),
            _v("nueva", "n1", "2026-11-02T10:00", guion=True),
            _v("vieja", "v2", "2026-12-03T10:00"),
        ]
    )
    # «vieja» tiene la versión más nueva de todas: va primero.
    assert [h.story_id for h in historias] == ["vieja", "nueva"]
    assert historias[0].title == "Historia vieja"
