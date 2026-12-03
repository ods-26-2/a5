"""Barramento (Kafka do B2): envelope, validacao, request/reply, clientes de S1/S2/I9/S3/S4 e o consumidor.

Nada aqui fala com um broker de verdade: `BarramentoMemoria` e um Kafka falso em memoria (FakeCluster)."""
import json
import threading
import time

import pytest
from fastapi.testclient import TestClient

from src.a5.config import settings
from src.a5.integrations.bus import (
    BarramentoKafka,
    BarramentoMemoria,
    ErroDoBarramento,
    TempoEsgotado,
    serializar,
    topico_de,
    validar_envelope,
)
from src.a5.integrations.contracts.artefatos import ConteudoRegras, DescritorArtefato, RegraS2
from src.a5.integrations.contracts.envelope import comando, evento_servico
from src.a5.integrations.contracts.ods import AcaoAlertaS3
from src.a5.integrations.kafka_clients import S1ClientKafka, S2ClientKafka, S3ClientKafka, S4ClientKafka
from src.a5.main import app
from src.a5.modules.gestao_alertas.service import AcaoRecusada, GestaoAlertasService

ID = "0f1e2d3c-4b5a-4968-8776-655443322110"
AGORA = "2026-10-30T13:50:42.274Z"


def _alerta(estado="CREATED", alert_id=ID, **extra) -> dict:
    return {
        "alert_id": alert_id, "event_id": "6d9f2b1c-3e4a-4b5c-8d6e-7f8a9b0c1d2e", "title": "EPI ausente: luva",
        "message": "Pessoa sem luva em galpao-solda há 8 s", "severity": "HIGH", "recipients": ["role:supervisor"],
        "channels": ["SCREEN", "PUSH"], "state": estado, "created_at": AGORA, **extra,
    }


def _descritor(kind="ZONES") -> DescritorArtefato:
    return DescritorArtefato(
        artifact_id="zones-a5-cam0", artifact_version="zones-a5-cam0-1", kind=kind, uri="registry://a5/zones-a5-cam0/1",
        hash_sha256="0" * 64, valid_from="2026-10-30T13:00:00Z",
    )


@pytest.fixture(autouse=True)
def _prazo_curto(monkeypatch):
    monkeypatch.setattr(settings, "kafka_reply_timeout_s", 0.2)


# ---- envelope e validacao (guia 4.3) ---------------------------------------------------

def test_envelope_sai_com_os_campos_do_6c_e_datas_em_milissegundos():
    corpo = json.loads(serializar(comando("ods.s3.alert_action.command", "S3", {"alert_id": ID, "action": "ACKNOWLEDGE", "actor": "user:maria"})))
    assert {"message_type", "message_id", "schema", "schema_version", "producer", "target", "published_at", "payload"} <= corpo.keys()
    assert corpo["schema"] == "ods.s3.alert_action.command" and corpo["producer"] == "A5" and corpo["target"] == "S3"
    assert len(corpo["published_at"].split(".")[1]) == 4 and corpo["published_at"].endswith("Z")  # 3 digitos + Z
    assert "occurred_at" not in corpo and "captured_at" not in corpo  # comando: sem campos de sinal


def test_occurred_at_opcional_para_o_guia_do_kafka(monkeypatch):
    monkeypatch.setattr(settings, "kafka_envelope_occurred_at", True)
    corpo = json.loads(serializar(evento_servico("ods.artifact.published", {})))
    assert corpo["occurred_at"] == corpo["published_at"]


def test_topico_e_o_schema_salvo_mapa_configurado(monkeypatch):
    assert topico_de("ods.s3.alert") == "ods.s3.alert"
    monkeypatch.setattr(settings, "kafka_topic_map", json.dumps({"ods.s3.alert": "ods.alerta.emitido"}))
    assert topico_de("ods.s3.alert") == "ods.alerta.emitido" and topico_de("ods.s4.clip") == "ods.s4.clip"
    monkeypatch.setattr(settings, "kafka_topic_map", "{nao e json")
    assert topico_de("ods.s3.alert") == "ods.s3.alert"  # mapa quebrado nao derruba


@pytest.mark.parametrize("bruto,motivo", [
    (b"nao e json", "JSON invalido"),
    (b"\xff\xfe", "JSON invalido"),
    (b"[1, 2]", "nao e um objeto"),
    (json.dumps({"message_type": "event"}), "campo obrigatorio ausente"),
    (json.dumps({"message_type": "x", "message_id": "1", "schema": "ods.s3.alert", "schema_version": "1.0", "producer": "S3", "published_at": AGORA, "payload": {}}), "message_type invalido"),
    (json.dumps({"message_type": "event", "message_id": "1", "schema": "ods.outro", "schema_version": "1.0", "producer": "S3", "published_at": AGORA, "payload": {}}), "schema inesperado"),
    (json.dumps({"message_type": "event", "message_id": "1", "schema": "ods.s3.alert", "schema_version": "2.0", "producer": "S3", "published_at": AGORA, "payload": {}}), "versao nao suportada"),
    (json.dumps({"message_type": "event", "message_id": "1", "schema": "ods.s3.alert", "schema_version": "1.0", "producer": "S3", "published_at": AGORA, "payload": []}), "payload nao e um objeto"),
    (json.dumps({"message_type": "reply", "message_id": "1", "schema": "ods.s3.alert.reply", "schema_version": "1.0", "producer": "S3", "published_at": AGORA, "payload": {}}), "sem correlation_id"),
    (json.dumps({"message_type": "event", "schema": "ods.s3.alert", "producer": "S3", "payload": {}}), "message_id"),
])
def test_envelope_invalido_e_descartado_com_motivo(bruto, motivo):
    env, erro = validar_envelope(bruto, {"ods.s3.alert", "ods.s3.alert.reply"})
    assert env is None and motivo in erro


def test_envelope_valido_passa_com_published_at_ou_occurred_at():
    base = {"message_type": "event", "message_id": "1", "schema": "ods.s3.alert", "schema_version": "1.1", "producer": "S3", "payload": {}}
    assert validar_envelope(json.dumps({**base, "published_at": AGORA}), {"ods.s3.alert"})[1] is None
    assert validar_envelope(json.dumps({**base, "occurred_at": AGORA}), {"ods.s3.alert"})[1] is None  # minor novo ainda vale


# ---- S3: alertas que chegam, acoes e consultas -----------------------------------------

def _s3():
    bus = BarramentoMemoria()
    return bus, S3ClientKafka(bus)


def test_alerta_do_s3_vira_estado_do_a5_e_atualiza_pelo_alert_id():
    bus, s3 = _s3()
    s3._hidratado = True
    bus.injetar("ods.s3.alert", _alerta(), sequence=0)
    bus.injetar("ods.s3.alert", _alerta("ACKNOWLEDGED", acknowledged_by="user:maria", acknowledged_at=AGORA), sequence=1)
    (a,) = s3.listar_alertas()
    assert a.state == "ACKNOWLEDGED" and a.acknowledged_by == "user:maria"
    bus.injetar("ods.s3.alert", _alerta("CREATED"), sequence=0)  # fora de ordem: ignorada
    assert s3.listar_alertas()[0].state == "ACKNOWLEDGED"
    bus.injetar("ods.s3.alert", _alerta("ACKNOWLEDGED", clip_id="3c4d5e6f-7a8b-4c9d-8e0f-1a2b3c4d5e6f"), sequence=2)  # clip chega depois
    assert s3.listar_alertas()[0].clip_id


def test_mensagem_repetida_e_descartada_e_payload_fora_do_contrato_tambem():
    bus, s3 = _s3()
    s3._hidratado = True
    mid = bus.injetar("ods.s3.alert", _alerta(), sequence=0)
    bus.injetar("ods.s3.alert", _alerta("CLOSED"), sequence=1, message_id=mid)  # mesmo message_id: repeticao
    assert s3.listar_alertas()[0].state == "CREATED"
    bus.injetar("ods.s3.alert", {"alert_id": "x"})  # falta quase tudo: descartado sem derrubar
    assert len(s3.listar_alertas()) == 1


def test_acao_vai_como_comando_6c_com_chave_alert_id_e_traz_a_reply():
    bus, s3 = _s3()
    bus.responder("ods.s3.alert_action.command", "ods.s3.alert_action.reply",
                  lambda env: {"status": "OK", "alert_id": env["payload"]["alert_id"], "state": "MUTED"})
    from datetime import datetime, timezone
    reply = s3.enviar_acao(AcaoAlertaS3(alert_id=ID, action="MUTE", actor="user:maria", mute_until=datetime(2026, 9, 23, 15, 0, 0, 123456, tzinfo=timezone.utc), reason="troca de turno"))
    assert (reply.status, reply.state) == ("OK", "MUTED")
    enviado = bus.publicadas[-1]
    assert enviado["target"] == "S3" and enviado["payload"]["mute_until"] == "2026-09-23T15:00:00.123Z"
    assert bus.chaves[-1] == ID  # o S3 particiona por alert_id


def test_reply_de_erro_do_s3_vira_acao_recusada_no_servico():
    bus, s3 = _s3()
    bus.responder("ods.s3.alert_action.command", "ods.s3.alert_action.reply",
                  lambda env: {"status": "ERROR", "error": {"code": "UNAUTHORIZED_ACTOR", "message": "sem permissao"}})
    with pytest.raises(AcaoRecusada) as e:
        GestaoAlertasService(s3_client=s3).reconhecer(ID, "maria")
    assert e.value.codigo == "UNAUTHORIZED_ACTOR"


def test_consulta_de_historico_pagina_pelo_next_from_at():
    bus, s3 = _s3()
    paginas = {None: ([_alerta(alert_id="a1"), _alerta(alert_id="a2")], "2026-10-30T14:00:00.000Z"),
               "2026-10-30T14:00:00.000Z": ([_alerta(alert_id="a3")], None)}

    def atende(env):
        a, prox = paginas[env["payload"].get("from_at")]
        return {"status": "OK", "alerts": a, **({"next_from_at": prox} if prox else {})}

    bus.responder("ods.s3.alerts.query", "ods.s3.alerts.reply", atende)
    assert [a.alert_id for a in s3.consultar_alertas(severidade="HIGH")] == ["a1", "a2", "a3"]
    consultas = [m for m in bus.publicadas if m["schema"] == "ods.s3.alerts.query"]
    assert consultas[0]["message_type"] == "query" and consultas[0]["payload"] == {"severity": "HIGH", "limit": 500}


def test_listar_alertas_hidrata_pelo_historico_dos_estados_abertos():
    bus, s3 = _s3()
    por_estado = {"CREATED": [_alerta(alert_id="c1")], "ACKNOWLEDGED": [_alerta("ACKNOWLEDGED", alert_id="k1")], "MUTED": []}
    bus.responder("ods.s3.alerts.query", "ods.s3.alerts.reply",
                  lambda env: {"status": "OK", "alerts": por_estado[env["payload"]["state"]]})
    assert sorted(a.alert_id for a in s3.listar_alertas()) == ["c1", "k1"]
    n = len(bus.publicadas)
    s3.listar_alertas()
    assert len(bus.publicadas) == n  # so hidrata uma vez; depois vale o que chega em ods.s3.alert


def test_s3_recusa_a_consulta():
    bus, s3 = _s3()
    bus.responder("ods.s3.alerts.query", "ods.s3.alerts.reply", lambda env: {"status": "ERROR", "error": {"code": "INVALID_PAYLOAD", "message": "x"}})
    with pytest.raises(ErroDoBarramento, match="INVALID_PAYLOAD"):
        s3.consultar_alertas()


# ---- request/reply: perda, reenvio e broker fora ---------------------------------------

def test_sem_reply_reenvia_o_mesmo_message_id_uma_vez_e_depois_desiste():
    bus, s3 = _s3()
    bus.responder("ods.s3.alert_action.command", "ods.s3.alert_action.reply", lambda env: {"status": "OK", "alert_id": ID, "state": "ACKNOWLEDGED"})
    bus.perder_proximas = 1  # a primeira entrega se perde, o reenvio e respondido
    assert s3.enviar_acao(AcaoAlertaS3(alert_id=ID, action="ACKNOWLEDGE", actor="user:maria")).status == "OK"
    cmds = [m for m in bus.publicadas if m["schema"] == "ods.s3.alert_action.command"]
    assert len(cmds) == 2 and cmds[0]["message_id"] == cmds[1]["message_id"]  # idempotencia no servidor

    bus.perder_proximas = 5
    with pytest.raises(TempoEsgotado):
        s3.enviar_acao(AcaoAlertaS3(alert_id=ID, action="ACKNOWLEDGE", actor="user:maria"))


def test_reply_de_outro_pedido_no_topico_compartilhado_e_ignorada():
    bus, s3 = _s3()
    bus.responder("ods.s3.alert_action.command", "ods.s3.alert_action.reply", lambda env: None)  # S3 nao responde
    bus.injetar("ods.s3.alert_action.reply", {"status": "OK"}, tipo="reply", correlation_id="de-outra-aplicacao")
    with pytest.raises(TempoEsgotado):
        s3.enviar_acao(AcaoAlertaS3(alert_id=ID, action="CLOSE", actor="user:maria"))


def test_api_responde_504_sem_reply_e_503_com_broker_fora(monkeypatch):
    from src.a5.api import alertas as api_alertas

    bus, s3 = _s3()
    monkeypatch.setattr(api_alertas.service, "_s3", s3)
    bus.responder("ods.s3.alert_action.command", "ods.s3.alert_action.reply", lambda env: None)
    c = TestClient(app)
    r = c.post(f"/alertas/{ID}/ack", json={"usuario": "maria"})
    assert r.status_code == 504 and "não respondeu a tempo" in r.json()["detail"]
    assert "Barramento" in r.json()["tecnico"]  # o motivo tecnico segue na resposta (e no log)
    bus.entregas_falham = True
    assert c.post(f"/alertas/{ID}/ack", json={"usuario": "maria"}).status_code == 503


# ---- artefatos e S2 --------------------------------------------------------------------

def test_artefato_e_anunciado_em_artifact_published_com_o_descritor():
    bus = BarramentoMemoria()
    assert S1ClientKafka(bus).publicar_zonas(_descritor(), None) is True
    msg = bus.publicadas[-1]
    assert (msg["schema"], msg["message_type"], msg["producer"]) == ("ods.artifact.published", "event", "A5")
    assert msg["payload"]["kind"] == "ZONES" and msg["payload"]["uri"].startswith("registry://a5/")
    assert not {"captured_at", "session_id", "sequence"} & msg.keys()  # EV-SERVICO sem campos de sinal


def _regras():
    return ConteudoRegras(artifact_version="rules-a5-3", rules=[RegraS2(
        rule_id="a5-galpao-solda-luva", zone_id="galpao-solda", equipment_item="luva",
        min_confidence=0.30, uncertain_below=0.40, min_duration_ms=5000, debounce_ms=2000)])


def test_regras_vao_por_comando_ao_s2_com_o_message_id_pedido():
    bus = BarramentoMemoria()
    bus.responder("ods.s2.rules.command", "ods.s2.rules.reply", lambda env: {"status": "OK", "applied_rule_ids": [r["rule_id"] for r in env["payload"]["rules"]]})
    mid = "8c1a7e2b-0d3f-4a5b-9c6d-7e8f9a0b1c2d"
    reply = S2ClientKafka(bus).enviar_regras(_regras(), message_id=mid)
    assert reply.status == "OK" and reply.applied_rule_ids == ["a5-galpao-solda-luva"]
    assert [m["schema"] for m in bus.publicadas] == ["ods.s2.rules.command"]  # o anuncio e outro passo
    cmd = bus.publicadas[0]
    assert cmd["message_id"] == mid and cmd["target"] == "S2"
    regra = cmd["payload"]["rules"][0]
    assert (regra["min_confidence"], regra["uncertain_below"]) == (0.30, 0.40)  # obrigatorios no 6c


def test_s2_recusa_as_regras():
    bus = BarramentoMemoria()
    bus.responder("ods.s2.rules.command", "ods.s2.rules.reply", lambda env: {"status": "ERROR", "error": {"code": "UNKNOWN_ZONE", "message": "x"}})
    reply = S2ClientKafka(bus).enviar_regras(_regras())
    assert (reply.status, reply.error_code) == ("ERROR", "UNKNOWN_ZONE")
    assert [m["schema"] for m in bus.publicadas] == ["ods.s2.rules.command"]


def test_artefato_rules_e_anunciado_pelo_cliente_do_s2():
    bus = BarramentoMemoria()
    S2ClientKafka(bus).anunciar_regras(_descritor("RULES"))
    assert [(m["schema"], m["payload"]["kind"]) for m in bus.publicadas] == [("ods.artifact.published", "RULES")]


# ---- S4 --------------------------------------------------------------------------------

CLIPE = {"clip_id": "3c4d5e6f-7a8b-4c9d-8e0f-1a2b3c4d5e6f", "media_type": "CLIP", "media_uri": "s4://clips/c.mp4",
         "start_at": AGORA, "end_at": "2026-10-30T13:50:48.274Z", "hash_sha256": "0" * 64}


OUTRO = "4d5e6f7a-8b9c-4dae-8f01-2b3c4d5e6f70"
NOVO = "5e6f7a8b-9cad-4ebf-8012-3c4d5e6f7a81"


def test_clipe_vem_do_evento_do_s4_ou_da_consulta_e_clipe_inexistente_e_none():
    bus = BarramentoMemoria()
    s4 = S4ClientKafka(bus)
    bus.injetar("ods.s4.clip", CLIPE, produtor="S4")
    assert s4.obter_clipe(CLIPE["clip_id"]).media_uri == "s4://clips/c.mp4"
    n = len(bus.publicadas)
    bus.responder("ods.s4.clip.query", "ods.s4.clip.query.reply", lambda env: {"status": "OK", "clips": []})
    assert s4.obter_clipe(OUTRO) is None and len(bus.publicadas) == n + 1
    bus.responder("ods.s4.clip.query", "ods.s4.clip.query.reply", lambda env: {"status": "OK", "clips": [{**CLIPE, "clip_id": NOVO}]})
    assert s4.obter_clipe(NOVO).clip_id == NOVO
    bus.perder_proximas = 9
    assert s4.obter_clipe("6f7a8b9c-adbe-4fc0-8123-4d5e6f7a8b92") is None  # S4 mudo: o historico segue sem a evidencia


def test_alerta_sem_clip_id_acha_o_clipe_pelo_event_id_do_s2():
    """O S4 grava cada ods.s2.event com o mesmo event_id; se o alerta do S3 vier sem clip_id, o A5 acha pelo evento."""
    evento, outro_evento = "7a8b9cad-becf-4d01-8234-5e6f7a8b9ca3", "8b9cadbe-cfd0-4e12-8345-6f7a8b9cadb4"
    bus = BarramentoMemoria()
    s4 = S4ClientKafka(bus)
    # 1) pelo cache de ods.s4.clip: a foto chega antes, o video depois; vale o video
    bus.injetar("ods.s4.clip", {**CLIPE, "clip_id": OUTRO, "event_id": evento, "media_type": "SNAPSHOT"}, produtor="S4")
    bus.injetar("ods.s4.clip", {**CLIPE, "event_id": evento}, produtor="S4")
    assert s4.clipe_do_alerta(None, evento).clip_id == CLIPE["clip_id"]
    assert s4.clipe_do_alerta(NOVO, evento).clip_id == CLIPE["clip_id"]  # clip_id que o S4 nao acha: tenta o evento
    # 2) fora do cache: consulta ods.s4.clip.query por event_id
    pedidos = []
    def responde(env):
        pedidos.append(env.payload if hasattr(env, "payload") else env["payload"])
        return {"status": "OK", "clips": [{**CLIPE, "clip_id": NOVO, "event_id": outro_evento}]}
    bus.responder("ods.s4.clip.query", "ods.s4.clip.query.reply", responde)
    assert s4.clipe_do_alerta(None, outro_evento).clip_id == NOVO
    assert pedidos and "event_id" in str(pedidos[-1])
    # 3) evento sem clipe: consulta uma vez e nao repete a cada busca da tela
    bus.responder("ods.s4.clip.query", "ods.s4.clip.query.reply", lambda env: {"status": "OK", "clips": []})
    n = len(bus.publicadas)
    sem = "9cadbecf-d0e1-4f23-8456-7a8b9cadbec5"
    assert s4.clipe_do_alerta(None, sem) is None and s4.clipe_do_alerta(None, sem) is None
    assert len(bus.publicadas) == n + 1
    assert s4.clipe_do_alerta(None, None) is None


def test_url_de_reproducao_usa_a_base_configurada(monkeypatch):
    s4 = S4ClientKafka(BarramentoMemoria())
    assert s4.url_de_reproducao("s4://clips/c.mp4") == "s4://clips/c.mp4"  # sem base: a referencia, sem video falso
    monkeypatch.setattr(settings, "s4_playback_base", "http://s4.lab:9000/media/")
    assert s4.url_de_reproducao("s4://clips/c.mp4") == "http://s4.lab:9000/media/clips/c.mp4"
    # rota real do S4 (02/12): por clip_id, repassada pelo nginx do front
    monkeypatch.setattr(settings, "s4_playback_base", "/s4-midia/{clip_id}/media")
    assert s4.url_de_reproducao("s4://clips/c.mp4", "abc-123") == "/s4-midia/abc-123/media"
    assert s4.url_de_reproducao("s4://clips/c.mp4") == "s4://clips/c.mp4"  # sem clip_id: so a referencia


# ---- registro de artefatos e RULES do 6c -----------------------------------------------

def test_registro_serve_o_conteudo_da_versao_vigente():
    c = TestClient(app)
    c.post("/zonas", json={"id": "z1", "camera_id": "cam-galpao"})
    c.post("/politica/zonas/z1", json={"zona": {"id": "z1"}, "equipamentos_obrigatorios": ["capacete"]})
    pub = {a["artifact_id"]: a for a in c.get("/integracoes/artefatos").json()}
    d = pub["rules-a5"]["descritor"]
    assert d["uri"] == "registry://a5/rules-a5/1"  # padrao: sem endereco publico configurado
    r = c.get("/registro/rules-a5/1")
    assert r.status_code == 200 and r.headers["x-artifact-version"] == "rules-a5-1"
    assert r.json()["rules"][0]["min_confidence"] == 0.30
    assert c.get("/registro/rules-a5/9").status_code == 404  # versao que ainda nao existe
    assert c.get("/registro/nao-existe/1").status_code == 404


def test_uri_dos_artefatos_segue_a_base_configurada(monkeypatch):
    monkeypatch.setattr(settings, "registry_base_url", "http://a5.lab:8000/registro/")
    c = TestClient(app)
    c.post("/zonas", json={"id": "z2", "camera_id": "cam-doca"})
    c.post("/politica/zonas/z2", json={"zona": {"id": "z2"}, "equipamentos_obrigatorios": ["capacete"]})
    uris = {a["kind"]: a["descritor"]["uri"] for a in c.get("/integracoes/artefatos").json()}
    assert uris["RULES"] == "http://a5.lab:8000/registro/rules-a5/1"
    assert c.get("/politica/routing").json()["artifact"]["uri"].startswith("http://a5.lab:8000/registro/routing-a5/")


# ---- o consumidor/produtor Kafka de verdade, contra um Kafka falso ---------------------

class FakeCluster:
    def __init__(self):
        self.msgs: dict[str, list[bytes]] = {}
        self.ganchos: dict[str, callable] = {}
        self.chaves: list[tuple[str, bytes | None]] = []
        self.trava = threading.Lock()

    def adicionar(self, topico: str, valor: bytes) -> None:
        with self.trava:
            self.msgs.setdefault(topico, []).append(valor)


class _Msg:
    def __init__(self, v): self._v = v
    def value(self): return self._v
    def error(self): return None


class FakeProducer:
    def __init__(self, cluster, conf): self.c, self.conf = cluster, conf
    def produce(self, topic, value, key=None, callback=None):
        self.c.adicionar(topic, value)
        self.c.chaves.append((topic, key))
        if callback: callback(None, _Msg(value))
        gancho = self.c.ganchos.get(topic)
        if gancho: gancho(value)
    def flush(self, t=None): return 0
    def list_topics(self, timeout=None): return object()


class FakeConsumer:
    def __init__(self, cluster, conf):
        self.c, self.conf, self.pos, self.fechado = cluster, conf, {}, False
    def subscribe(self, topicos, on_assign=None):
        with self.c.trava:  # "latest": so o que chegar depois
            self.pos = {t: len(self.c.msgs.get(t, [])) for t in topicos}
        if on_assign: on_assign(self, [])
    def poll(self, timeout=None):
        with self.c.trava:
            for t, p in self.pos.items():
                fila = self.c.msgs.get(t, [])
                if p < len(fila):
                    self.pos[t] = p + 1
                    return _Msg(fila[p])
        time.sleep(0.01)
        return None
    def close(self): self.fechado = True


def _kafka_falso():
    cluster = FakeCluster()
    bus = BarramentoKafka(
        bootstrap="broker.teste:9093", group_id="A5-teste",
        fabrica=(lambda conf: FakeProducer(cluster, conf), lambda conf: FakeConsumer(cluster, conf)),
    )
    return cluster, bus


def _servidor_s3(cluster):
    """Faz o papel do S3: atende alert_action.command publicando a reply no topico de reply."""
    def atende(valor: bytes):
        env = json.loads(valor)
        resposta = {
            "message_type": "reply", "message_id": "r-" + env["message_id"], "schema": "ods.s3.alert_action.reply",
            "schema_version": "1.0", "producer": "S3", "published_at": AGORA, "correlation_id": env["message_id"],
            "payload": {"status": "OK", "alert_id": env["payload"]["alert_id"], "state": "ACKNOWLEDGED"},
        }
        cluster.adicionar("ods.s3.alert_action.reply", json.dumps(resposta).encode())
    cluster.ganchos["ods.s3.alert_action.command"] = atende


def test_kafka_comando_e_reply_de_ponta_a_ponta_no_broker_falso():
    cluster, bus = _kafka_falso()
    s3 = S3ClientKafka(bus)
    _servidor_s3(cluster)
    try:
        reply = s3.enviar_acao(AcaoAlertaS3(alert_id=ID, action="ACKNOWLEDGE", actor="user:maria"))
    finally:
        bus.parar()
    assert (reply.status, reply.state) == ("OK", "ACKNOWLEDGED")
    assert ("ods.s3.alert_action.command", ID) in [(t, k) for t, k in cluster.chaves]
    bruto = cluster.msgs["ods.s3.alert_action.command"][0]
    assert json.loads(bruto)["producer"] == "A5"


def test_kafka_consumidor_recebe_alerta_publicado_pelo_s3_e_ignora_lixo():
    cluster, bus = _kafka_falso()
    s3 = S3ClientKafka(bus)
    s3._hidratado = True
    bus.iniciar()
    assert bus._pronto.wait(3)
    try:
        cluster.adicionar("ods.s3.alert", b"isto nao e json")
        env = {"message_type": "event", "message_id": "m-1", "schema": "ods.s3.alert", "schema_version": "1.0", "producer": "S3",
               "published_at": AGORA, "sequence": 0, "payload": _alerta()}
        cluster.adicionar("ods.s3.alert", json.dumps(env).encode())
        for _ in range(100):
            if s3._alertas:
                break
            time.sleep(0.02)
    finally:
        bus.parar()
    assert list(s3._alertas) == [ID]
    assert "JSON invalido" in bus.descartadas


def test_kafka_usa_o_group_id_e_o_endereco_configurados_e_o_mapa_de_topicos(monkeypatch):
    confs = []
    cluster = FakeCluster()
    bus = BarramentoKafka(
        bootstrap="outro-host:9093", group_id="A5-meu-grupo",
        fabrica=(lambda conf: confs.append(conf) or FakeProducer(cluster, conf), lambda conf: confs.append(conf) or FakeConsumer(cluster, conf)),
    )
    monkeypatch.setattr(settings, "kafka_topic_map", json.dumps({"ods.artifact.published": "ods.registro.artefato_publicado"}))
    bus.publicar(evento_servico("ods.artifact.published", _descritor().model_dump(mode="json")))
    assert "ods.registro.artefato_publicado" in cluster.msgs
    assert confs[0]["bootstrap.servers"] == "outro-host:9093"


def test_kafka_publicar_com_erro_de_entrega_levanta_erro_do_barramento():
    class Quebrado(FakeProducer):
        def produce(self, topic, value, key=None, callback=None):
            callback("broker indisponivel", None)

    bus = BarramentoKafka(bootstrap="x:1", fabrica=(lambda conf: Quebrado(FakeCluster(), conf), lambda conf: None))
    with pytest.raises(ErroDoBarramento, match="entrega recusada"):
        bus.publicar(evento_servico("ods.artifact.published", _descritor().model_dump(mode="json")))

    class SemBiblioteca:
        def __call__(self, conf): raise RuntimeError("librdkafka ausente")

    bus2 = BarramentoKafka(bootstrap="x:1", fabrica=(SemBiblioteca(), None))
    with pytest.raises(ErroDoBarramento, match="falha ao publicar"):
        bus2.publicar(evento_servico("ods.artifact.published", _descritor().model_dump(mode="json")))
    assert bus2.saude().startswith("erro")


def test_modo_mock_nao_cria_barramento_e_kafka_cria_os_clientes_reais(monkeypatch):
    from src.a5.integrations import bus as modulo_bus
    from src.a5.integrations.s3_client import S3ClientMock, get_s3_client

    assert modulo_bus.get_bus() is None and isinstance(get_s3_client(), S3ClientMock)
    monkeypatch.setattr(settings, "s3_client", "kafka")  # so o S3 pelo Kafka
    assert modulo_bus.usa_kafka("s3") and not modulo_bus.usa_kafka("s1")
    monkeypatch.setattr(modulo_bus, "_barramento", BarramentoMemoria())
    from src.a5.integrations import _unicos
    monkeypatch.setattr(_unicos, "_instancias", {})
    assert isinstance(get_s3_client(), S3ClientKafka)


# ---- contrato (ods-validator do TRA-2), reanuncio e registro ----------------------------

def test_mensagem_fora_do_contrato_nao_e_publicada():
    bus = BarramentoMemoria()
    with pytest.raises(ErroDoBarramento, match="fora do contrato"):
        bus.publicar(comando("ods.s3.alert_action.command", "S3", {"alert_id": "nao-e-uuid", "action": "ACKNOWLEDGE", "actor": "user:maria"}))
    with pytest.raises(ErroDoBarramento, match="mute_until"):
        bus.publicar(comando("ods.s3.alert_action.command", "S3", {"alert_id": ID, "action": "MUTE", "actor": "user:maria"}))
    assert bus.publicadas == []


def test_validacao_de_contrato_pode_ser_desligada(monkeypatch):
    monkeypatch.setattr(settings, "validar_contratos", False)
    bus = BarramentoMemoria()
    bus.publicar(evento_servico("ods.artifact.published", {}))
    assert len(bus.publicadas) == 1


def test_mensagens_que_o_a5_publica_passam_no_ods_validator(monkeypatch):
    """Envelope real do A5 (anuncio, comando de regras, acao e consulta ao S3) contra os JSON Schemas do b1."""
    from ods_validator import Validator

    from src.a5.integrations.contracts.envelope import consulta

    val = Validator()
    regras = ConteudoRegras(artifact_version="rules-a5-1", rules=[RegraS2(
        rule_id="a5-z-capacete", zone_id="z", equipment_item="capacete", min_confidence=0.7, uncertain_below=0.85,
        min_duration_ms=5000, debounce_ms=2000)])
    for env in (
        evento_servico("ods.artifact.published", _descritor("PPE_CATALOG").model_dump(mode="json")),
        comando("ods.s2.rules.command", "S2", regras.model_dump(mode="json")),
        comando("ods.s3.alert_action.command", "S3", {"alert_id": ID, "action": "MUTE", "actor": "user:maria",
                                                       "mute_until": "2026-10-30T14:00:00.000Z"}),
        consulta("ods.s3.alerts.query", "S3", {"state": "CREATED", "limit": 500}),
        consulta("ods.s4.clip.query", "S4", {"clip_id": NOVO}),
    ):
        assert val.find_message_errors(json.loads(serializar(env))) == [], env.schema_name


def test_componente_pode_ficar_em_mock_com_o_kafka_ligado(monkeypatch):
    from src.a5.integrations import bus as modulo_bus

    monkeypatch.setattr(settings, "bus", "kafka")
    monkeypatch.setattr(settings, "s2_client", "mock")
    assert modulo_bus.usa_kafka("i9") and modulo_bus.usa_kafka("s3") and not modulo_bus.usa_kafka("s2")


def test_reanunciar_repete_a_versao_vigente_com_a_uri_atual_e_o_hash_do_registro(monkeypatch):
    import hashlib

    from src.a5.integrations import bus as modulo_bus
    from src.a5.modules.publicacao.service import PublicacaoService

    monkeypatch.setattr(settings, "registry_base_url", "registry://a5")
    c = TestClient(app)
    servico = PublicacaoService()
    servico.sincronizar()
    versao = next(a for a in servico.listar_publicados() if a["artifact_id"] == "ppe-a5")["artifact_version"]

    bus = BarramentoMemoria()
    monkeypatch.setattr(modulo_bus, "_barramento", bus)
    monkeypatch.setattr(settings, "bus", "kafka")
    monkeypatch.setattr(settings, "registry_base_url", "http://136.111.254.249:8095/registro")
    r = servico.reanunciar()
    assert versao in r["reanunciados"] and not r["erros"]
    anuncio = next(m["payload"] for m in bus.publicadas if m["payload"]["artifact_id"] == "ppe-a5")
    n = versao.rsplit("-", 1)[1]
    assert anuncio["artifact_version"] == versao  # sem versao nova
    assert anuncio["uri"] == f"http://136.111.254.249:8095/registro/ppe-a5/{n}"

    corpo = c.get(f"/registro/ppe-a5/{n}")
    assert corpo.status_code == 200
    assert hashlib.sha256(corpo.content).hexdigest() == anuncio["hash_sha256"] == corpo.headers["x-artifact-hash"]
    assert any(i["equipment_item"] == "capacete" for i in corpo.json()["items"])  # catalogo global inicial


def test_reply_do_s4_segue_o_schema_configurado(monkeypatch):
    """O S4 no ar responde em ods.s4.clip.query.reply; se alinhar ao b1 (ods.s4.clip.reply), basta configurar."""
    monkeypatch.setattr(settings, "s4_clip_reply_schema", "ods.s4.clip.reply")
    bus = BarramentoMemoria()
    s4 = S4ClientKafka(bus)
    bus.responder("ods.s4.clip.query", "ods.s4.clip.reply", lambda env: {"status": "OK", "clips": [{**CLIPE, "clip_id": NOVO}]})
    assert s4.obter_clipe(NOVO).clip_id == NOVO


# ---- RULES com o S2 fora: a API nao espera e as tentativas nao enchem o topico ----------

def _servico_s2_kafka(monkeypatch, bus, regras=None):
    from src.a5.modules.publicacao import service as pub

    servico = pub.PublicacaoService(s2=S2ClientKafka(bus))
    monkeypatch.setattr(servico, "montar_regras", lambda: regras if regras is not None else _regras().rules)
    return pub, servico


def _do_s2(bus, schema):
    return [m for m in bus.publicadas if m["schema"] == schema]


def _s2_responde_ok(bus):
    bus.perder_proximas = 0
    bus.responder("ods.s2.rules.command", "ods.s2.rules.reply",
                  lambda env: {"status": "OK", "applied_rule_ids": [x["rule_id"] for x in env["payload"]["rules"]]})


def test_rules_e_registrada_e_anunciada_na_hora_mesmo_com_o_s2_fora(monkeypatch):
    """Pedido do I9 (02/12): o S2 carrega as regras do registro na partida, entao o artefato nao espera o OK."""
    bus = BarramentoMemoria()
    bus.perder_proximas = 99  # S2 mudo
    pub, servico = _servico_s2_kafka(monkeypatch, bus)
    r = servico.sincronizar()  # como numa rota da API: nao espera o S2
    assert "rules-a5-1" in r["enviados"] and r["pendentes"] == ["rules-a5"]
    anuncio = next(m["payload"] for m in _do_s2(bus, "ods.artifact.published") if m["payload"]["kind"] == "RULES")
    assert anuncio["artifact_id"] == "rules-a5" and anuncio["owner"] == "A5"
    corpo = TestClient(app).get("/registro/rules-a5/1")
    assert corpo.status_code == 200 and corpo.json()["artifact_version"] == "rules-a5-1"
    import hashlib
    assert hashlib.sha256(corpo.content).hexdigest() == anuncio["hash_sha256"]
    assert _do_s2(bus, "ods.s2.rules.command") == []  # o comando e do laco de segundo plano


def test_comando_ao_s2_tem_backoff_e_repete_o_mesmo_message_id_da_versao(monkeypatch):
    bus = BarramentoMemoria()
    bus.perder_proximas = 99  # S2 mudo
    pub, servico = _servico_s2_kafka(monkeypatch, bus)
    comandos = lambda: _do_s2(bus, "ods.s2.rules.command")  # noqa: E731

    pub.acordar_publicacao.clear()
    r = servico.sincronizar()  # rota da API
    assert r["pendentes"] == ["rules-a5"] and comandos() == [] and pub.acordar_publicacao.is_set()

    r = servico.sincronizar(incluir_regras=True)  # laco de segundo plano: tenta e falha
    assert "rules-a5" in r["erros"] and len(comandos()) == 2  # pedido + 1 reenvio
    r = servico.sincronizar(incluir_regras=True)  # logo depois: espera o backoff, nada sai
    assert r["pendentes"] == ["rules-a5"] and len(comandos()) == 2

    monkeypatch.setattr(pub, "_rules_falhas", {**pub._rules_falhas, "proxima": 0.0})  # passou o tempo
    _s2_responde_ok(bus)
    r = servico.sincronizar(incluir_regras=True)
    assert "rules-a5" not in r["erros"] and servico.estado_rules_s2() == {
        "vigente": "rules-a5-1", "confirmada_pelo_s2": "rules-a5-1"}
    assert len({m["message_id"] for m in comandos()}) == 1  # todos os reenvios sao o mesmo comando
    assert len([m for m in _do_s2(bus, "ods.artifact.published") if m["payload"]["kind"] == "RULES"]) == 1

    n = len(comandos())
    servico.sincronizar(incluir_regras=True)  # S2 ja confirmou e nada mudou: nao reenvia
    assert len(comandos()) == n


def test_regras_novas_ganham_versao_nova_e_message_id_novo(monkeypatch):
    bus = BarramentoMemoria()
    _s2_responde_ok(bus)
    regras = list(_regras().rules)
    pub, servico = _servico_s2_kafka(monkeypatch, bus, regras)
    servico.sincronizar(incluir_regras=True)
    regras[0] = regras[0].model_copy(update={"min_duration_ms": 10000})
    servico.sincronizar(incluir_regras=True)
    cmds = _do_s2(bus, "ods.s2.rules.command")
    assert [c["payload"]["artifact_version"] for c in cmds] == ["rules-a5-1", "rules-a5-2"]
    assert cmds[0]["message_id"] != cmds[1]["message_id"]
    # versoes sao imutaveis: a substituida continua servida, com os mesmos bytes (o hash do anuncio confere)
    c = TestClient(app)
    v1, v2 = c.get("/registro/rules-a5/1"), c.get("/registro/rules-a5/2")
    assert v1.status_code == v2.status_code == 200
    assert v1.headers["x-artifact-version"] == "rules-a5-1" and v1.content != v2.content
    from src.a5.modules.publicacao.service import hash_conteudo
    assert v1.headers["x-artifact-hash"] == hash_conteudo(v1.json())


def test_versao_minima_das_rules_pula_versoes_ja_usadas_fora_do_banco(monkeypatch):
    """rules-a5-1 (0,70/0,85) ja foi enviada ao S2 na nuvem: o conteudo novo precisa sair como rules-a5-2."""
    monkeypatch.setattr(settings, "rules_versao_minima", 2)
    bus = BarramentoMemoria()
    _s2_responde_ok(bus)
    pub, servico = _servico_s2_kafka(monkeypatch, bus)
    r = servico.sincronizar(incluir_regras=True)
    assert "rules-a5-2" in r["enviados"]
    assert _do_s2(bus, "ods.s2.rules.command")[0]["payload"]["artifact_version"] == "rules-a5-2"


# ---- P6 e I3 reais (formatos vistos no Kafka da nuvem em 27/11/2026) --------------------

def test_p6_pelo_kafka_lista_as_fontes_da_sessao_e_as_cameras_configuradas(monkeypatch):
    from src.a5.integrations.kafka_clients import P6ClientKafka

    monkeypatch.setattr(settings, "p6_cameras", "cam-fixa:Camera fixa:800x600;quebrada")
    bus = BarramentoMemoria()
    p6 = P6ClientKafka(bus)
    bus.injetar("ods.session.started", {"mode": "REPLAY", "started_at": AGORA, "sources": ["cam0"],
                                        "recording_id": "rec-001", "reason": "START"}, produtor="P6")
    monkeypatch.setattr(p6, "_ler_cauda", lambda schema, n: [
        {"source_id": "cam0", "payload": {"frame_index": 24, "image_width": 640, "image_height": 480}}
    ] if schema == "ods.p4.frame" else [])
    cams = {c.id: c for c in p6.listar_cameras()}
    assert set(cams) == {"cam-fixa", "quebrada", "cam0"}  # nada do mock (cam-galpao...)
    assert (cams["cam0"].largura, cams["cam0"].altura, cams["cam0"].fonte) == (640, 480, "p6-kafka")
    assert (cams["cam-fixa"].largura, cams["cam-fixa"].altura) == (800, 600)
    frame = p6.obter_frame("cam0")
    assert frame.largura == 640 and "Imagem de referência".encode() in frame.conteudo
    with pytest.raises(LookupError):
        p6.obter_frame("cam-galpao")


def test_i3_pelo_kafka_guarda_a_calibracao_mais_recente_por_camera():
    from src.a5.integrations.kafka_clients import I3ClientKafka

    bus = BarramentoMemoria()
    i3 = I3ClientKafka(bus)
    i3._historico_lido = True
    H = [[-0.03, -0.04, 29.1], [-0.0005, 0.063, -37.6], [6.4e-05, -0.0049, 1.0]]

    def cal(versao, valid_from):
        return {"valid_from": valid_from, "image_width": 1280, "image_height": 720, "homography_px_to_m": H,
                "reference_frame": {"space_id": "quadra-volei-fivb"}, "intrinsics": {}, "distortion": []}

    bus.injetar("ods.i3.calibration", cal("2", "2026-11-25T23:18:41.799Z"), produtor="I3",
                source_id="INV1", artifact_version="cal-INV1-2")
    bus.injetar("ods.i3.calibration", cal("1", "2026-11-24T00:00:00.000Z"), produtor="I3",
                source_id="INV1", artifact_version="cal-INV1-1")  # mais antiga chegando depois: ignorada
    c = i3.obter_calibracao("INV1")
    assert c.artifact_version == "cal-INV1-2" and c.space_id == "quadra-volei-fivb" and c.image_width == 1280
    assert i3.obter_calibracao("cam0") is None  # sem calibracao: zonas em PIXELS



def test_envelope_sem_schema_version_e_published_at_e_aceito_como_no_b1():
    """O P6 publica ods.session.started so com os campos exigidos pelo contrato b1."""
    bruto = json.dumps({"schema": "ods.session.started", "message_id": "5a19f6ae-8dc1-4b69-b093-9c7bafdb5e89",
                        "message_type": "event", "producer": "P6", "payload": {"sources": ["cam0"]}})
    env, motivo = validar_envelope(bruto, {"ods.session.started"})
    assert motivo is None and env["payload"]["sources"] == ["cam0"]



def test_p6_guarda_as_cameras_vistas_para_sobreviver_a_retencao_do_kafka(monkeypatch):
    """O broker apaga ods.session.started antigos: a camera ja vista continua na lista depois de reiniciar."""
    from src.a5.integrations.kafka_clients import P6ClientKafka

    monkeypatch.setattr(settings, "p6_cameras", "")
    bus = BarramentoMemoria()
    p6 = P6ClientKafka(bus)
    bus.injetar("ods.session.started", {"sources": ["cam0"]}, produtor="P6")
    monkeypatch.setattr(p6, "_ler_cauda", lambda schema, n: [
        {"source_id": "cam0", "payload": {"image_width": 640, "image_height": 480}}] if schema == "ods.p4.frame" else [])
    assert [c.id for c in p6.listar_cameras()] == ["cam0"]

    reiniciado = P6ClientKafka(BarramentoMemoria())  # o Kafka nao tem mais nada
    monkeypatch.setattr(reiniciado, "_ler_cauda", lambda schema, n: [])
    cams = reiniciado.listar_cameras()
    assert [(c.id, c.largura, c.altura) for c in cams] == [("cam0", 640, 480)]
