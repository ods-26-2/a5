"""O A5 define a severidade (ROUTING); o S3 calcula a de cada alerta aplicando a rota ao evento do S2."""
from fastapi.testclient import TestClient

from src.a5.integrations.s3_client import get_s3_client
from src.a5.main import app

client = TestClient(app)


def _rota_enviada():
    rotas = get_s3_client().routing_publicado[1]["routes"]
    assert len(rotas) == 1  # o S3 aceita uma rota por event_type
    return rotas[0]


def test_padrao_alto_com_som_e_so_confirmado():
    r = client.get("/severidade").json()
    assert r["severidade"] == "HIGH" and "SOUND" in r["canais"] and r["incluir_duvida"] is False
    client.post("/integracoes/sincronizar")
    assert _rota_enviada()["min_status"] == "CONFIRMED"


def test_alterar_a_severidade_reenvia_o_routing_ao_s3():
    r = client.put("/severidade", json={"severidade": "MEDIUM", "canais": ["SCREEN", "PUSH"]})
    assert r.status_code == 200, r.text
    assert r.json()["severidade"] == "MEDIUM" and r.json()["publicado"] is True
    enviado = _rota_enviada()
    assert (enviado["severity"], enviado["channels"]) == ("MEDIUM", ["SCREEN", "PUSH"])
    assert enviado["event_type"] == "PPE_NON_COMPLIANT" and enviado["capture"] is True
    # mesmo conteudo de novo: nada a reenviar
    assert client.post("/integracoes/sincronizar").json() == {"enviados": [], "erros": {}, "pendentes": []}


def test_incluir_duvida_muda_o_min_status_da_unica_rota():
    assert client.put("/severidade", json={"incluir_duvida": True}).json()["publicado"] is True
    assert _rota_enviada()["min_status"] == "UNCERTAIN"
    assert client.get("/severidade").json()["incluir_duvida"] is True
    client.put("/severidade", json={"incluir_duvida": False})
    assert _rota_enviada()["min_status"] == "CONFIRMED"


def test_validacao_de_destinatarios_e_canais():
    assert client.put("/severidade", json={"destinatarios": []}).status_code == 400
    assert client.put("/severidade", json={"destinatarios": ["role:chefe"]}).status_code == 400
    assert client.put("/severidade", json={"destinatarios": ["supervisor"]}).status_code == 400
    assert client.put("/severidade", json={"canais": []}).status_code == 400
    assert client.put("/severidade", json={"canais": ["FAX"]}).status_code == 422
    assert client.get("/severidade").json()["severidade"] == "HIGH"  # nada disso alterou a rota


def test_s3_calcula_a_severidade_com_o_routing_do_a5():
    """Ponta a ponta: A5 define -> S3 recebe o ROUTING -> S2 manda o evento -> S3 calcula o alerta."""
    client.post("/integracoes/sincronizar")  # o ROUTING padrao chega ao S3
    corpo = {"zona_id": "zona-x", "equipamento": "capacete", "duracao_ms": 8000}
    a = client.post("/integracoes/simular/evento-s2", json=corpo).json()
    assert a["severity"] == "HIGH" and a["state"] == "CREATED"
    assert a["title"] == "EPI ausente: capacete" and "zona-x" in a["message"] and "8 s" in a["message"]
    assert "SOUND" in a["channels"] and a["clip_id"]

    client.put("/severidade", json={"severidade": "MEDIUM", "destinatarios": ["role:supervisor"]})
    b = client.post("/integracoes/simular/evento-s2", json=corpo).json()
    assert b["severity"] == "MEDIUM" and b["recipients"] == ["role:supervisor"]
    assert a["alert_id"] != b["alert_id"] and a["severity"] == "HIGH"  # o alerta antigo nao muda

    # duvida: sem incluir_duvida o S3 nao cria alerta; com, cria com a mesma severidade
    duvida = {**corpo, "status": "UNCERTAIN"}
    assert client.post("/integracoes/simular/evento-s2", json=duvida).status_code == 409
    client.put("/severidade", json={"incluir_duvida": True})
    d = client.post("/integracoes/simular/evento-s2", json=duvida).json()
    assert d["severity"] == "MEDIUM"
    ids = {x.alert_id for x in get_s3_client().listar_alertas()}
    assert {a["alert_id"], b["alert_id"], d["alert_id"]} <= ids


def test_s3_so_cria_alerta_na_fase_started_e_uma_vez_por_evento():
    from src.a5.integrations.contracts.ods import EventoS2

    client.post("/integracoes/sincronizar")
    s3 = get_s3_client()
    ev = EventoS2(event_id="ev-1", status="CONFIRMED", zone_id="z", equipment_item="luvas", duration_ms=5000)
    primeiro = s3.receber_evento(ev)
    assert primeiro is not None
    assert s3.receber_evento(ev).alert_id == primeiro.alert_id  # idempotente por event_id
    assert s3.receber_evento(ev.model_copy(update={"event_id": "ev-2", "phase": "ENDED"})) is None


def test_s3_nao_cria_alerta_sem_routing():
    from src.a5.integrations.contracts.ods import EventoS2

    s3 = get_s3_client()
    s3.routing_publicado = None
    assert s3.receber_evento(EventoS2(event_id="ev-3", status="CONFIRMED", zone_id="z", equipment_item="x")) is None
    r = client.post("/integracoes/simular/evento-s2", json={"zona_id": "z", "equipamento": "x"})
    assert r.status_code == 409


def test_arquivos_para_a_build_do_s3():
    """O S3 recebe do A5 um arquivo ROUTING e um arquivo de permissoes (contrato de 30/10, secoes 5 e 7)."""
    client.post("/integracoes/sincronizar")
    r = client.get("/integracoes/s3/routing")
    assert r.status_code == 200 and r.headers["x-artifact-version"].startswith("routing-a5-")
    rota = r.json()["routes"][0]
    assert set(rota) == {"event_type", "min_status", "severity", "recipients", "channels", "title", "message", "capture"}

    p = client.get("/integracoes/s3/permissoes").json()
    assert p["actions"]["ACKNOWLEDGE"] == ["role:operador", "role:supervisor", "role:administrador"]
    assert p["actions"]["CLOSE"] == ["role:supervisor", "role:administrador"]
    assert "role:auditor" not in p["actions"]["MUTE"]
    assert all(m.startswith("user:") for ids in p["members"].values() for m in ids)
    assert "user:supervisor" in p["members"]["role:supervisor"]
