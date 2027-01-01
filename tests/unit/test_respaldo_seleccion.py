"""Spec-990 D5–D7: qué entra en la copia."""

from src.application.services.respaldo.seleccion import calabaza, miniatura


def _foto(n: int, letra: str, **mas) -> dict:
    return {"template": letra, "file": f"tanda_{n}/{letra}.jpg", **mas}


def _mini(*tandas: list[dict], titulos: dict[int, list[dict]] | None = None) -> dict:
    return {
        "input": {"character_sketch": "bocetos/p.png", "scene_sketch": "bocetos/e.png"},
        "parts": {"figura": {"file": "piezas/f.png"}},
        "batches": [
            {"n": n, "images": fotos, "titles": (titulos or {}).get(n, [])}
            for n, fotos in enumerate(tandas, 1)
        ],
    }


def _fotos(s) -> set[str]:
    return {a for a in s.archivos if a.startswith("tanda_")}


def test_sin_elegir_van_todas():
    s = miniatura(_mini([_foto(1, "a"), _foto(1, "b")], [_foto(2, "a")]))
    assert _fotos(s) == {"tanda_1/a.jpg", "tanda_1/b.jpg", "tanda_2/a.jpg"}
    assert {"bocetos/p.png", "bocetos/e.png", "piezas/f.png"} <= s.archivos
    # Para cambiar color y texto: solo las de la última tanda.
    assert s.opcionales == {"tanda_2/a_sin_color.png", "tanda_2/a_alfa.png"}


def test_con_elegida_van_esa_y_las_tandas_de_despues():
    original = _mini(
        [_foto(1, "a")],
        [_foto(2, "a", elegida=True), _foto(2, "b")],
        [_foto(3, "a"), _foto(3, "b")],
    )
    s = miniatura(original)
    assert _fotos(s) == {"tanda_2/a.jpg", "tanda_3/a.jpg", "tanda_3/b.jpg"}
    assert [t["n"] for t in s.datos["batches"]] == [2, 3]
    assert "tanda_2/a_alfa.png" in s.opcionales
    assert len(original["batches"]) == 3  # lo de verdad no se toca


def test_elegir_la_copia_con_texto_lleva_su_foto_y_tener_texto_no_cuenta():
    texto = {"template": "b", "file": "tanda_1/titulo_grande.jpg"}
    fotos = [_foto(1, "a"), _foto(1, "b")]
    assert len(_fotos(miniatura(_mini(fotos, titulos={1: [texto]})))) == 3
    s = miniatura(_mini(fotos, titulos={1: [{**texto, "elegida": True}]}))
    assert _fotos(s) == {"tanda_1/b.jpg", "tanda_1/titulo_grande.jpg"}


def test_una_ruta_que_se_escapa_no_entra():
    s = miniatura(_mini([{"template": "a", "file": "../../otro.jpg"}]))
    assert not _fotos(s) and "../../otro.jpg" not in s.archivos


def test_calabaza_la_elegida_o_todas_las_de_la_frase():
    def toma(s):
        return {"semilla": s, "archivo": f"tomas/{s}.mp4", "ver": f"tomas/{s}v.mp4"}

    s = calabaza(
        {
            "voz": "voz.wav",
            "oraciones": [{"archivo": "voz/x.wav"}],
            "tomas": {
                "k1": {"elegida": 2, "tomas": [toma(1), toma(2)]},
                "k2": {"elegida": None, "tomas": [toma(3), toma(4)]},
                "k3": {"elegida": 99, "tomas": [toma(5)]},  # marca vieja: no descarta nada
            },
            "armado": {"mp4": "armado/v.mp4", "zip": "armado/v.zip"},
        }
    )
    tomas = {a for a in s.archivos if a.startswith("tomas/") and "v" not in a[6:-4]}
    assert tomas == {"tomas/2.mp4", "tomas/3.mp4", "tomas/4.mp4", "tomas/5.mp4"}
    assert {"voz.wav", "voz/x.wav", "armado/v.mp4"} <= s.archivos
    assert "armado/v.zip" not in s.archivos


def test_una_frase_elegida_no_queda_como_incompleta_en_la_copia():
    from src.application.services.calabaza.estado import Estado, Toma, TomasDeTramo, Tramo

    tramo = Tramo.model_construct(clave="k")
    tomas = [Toma.model_construct(semilla=n, sirve=True, archivo=f"{n}.mp4") for n in (1, 2)]
    d = TomasDeTramo.model_construct(tomas=tomas, elegida=2, probadas=2)
    estado = Estado.model_construct(tramos=[tramo], tomas={"k": d})
    assert not estado.faltan_tomas(2, 4)
    s = calabaza(
        {
            "tomas": {
                "k": {
                    "elegida": 2,
                    "probadas": 2,
                    "tomas": [
                        {"semilla": 1, "archivo": "1.mp4"},
                        {"semilla": 2, "archivo": "2.mp4"},
                    ],
                }
            }
        }
    )
    d.tomas, d.probadas = tomas[1:], s.datos["tomas"]["k"]["probadas"]
    assert not estado.faltan_tomas(2, 4)
