"""VibeCut — testes da biblioteca de efeitos sonoros."""
import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.main import app  # noqa: E402

client = TestClient(app)


def test_sfx_list_tem_efeitos():
    r = client.get("/api/sfx")
    assert r.status_code == 200
    items = r.json()
    assert len(items) >= 80
    names = {i["name"] for i in items}
    assert {"whoosh", "pop", "impact"} <= names
    assert "camara_disparo" in names
    assert "passos_salto_alto_asfalto" in names
    assert "mar_ondas_suave" in names
    for i in items:
        assert i["duration"] > 0
        assert i["category"]
        assert i["url"].startswith("/api/sfx/preview/")


def test_sfx_categorias():
    items = client.get("/api/sfx").json()
    cats = {i["category"] for i in items}
    assert "📷 Câmara" in cats
    assert "🚶 Passos e corpo" in cats
    assert "🚗 Veículos" in cats
    assert "🌊 Natureza" in cats
    assert "🔥 Fogo" in cats
    assert "💥 Impactos" in cats
    assert len(cats) >= 10


def test_sfx_preview_200():
    r = client.get("/api/sfx/preview/pop.wav")
    assert r.status_code == 200
    assert len(r.content) > 500


def test_sfx_import_registra_asset():
    r = client.post("/api/sfx/import/pop")
    assert r.status_code == 200
    a = r.json()
    assert a["type"] == "audio"
    assert a["hasAudio"] is True
    assert a["duration"] > 0
    # fica visível na mídia normal (é isso que faz funcionar na timeline/render)
    r2 = client.get("/api/media")
    assert any(m["id"] == a["id"] for m in r2.json())


def test_sfx_import_inexistente_404():
    r = client.post("/api/sfx/import/nao_existe")
    assert r.status_code == 404
