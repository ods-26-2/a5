"""A5 -> S1: o poligono da zona vai em METROS pela homografia do I3 (ou em PIXELS sem calibracao)."""
import pytest
from fastapi.testclient import TestClient

from src.a5.config import settings
from src.a5.integrations.i3_client import I3ClientMock, get_i3_client
from src.a5.integrations.s1_client import get_s1_client
from src.a5.main import app
from src.a5.modules.zonas.homografia import area, poligono_em_metros, projetar

client = TestClient(app)
# homografia do exemplo do 6c (ods.i3.calibration)
H6C = [[0.0123, -0.0008, -11.2], [0.0001, 0.0349, -3.9], [0.00002, 0.0011, 1.0]]
TRI = [{"x": 0.1, "y": 0.1}, {"x": 0.8, "y": 0.1}, {"x": 0.5, "y": 0.9}]


def _zona(zona_id, camera, **extra):
    r = client.post("/zonas", json={"id": zona_id, "camera_id": camera, **extra})
    assert r.status_code == 201, r.text


def _ultimo_zones(camera):
    pub = [(d, c) for d, c in get_s1_client().publicados if d.artifact_id == f"zones-a5-{camera}"]
    return pub[-1] if pub else None


def test_projetar_ponto_conhecido():
    x, y = projetar(H6C, 960, 540)
    assert (round(x, 3), round(y, 2)) == (0.109, 9.32)


def test_ponto_acima_do_horizonte_nao_projeta():
    h = [[1, 0, 0], [0, 1, 0], [0, 0, -1]]  # W < 0 em todo o quadro
    with pytest.raises(ValueError, match="plano do chao"):
        projetar(h, 10, 10)


def test_area_projetada_nula_e_recusada():
    with pytest.raises(ValueError, match="nula"):
        poligono_em_metros(H6C, [(100, 100), (200, 200), (300, 300)])  # pontos colineares
    assert area([(0, 0), (2, 0), (2, 2), (0, 2)]) == 4


def test_zona_de_camera_calibrada_vai_em_metros_com_space_id():
    _zona("z-m", "cam-galpao", poligono=TRI)
    descritor, c = _ultimo_zones("cam-galpao")
    assert (c.coordinates, c.space_id, c.source_ids) == ("METERS", "galpao-1", ["cam-galpao"])
    cal = get_i3_client().obter_calibracao("cam-galpao")
    px = [(p["x"] * cal.image_width, p["y"] * cal.image_height) for p in TRI]
    assert c.zones[0].polygon == poligono_em_metros(cal.homography_px_to_m, px)
    assert all(abs(v) < 100 for pt in c.zones[0].polygon for v in pt)  # metros, nao pixels
    assert descritor.kind == "ZONES" and descritor.owner == "A5"


def test_camera_sem_calibracao_vai_em_pixels():
    assert get_i3_client().obter_calibracao("cam-almox") is None
    _zona("z-px", "cam-almox", poligono=TRI)  # 1280x720
    _, c = _ultimo_zones("cam-almox")
    assert (c.coordinates, c.space_id) == ("PIXELS", None)
    assert c.zones[0].polygon[0] == [128.0, 72.0]


def test_pixels_por_configuracao(monkeypatch):
    monkeypatch.setattr(settings, "zonas_coordenadas", "PIXELS")
    _zona("z-cfg", "cam-galpao", poligono=TRI)
    _, c = _ultimo_zones("cam-galpao")
    assert c.coordinates == "PIXELS" and c.zones[0].polygon[0] == [192.0, 108.0]


def test_cameras_informam_se_estao_calibradas():
    por_id = {c["id"]: c for c in client.get("/cameras").json()}
    assert por_id["cam-galpao"]["calibrada"] and por_id["cam-galpao"]["coordenadas_s1"] == "METERS"
    assert por_id["cam-galpao"]["space_id"] == "galpao-1"
    assert not por_id["cam-almox"]["calibrada"] and por_id["cam-almox"]["coordenadas_s1"] == "PIXELS"


def test_falha_na_projecao_nao_publica_e_mantem_a_ultima_versao(monkeypatch):
    _zona("z-ok", "cam-galpao", poligono=TRI)
    antes = len([1 for d, _ in get_s1_client().publicados if d.artifact_id == "zones-a5-cam-galpao"])

    ruim = get_i3_client().obter_calibracao("cam-galpao").model_copy(update={"homography_px_to_m": [[1, 0, 0], [0, 1, 0], [0, 0, -1]]})
    monkeypatch.setattr(I3ClientMock, "obter_calibracao", lambda self, cam: ruim if cam == "cam-galpao" else None)
    r = client.put("/zonas/z-ok", json={"poligono": [{"x": 0.2, "y": 0.2}, {"x": 0.7, "y": 0.2}, {"x": 0.4, "y": 0.8}]})
    assert r.status_code == 200  # a zona foi salva
    assert len([1 for d, _ in get_s1_client().publicados if d.artifact_id == "zones-a5-cam-galpao"]) == antes
    res = client.post("/integracoes/sincronizar").json()
    assert "zones-a5-cam-galpao" in res["erros"] and "homografia" in res["erros"]["zones-a5-cam-galpao"]


def test_url_do_supabase_vira_driver_psycopg():
    from src.a5.db.session import normalizar_url

    assert normalizar_url("postgres://u:p@h:5432/postgres") == "postgresql+psycopg://u:p@h:5432/postgres"
    assert normalizar_url("postgresql://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert normalizar_url("sqlite:///a5.db") == "sqlite:///a5.db"
