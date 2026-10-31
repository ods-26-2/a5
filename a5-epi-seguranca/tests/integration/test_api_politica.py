from fastapi.testclient import TestClient

from src.a5.main import app

client = TestClient(app)
CAMERAS = ["cam-galpao", "cam-solda", "cam-doca", "cam-patio"]


def _zona(zona_id: str, camera: str, **extra):
    r = client.post("/zonas", json={"id": zona_id, "camera_id": camera, **extra})
    assert r.status_code == 201, r.text


def test_politica_via_api_ponta_a_ponta():
    _zona("api-zona-1", CAMERAS[0], nome="Obra SP - bloco A",
          poligono=[{"x": 0.1, "y": 0.1}, {"x": 0.8, "y": 0.1}, {"x": 0.5, "y": 0.9}])
    corpo = {
        "zona": {"id": "ignorado"},  # o caminho prevalece; o resto vem do cadastro da zona
        "equipamentos_obrigatorios": ["CAPACETE", "colete", {"epi_id": "glove", "tempo_tolerancia_segundos": 7}],
        "tempo_tolerancia_segundos": 5,
    }
    r = client.post("/politica/zonas/api-zona-1", json=corpo)
    assert r.status_code == 200, r.text
    dados = r.json()
    assert dados["zona"]["id"] == "api-zona-1"  # o caminho prevalece sobre o corpo
    # o retrato da zona vem completo do cadastro: camera, resolucao e poligono
    assert dados["zona"]["camera_id"] == CAMERAS[0] and dados["zona"]["nome"] == "Obra SP - bloco A"
    assert (dados["zona"]["largura_quadro"], dados["zona"]["altura_quadro"]) == (1920, 1080)
    assert len(dados["zona"]["poligono"]) == 3
    assert dados["id"] == "politica-api-zona-1"
    assert dados["versao"] == 1
    assert [e["epi_id"] for e in dados["equipamentos_obrigatorios"]] == ["capacete", "colete", "luvas"]
    assert not {"confianca_minima", "classe_pessoa"} & dados.keys()  # a politica so define tolerancia
    assert dados["equipamentos_obrigatorios"][2]["tempo_tolerancia_segundos"] == 7

    assert client.post("/politica/zonas/api-zona-1", json=corpo).json()["versao"] == 2
    assert client.get("/politica/zonas/api-zona-1").json()["versao"] == 2
    assert len(client.get("/politica/zonas/api-zona-1/versoes").json()) == 2
    assert any(p["zona"]["id"] == "api-zona-1" for p in client.get("/politica").json())

    # RF1: o catalogo da zona reflete a politica
    catalogo = client.get("/catalogo/zonas/api-zona-1").json()
    assert {e["epi_id"] for e in catalogo} == {"capacete", "colete", "luvas"}


def test_politica_epi_invalido_retorna_400_e_zona_sem_politica_404():
    _zona("api-zona-2", CAMERAS[1])
    r = client.post(
        "/politica/zonas/api-zona-2",
        json={"zona": {"id": "x"}, "equipamentos_obrigatorios": ["foguete"]},
    )
    assert r.status_code == 400
    assert client.get("/politica/zonas/zona-que-nao-existe").status_code == 404


def test_politica_exige_zona_cadastrada():
    r = client.post("/politica/zonas/zona-fantasma", json={"zona": {"id": "x"}, "equipamentos_obrigatorios": ["capacete"]})
    assert r.status_code == 400 and "cadastre" in r.json()["detail"]


def test_uma_politica_por_zona_com_todos_os_equipamentos_mesmo_apos_varias_versoes():
    _zona("api-zona-unica", CAMERAS[2])

    def salvar(equipamentos):
        r = client.post(
            "/politica/zonas/api-zona-unica",
            json={"zona": {"id": "x"}, "equipamentos_obrigatorios": equipamentos},
        )
        assert r.status_code == 200, r.text
        return r.json()

    salvar(["capacete"])
    salvar(["capacete", "colete"])
    v3 = salvar(["capacete", "colete", "luvas", "oculos"])
    assert v3["versao"] == 3

    # so existe UMA politica vigente para a zona, com o conjunto completo
    vigentes = [p for p in client.get("/politica").json() if p["zona"]["id"] == "api-zona-unica"]
    assert len(vigentes) == 1
    assert [e["epi_id"] for e in vigentes[0]["equipamentos_obrigatorios"]] == [
        "capacete", "colete", "luvas", "oculos",
    ]
    assert vigentes[0]["zona"]["espaco_coordenadas"] == "imagem_normalizada"
    # as versoes anteriores ficam so como historico
    assert [p["versao"] for p in client.get("/politica/zonas/api-zona-unica/versoes").json()] == [1, 2, 3]


def test_catalogo_de_zona_com_politica_nao_e_editado_por_fora():
    _zona("api-zona-catalogo", CAMERAS[3])
    client.post(
        "/politica/zonas/api-zona-catalogo",
        json={"zona": {"id": "x"}, "equipamentos_obrigatorios": ["capacete"]},
    )
    r = client.post("/catalogo/zonas/api-zona-catalogo", json={"zona_id": "x", "epi_id": "luvas"})
    assert r.status_code == 409 and "nova versao" in r.json()["detail"]

    entrada = client.get("/catalogo/zonas/api-zona-catalogo").json()[0]
    assert client.delete(f"/catalogo/entradas/{entrada['id']}").status_code == 409

    # zona sem politica continua editavel pelo catalogo
    assert client.post("/catalogo/zonas/api-zona-livre", json={"zona_id": "x", "epi_id": "luvas"}).status_code == 200


def test_historico_vem_do_s3_e_relatorio_via_api():
    h = client.get("/historico", params={"zona_id": "zona-producao-1", "estado": "CLOSED"}).json()
    assert len(h) == 1 and h[0]["estado"] == "CLOSED" and h[0]["severidade"] == "baixa"
    h = client.get("/historico", params={"usuario": "operador"}).json()
    assert h and all("user:operador" in (a["reconhecido_por"], a["encerrado_por"]) for a in h)
    # uma acao feita agora aparece no historico com quem agiu (o S3 mock registra o autor)
    alertas = client.get("/alertas", params={"zona_id": "zona-producao-1"}).json()
    client.post(f"/alertas/{alertas[0]['alerta_id']}/ack", json={"usuario": "auditoria.api"})
    h = client.get("/historico", params={"usuario": "auditoria.api"}).json()
    assert len(h) == 1 and h[0]["estado"] == "ACKNOWLEDGED" and h[0]["zona_id"] == "zona-producao-1"
    r = client.get("/historico/relatorio/zona-producao-1", params={"desde": "2026-09-01T00:00:00"}).json()
    assert r["por_epi"] == {"capacete": 1, "luvas": 1, "colete": 1}
