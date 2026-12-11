"""VibeCut AI — testes dos Templates Inteligentes."""
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.core.templates import (  # noqa: E402
    TEMPLATES, _photo_exif, build_template, product_cinema, property_film, storytrip,
)


def _a(i, kind="video", dur=4.0):
    return {"id": f"a{i}", "name": f"m{i}", "type": kind, "url": f"/m{i}",
            "duration": dur, "width": 0, "height": 0, "hasAudio": kind != "image"}


# ---------------------------------------------------------------- estrutura
def test_lista_templates():
    ts = TEMPLATES
    assert {"product_cinema", "property_film", "storytrip"} <= set(ts)
    for t in ts.values():
        assert t["emoji"] and t["name"] and t["desc"]


def test_template_desconhecido_erro():
    import pytest
    with pytest.raises(ValueError):
        build_template("não_existe", [_a(0)], {})


def test_sem_assets_erro():
    import pytest
    with pytest.raises(ValueError):
        build_template("product_cinema", [], {})


# ---------------------------------------------------------------- product
def test_product_cinema_estrutura():
    changes: list[str] = []
    tl = product_cinema([_a(0, "image"), _a(1), _a(2, "image")],
                        {"title": "Fone X", "tagline": "Som incrível",
                         "cta": "Compra já!", "aspect": "9:16"}, changes)
    assert len(tl["video"]) == 3
    assert tl["aspect"] == "9:16"
    assert len(tl["text"]) == 3          # gancho + benefício + CTA
    texts = [c["text"] for c in tl["text"]]
    assert "Fone X" in texts and "Compra já!" in texts
    assert all(c["transition"]["type"] != "none" for c in tl["video"][:-1])
    assert any(c.get("animIn") == "zoom" for c in tl["video"])  # ken burns
    assert all(c["filters"].get("curve") == "curvaS" for c in tl["video"])
    assert any("anúncio" in ch.lower() for ch in changes)


def test_product_cinema_sem_musica_avisa():
    changes: list[str] = []
    tl = product_cinema([_a(0)], {}, changes)
    assert tl["audio"] == []
    assert any("música" in ch.lower() for ch in changes)


# ---------------------------------------------------------------- property
def test_property_film_divisoes():
    changes: list[str] = []
    tl = property_film([_a(0), _a(1), _a(2), _a(3)],
                       {"title": "Apartamento Lisboa",
                        "rooms": ["Sala", "Cozinha", "Quarto"],
                        "aspect": "16:9"}, changes)
    assert len(tl["video"]) == 4
    labels = [c["text"] for c in tl["text"] if c["id"].startswith("t1")]
    assert labels == ["Sala", "Cozinha", "Quarto"]
    assert any("proporção" in ch.lower() or "exporta" in ch.lower() for ch in changes)
    # filtro claro + autoWB
    assert all(c["filters"].get("autoWB") == 1 for c in tl["video"])


# ---------------------------------------------------------------- storytrip
def test_storytrip_ordem_exif(tmp_path):
    from PIL import Image
    # 2 fotos: a 2ª tem data antiga → deve vir primeiro
    p1 = tmp_path / "f1.jpg"; Image.new("RGB", (32, 32)).save(p1)
    p2 = tmp_path / "f2.jpg"; Image.new("RGB", (32, 32)).save(p2)
    changes: list[str] = []
    assets = [
        {"id": "x1", "name": "f1", "type": "image", "_path": str(p1)},
        {"id": "x2", "name": "f2", "type": "image", "_path": str(p2)},
    ]
    # sem piexif não há EXIF → ordem mantida + aviso
    tl = storytrip(assets, {"title": "Viagem"}, changes)
    assert [c["assetId"] for c in tl["video"]] == ["x1", "x2"]
    assert any("sem exif" in ch.lower() for ch in changes)


def test_photo_exif_nunca_falha(tmp_path):
    from PIL import Image
    p = tmp_path / "sem_exif.jpg"
    Image.new("RGB", (16, 16)).save(p)
    assert _photo_exif(p) == {}
    assert _photo_exif(tmp_path / "inexistente.jpg") == {}


# ---------------------------------------------------------------- API
def test_api_templates_list_apply():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    r = c.get("/api/templates")
    assert r.status_code == 200
    assert len(r.json()) >= 3
    # apply com asset inexistente → 404
    r2 = c.post("/api/templates/apply", json={"template": "product_cinema", "assetIds": ["zzz"]})
    assert r2.status_code == 404
    # apply sem assets → 400
    r3 = c.post("/api/templates/apply", json={"template": "product_cinema", "assetIds": []})
    assert r3.status_code == 400
