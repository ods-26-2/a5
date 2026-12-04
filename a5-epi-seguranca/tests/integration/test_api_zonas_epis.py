from fastapi.testclient import TestClient

from src.a5.main import app

client = TestClient(app)
TRI = [{"x": 0.1, "y": 0.1}, {"x": 0.8, "y": 0.1}, {"x": 0.5, "y": 0.9}]
TRI2 = [{"x": 0.2, "y": 0.2}, {"x": 0.7, "y": 0.2}, {"x": 0.4, "y": 0.8}]


def _zona(zona_id: str, camera: str, **extra):
    r = client.post("/zonas", json={"id": zona_id, "camera_id": camera, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def test_crud_de_zona():
    r = client.post("/zonas", json={"id": "z-crud", "nome": "Crud", "camera_id": "cam-galpao", "poligono": TRI})
    assert r.status_code == 201, r.text
    assert client.post("/zonas", json={"id": "z-crud", "camera_id": "cam-solda"}).status_code == 409
    assert client.post("/zonas", json={"id": "z-ruim", "camera_id": "cam-solda", "poligono": TRI[:2]}).status_code == 422
    assert client.post("/zonas", json={"id": "z-sem-camera"}).status_code == 422  # camera e obrigatoria

    r = client.put("/zonas/z-crud", json={"nome": "Crud 2"})
    assert r.json()["nome"] == "Crud 2" and len(r.json()["poligono"]) == 3  # poligono preservado

    r = client.put("/zonas/z-crud", json={"poligono": []})  # remove geometria
    assert r.json()["poligono"] == []  # volta a ser o quadro inteiro
    assert client.put("/zonas/nao-existe", json={"nome": "x"}).status_code == 404

    assert client.delete("/zonas/z-crud").json()["ativa"] is False
    # id de zona desativada nao pode ser reaproveitado por uma zona nova
    r = client.post("/zonas", json={"id": "z-crud", "camera_id": "cam-solda"})
    assert r.status_code == 409 and "desativada" in r.json()["detail"]
    # reativar
    assert client.put("/zonas/z-crud", json={"ativa": True}).json()["ativa"] is True
    client.delete("/zonas/z-crud")
    assert "z-crud" not in [z["id"] for z in client.get("/zonas").json()]
    assert "z-crud" in [z["id"] for z in client.get("/zonas?incluir_inativas=true").json()]
    # zona desativada nao aceita politica
    r = client.post("/politica/zonas/z-crud", json={"zona": {"id": "z-crud"}, "equipamentos_obrigatorios": ["capacete"]})
    assert r.status_code == 400


def test_politica_usa_zona_cadastrada_e_mudar_geometria_gera_nova_versao():
    _zona("z-pol", "cam-galpao", nome="Pol", poligono=TRI)
    # politica sem geometria herda a da zona cadastrada
    r = client.post("/politica/zonas/z-pol", json={"zona": {"id": "z-pol"}, "equipamentos_obrigatorios": ["capacete", "colete"]})
    assert r.status_code == 200, r.text
    assert len(r.json()["zona"]["poligono"]) == 3 and r.json()["zona"]["nome"] == "Pol"
    assert r.json()["versao"] == 1

    # editar a zona reaplica a politica: versao 2, mesmos equipamentos, nova geometria
    client.put("/zonas/z-pol", json={"poligono": TRI2})
    v = client.get("/politica/zonas/z-pol").json()
    assert v["versao"] == 2
    assert v["zona"]["poligono"][0] == TRI2[0]
    assert [e["epi_id"] for e in v["equipamentos_obrigatorios"]] == ["capacete", "colete"]

    # alterar so a descricao nao gera versao
    client.put("/zonas/z-pol", json={"descricao": "so texto"})
    assert client.get("/politica/zonas/z-pol").json()["versao"] == 2


def test_camera_aceita_varias_zonas_e_todas_vao_no_mesmo_zones():
    todas = {c["id"]: c for c in client.get("/cameras").json()}
    assert todas["cam-galpao"]["disponivel"] and todas["cam-galpao"]["largura"] == 1920

    _zona("z-cam-1", "cam-galpao")
    _zona("z-cam-2", "cam-galpao")  # segunda zona na mesma camera: aceita
    cam = {c["id"]: c for c in client.get("/cameras").json()}["cam-galpao"]
    assert cam["disponivel"] and sorted(cam["zonas_ids"]) == ["z-cam-1", "z-cam-2"]
    assert "cam-galpao" in {c["id"] for c in client.get("/cameras?somente_livres=true").json()}
    assert client.post("/zonas", json={"id": "z-cam-3", "camera_id": "cam-fantasma"}).status_code == 400

    # a camera de uma zona nao muda
    assert client.put("/zonas/z-cam-1", json={"camera_id": "cam-solda"}).status_code == 400
    assert client.put("/zonas/z-cam-1", json={"camera_id": "cam-galpao", "nome": "ok"}).status_code == 200

    # desativar tira so aquela zona; reativar volta sem conflito
    client.delete("/zonas/z-cam-1")
    cam = {c["id"]: c for c in client.get("/cameras").json()}["cam-galpao"]
    assert cam["zonas_ids"] == ["z-cam-2"]
    assert client.put("/zonas/z-cam-1", json={"ativa": True}).json()["ativa"] is True

    # as duas zonas saem no mesmo artefato ZONES da camera
    from src.a5.modules.publicacao.service import PublicacaoService
    conteudos, _ = PublicacaoService().montar_zones()
    assert sorted(z.zone_id for z in conteudos["cam-galpao"].zones) == ["z-cam-1", "z-cam-2"]


def test_frame_da_camera_vem_do_p6_mock():
    r = client.get("/cameras/cam-galpao/frame")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert r.headers["x-frame-simulado"] == "true" and "Galpão principal".encode() in r.content
    assert client.get("/cameras/cam-fantasma/frame").status_code == 404


def test_frame_usa_a_foto_de_referencia_da_camera_quando_existe(tmp_path, monkeypatch):
    from src.a5.config import settings

    jpg = b"\xff\xd8\xff\xe0foto-da-camera"
    (tmp_path / "cam-galpao.jpg").write_bytes(jpg)
    (tmp_path / "cam-fantasma.jpg").write_bytes(jpg)
    monkeypatch.setattr(settings, "quadros_dir", str(tmp_path))
    r = client.get("/cameras/cam-galpao/frame")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.content == jpg
    assert r.headers["x-frame-simulado"] == "false" and r.headers["x-frame-origem"] == "referencia"
    # camera sem foto: segue o desenho de referencia; camera que nao existe: 404 mesmo com foto na pasta
    assert client.get("/cameras/cam-doca/frame").headers["content-type"].startswith("image/svg+xml")
    assert client.get("/cameras/cam-fantasma/frame").status_code == 404
    # id com caminho nao le arquivo fora da pasta
    assert client.get("/cameras/..%2Fcam-galpao/frame").status_code == 404


def test_artefatos_publicados_pela_api():
    _zona("z-doc", "cam-doca", nome="Doca", poligono=TRI)  # cam-doca: 1280x720
    client.post("/politica/zonas/z-doc", json={"zona": {"id": "z-doc"}, "equipamentos_obrigatorios": ["capacete", "luvas"]})
    arts = {a["kind"] + ":" + a["destino"]: a for a in client.get("/integracoes/artefatos").json()}
    zonas = arts["ZONES:S1"]["conteudo"]
    assert zonas["source_ids"] == ["cam-doca"] and zonas["coordinates"] == "METERS"
    assert zonas["space_id"] == "galpao-1"  # cam-doca tem homografia no I3 (mock)
    assert len(zonas["zones"][0]["polygon"]) == 3
    regras = arts["RULES:S2"]["conteudo"]["rules"]
    assert [r["rule_id"] for r in regras] == ["a5-z-doc-capacete", "a5-z-doc-luvas"]
    cat = arts["PPE_CATALOG:I9"]["conteudo"]
    assert cat["required"] == [{"zone_id": "z-doc", "items": ["capacete", "luvas"]}]
    assert arts["ROUTING:S3"]["descritor"]["owner"] == "A5"
    assert client.post("/integracoes/sincronizar").json() == {"enviados": [], "erros": {}, "pendentes": []}  # nada mudou
    assert client.get("/politica/zonas/z-doc/documento-i1").status_code == 404  # I1 saiu do caminho


def test_zona_desativada_sai_do_s1_e_das_regras():
    _zona("z-sai", "cam-patio", poligono=TRI)
    client.post("/politica/zonas/z-sai", json={"zona": {"id": "z-sai"}, "equipamentos_obrigatorios": ["capacete"]})
    client.delete("/zonas/z-sai")
    arts = {a["artifact_id"]: a for a in client.get("/integracoes/artefatos").json()}
    assert arts["zones-a5-cam-patio"]["conteudo"]["zones"] == []
    assert arts["rules-a5"]["conteudo"]["rules"] == []


def test_politica_nao_cria_zona_sozinha():
    r = client.post("/politica/zonas/z-auto", json={"zona": {"id": "x", "nome": "Auto", "poligono": TRI}, "equipamentos_obrigatorios": ["luvas"]})
    assert r.status_code == 400
    assert client.get("/zonas/z-auto").status_code == 404


def test_crud_de_epi_e_aliases():
    r = client.post("/catalogo/epis", json={"id": "protetor_facial", "nome": "Protetor facial", "aliases": ["face shield", "FACE SHIELD", "viseira"]})
    assert r.status_code == 201, r.text
    assert r.json()["aliases"] == ["face shield", "viseira"]  # duplicata (caixa) removida
    assert "parte_corpo" not in r.json()
    assert client.post("/catalogo/epis", json={"id": "protetor_facial", "nome": "x"}).status_code == 400
    # alias que ja e de outro EPI
    assert client.post("/catalogo/epis", json={"id": "outro", "nome": "Outro", "aliases": ["Helmet"]}).status_code == 400

    # novo alias passa a ser aceito na politica
    _zona("z-epi", "cam-solda")
    _zona("z-epi2", "cam-doca")
    client.put("/catalogo/epis/protetor_facial", json={"aliases": ["viseira", "visor"]})
    r = client.post("/politica/zonas/z-epi", json={"zona": {"id": "z-epi"}, "equipamentos_obrigatorios": ["VISOR"]})
    assert r.status_code == 200 and r.json()["equipamentos_obrigatorios"][0]["epi_id"] == "protetor_facial"

    # EPI exigido por politica vigente nao pode ser desativado
    assert client.delete("/catalogo/epis/protetor_facial").status_code == 409
    # um livre pode, e depois nao serve mais para politicas novas
    client.post("/catalogo/epis", json={"id": "livre", "nome": "Livre"})
    assert client.delete("/catalogo/epis/livre").json()["ativo"] is False
    r = client.post("/politica/zonas/z-epi2", json={"zona": {"id": "z-epi2"}, "equipamentos_obrigatorios": ["livre"]})
    assert r.status_code == 400
    assert client.put("/catalogo/epis/nao-existe", json={"nome": "x"}).status_code == 404


def test_turnos_substituir_validar_e_monitoramento_ativo():
    assert client.put("/monitoramento/zonas/z-t/turnos", json=[{"inicio": "08:00", "fim": "08:00"}]).status_code == 422
    assert client.put("/monitoramento/zonas/z-t/turnos", json=[{"inicio": "8h", "fim": "12:00"}]).status_code == 422
    r = client.put("/monitoramento/zonas/z-t/turnos", json=[{"inicio": "08:00", "fim": "12:00"}, {"inicio": "22:00", "fim": "06:00"}])
    assert r.status_code == 200 and len(r.json()) == 2
    client.put("/monitoramento/zonas/z-t/turnos", json=[{"inicio": "09:00", "fim": "10:00"}])
    assert client.get("/monitoramento/zonas/z-t/turnos").json() == [{"zona_id": "z-t", "inicio": "09:00", "fim": "10:00"}]

    from datetime import datetime
    from src.a5.modules.politica_violacao.models import Turno
    from src.a5.modules.politica_violacao.service import PoliticaViolacaoService
    svc = PoliticaViolacaoService()
    svc.substituir_turnos("z-noite", [Turno(inicio="22:00", fim="06:00")])
    assert svc.monitoramento_ativo("z-noite", datetime(2026, 1, 1, 23, 30))
    assert svc.monitoramento_ativo("z-noite", datetime(2026, 1, 2, 5, 59))
    assert not svc.monitoramento_ativo("z-noite", datetime(2026, 1, 2, 12, 0))
    assert svc.monitoramento_ativo("zona-sem-turno", datetime(2026, 1, 2, 12, 0))
    client.put("/monitoramento/zonas/z-t/turnos", json=[])
    assert client.get("/monitoramento/zonas/z-t/ativo").json()["ativo"] is True


def test_ocorrencia_traz_descricao_com_tempo_e_sem_endpoint_de_estado_i9():
    oc = client.get("/supervisao/ocorrencias").json()[0]
    assert "ha " in oc["descricao"] and oc["em_violacao_ha_segundos"] > 0
    assert client.get("/alertas/zonas/zona-producao-1/estado").status_code == 404  # I9 nao fala com o A5


def test_historico_tem_evidencia_e_exporta_csv():
    h = client.get("/historico?usuario=supervisor&estado=CLOSED").json()
    assert h and h[0]["evidencia_url"].startswith("https://s4.mock.local/clips/")

    r = client.get("/historico/exportar?usuario=supervisor")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    linhas = r.text.lstrip("\ufeff").strip().splitlines()
    assert linhas[0].startswith("criado_em,estado,severidade,zona_id") and "user:supervisor" in linhas[1]
    import csv
    tabela = list(csv.reader(linhas))
    assert all(len(l) == len(tabela[0]) for l in tabela)  # cada linha com todas as colunas (motivo incluido)
    col = dict(zip(tabela[0], tabela[1]))
    assert col["criado_em"].endswith("-03:00") and col["evidencia_url"].startswith("https://s4.mock.local/clips/")

    rel = client.get("/historico/relatorio/zona-solda-2/exportar").text.lstrip("\ufeff")
    assert "dimensao,valor,violacoes" in rel and "epi,oculos,2" in rel


def test_duracao_legivel():
    from src.a5.modules.front_supervisao.service import _duracao
    assert [_duracao(s) for s in (45, 600, 3700, 90000)] == ["45 s", "10 min", "1 h 01 min", "1 d 1 h"]


def test_apagar_zona_definitivamente_so_sem_politica_e_sem_alertas_no_s3():
    # livre: apaga, some ate das inativas, e o id pode ser reaproveitado
    _zona("z-apagar", "cam-patio")
    client.put("/monitoramento/zonas/z-apagar/turnos", json=[{"inicio": "08:00", "fim": "09:00"}])
    r = client.delete("/zonas/z-apagar?definitivo=true")
    assert r.status_code == 200 and r.json()["status"] == "apagada"
    assert "z-apagar" not in [z["id"] for z in client.get("/zonas?incluir_inativas=true").json()]
    assert client.get("/monitoramento/zonas/z-apagar/turnos").json() == []
    assert client.post("/zonas", json={"id": "z-apagar", "camera_id": "cam-patio"}).status_code == 201
    assert client.delete("/zonas/nao-existe?definitivo=true").status_code == 404

    # com politica: 409, mesmo desativada
    client.post("/politica/zonas/z-apagar", json={"zona": {"id": "z-apagar"}, "equipamentos_obrigatorios": ["capacete"]})
    r = client.delete("/zonas/z-apagar?definitivo=true")
    assert r.status_code == 409 and "politica" in r.json()["detail"]

    # com historico de auditoria: 409
    _zona("zona-solda-2", "cam-almox")
    client.post("/alertas/1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d/ack", json={"usuario": "audit-zona"})
    r = client.delete("/zonas/zona-solda-2?definitivo=true")
    assert r.status_code == 409 and "historico" in r.json()["detail"]
