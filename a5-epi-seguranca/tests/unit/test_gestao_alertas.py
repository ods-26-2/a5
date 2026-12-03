from datetime import datetime, timedelta, timezone

import pytest

from src.a5.auth.permissions import Papel
from src.a5.integrations.s3_client import S3ClientMock
from src.a5.modules.gestao_alertas.service import AcaoRecusada, GestaoAlertasService

A_PROD = "0f1e2d3c-4b5a-4968-8776-655443322110"  # zona-producao-1, HIGH
A_SOLDA = "1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d"  # zona-solda-2, MEDIUM


def _service(s3: S3ClientMock | None = None):
    return GestaoAlertasService(s3_client=s3 or S3ClientMock())


def test_alerta_vem_so_do_s3_com_o_contexto_anexado():
    a = _service().alertas_ativos("zona-producao-1")[0]
    assert a.alerta_id == A_PROD and a.event_id and a.clip_id
    assert (a.zona_id, a.pessoa_id, a.epi) == ("zona-producao-1", "pessoa-001", "capacete")
    assert a.severidade == "alta" and a.estado == "CREATED" and a.duracao_ms == 8000  # HIGH do S3
    pessoa = a.deteccoes[0]
    assert pessoa.label == "pessoa" and 0 <= pessoa.x <= 1


def test_a5_nao_recebe_nada_de_i1_i9_nem_s2():
    """A5 so recebe de S3 (alertas), S4 (clipes) e P6 (cameras); I1 nao participa e I9/S2 so recebem."""
    import importlib

    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("src.a5.integrations.i1_client")
    for modulo in ("i9_client", "s2_client", "s1_client"):
        m = importlib.import_module(f"src.a5.integrations.{modulo}")
        assert not [n for n in dir(m) if n.startswith(("listar", "receber", "obter"))]


def test_reconhecer_manda_acknowledge_ao_s3():
    s3 = S3ClientMock()
    service = _service(s3)
    assert service.reconhecer(A_PROD, "supervisor.joana") is True
    cmd = s3.comandos_enviados[-1]
    assert cmd.schema_name == "ods.s3.alert_action.command" and cmd.target == "S3" and cmd.producer == "A5"
    assert cmd.payload == {"alert_id": A_PROD, "action": "ACKNOWLEDGE", "actor": "user:supervisor.joana"}
    a = service.alertas_ativos("zona-producao-1")[0]
    assert a.reconhecido is True and a.estado == "ACKNOWLEDGED"


def test_silenciar_envia_mute_com_mute_until():
    s3 = S3ClientMock()
    service = _service(s3)
    service.silenciar(A_SOLDA, "supervisor.joana", minutos=30)
    payload = s3.comandos_enviados[-1].payload
    assert payload["action"] == "MUTE"
    ate = datetime.fromisoformat(payload["mute_until"].replace("Z", "+00:00"))
    assert timedelta(minutes=29) < ate - datetime.now(timezone.utc) < timedelta(minutes=31)
    a = service.alertas_ativos("zona-solda-2")[0]
    assert a.silenciado and a.estado == "MUTED" and a.silenciado_ate is not None


def test_transicao_invalida_vira_erro_do_s3():
    service = _service()
    service.reconhecer(A_PROD, "joana")
    with pytest.raises(AcaoRecusada) as e:
        service.reconhecer(A_PROD, "joana")  # ACKNOWLEDGED -> ACKNOWLEDGE
    assert e.value.codigo == "INVALID_TRANSITION"
    with pytest.raises(AcaoRecusada) as e:
        service.reconhecer("nao-existe", "joana")
    assert e.value.codigo == "ALERT_NOT_FOUND"


def test_desligamento_negado_para_operador():
    with pytest.raises(PermissionError):
        _service().desligar_manualmente(A_PROD, "operador.carlos", Papel.OPERADOR)


def test_desligamento_fecha_o_alerta_no_s3_e_tira_da_lista():
    s3 = S3ClientMock()
    service = _service(s3)
    registro = service.desligar_manualmente(A_PROD, "supervisor.joana", Papel.SUPERVISOR, motivo="resolvido")
    assert registro.usuario == "supervisor.joana"
    cmd = s3.comandos_enviados[-1].payload
    assert (cmd["action"], cmd["reason"]) == ("CLOSE", "resolvido")
    assert A_PROD not in [a.alerta_id for a in service.alertas_ativos()]
    fechado = next(a for a in service.historico() if a.alerta_id == A_PROD)
    assert fechado.estado == "CLOSED" and fechado.encerrado_por == "user:supervisor.joana"
    assert fechado.motivo_encerramento == "resolvido"  # o S3 nao devolve o motivo: vem do A5


def test_historico_vem_do_s3_com_todos_os_estados_e_quem_agiu():
    h = _service().historico()
    assert len(h) == 7
    assert [a.criado_em for a in h] == sorted((a.criado_em for a in h), reverse=True)  # mais recentes primeiro
    assert {a.estado for a in h} == {"CREATED", "ACKNOWLEDGED", "MUTED", "CLOSED"}
    fechado = next(a for a in h if a.estado == "CLOSED" and a.zona_id == "zona-solda-2")
    assert fechado.reconhecido_por == "user:operador" and fechado.encerrado_por == "user:supervisor"
    assert fechado.evidencia_url and fechado.evidencia_url.startswith("https://s4.mock.local/")


def test_historico_filtros_vao_ao_s3_e_zona_e_usuario_sao_locais():
    s3 = S3ClientMock()
    service = _service(s3)
    assert {a.estado for a in service.historico(estado="CLOSED")} == {"CLOSED"}
    assert {a.severidade for a in service.historico(severidade="alta")} == {"alta"}
    assert {a.zona_id for a in service.historico(zona_id="zona-solda-2")} == {"zona-solda-2"}
    por_usuario = service.historico(usuario="operador")  # reconheceu ou encerrou
    assert por_usuario and all("user:operador" in (a.reconhecido_por, a.encerrado_por) for a in por_usuario)
    desde = datetime(2026, 9, 23, tzinfo=timezone.utc)
    assert all(a.criado_em >= desde for a in service.historico(desde=desde))
    assert len(service.historico(ate=datetime(2026, 9, 22).replace(tzinfo=None))) == 2  # sem fuso = UTC


def test_relatorio_por_zona_vem_do_historico_do_s3_e_respeita_periodo():
    service = _service()
    r = service.relatorio_por_zona("zona-solda-2")
    assert r["total"] == 4
    assert r["por_epi"] == {"oculos": 2, "capacete": 1, "luvas": 1}
    assert r["por_severidade"] == {"media": 2, "alta": 2}
    vazio = service.relatorio_por_zona("zona-solda-2", desde=datetime(2026, 10, 1, tzinfo=timezone.utc))
    assert vazio["total"] == 0 and vazio["por_epi"] == {}


def test_s4_so_devolve_o_descritor_e_a_midia_vai_por_referencia():
    from src.a5.integrations.s4_client import S4ClientMock

    s4 = S4ClientMock()
    clipe = s4.obter_clipe("c-1")
    assert clipe.media_uri.startswith("s4://") and clipe.points_of_interest and clipe.hash_sha256
    assert not hasattr(clipe, "deteccoes")


def test_routing_do_a5_segue_o_6c():
    from src.a5.modules.politica_violacao.routing import montar_routing
    from src.a5.modules.severidade.service import SeveridadeService

    r = montar_routing(SeveridadeService().routes_6c())
    assert r["artifact"]["kind"] == "ROUTING" and r["artifact"]["owner"] == "A5"
    assert len(r["content"]["routes"]) == 1  # o S3 aceita uma rota por event_type
    rota = r["content"]["routes"][0]
    assert rota["event_type"] == "PPE_NON_COMPLIANT" and rota["severity"] in {"HIGH", "MEDIUM", "LOW"}
    assert "SOUND" in rota["channels"] and rota["capture"] is True


def test_alerta_sem_context_le_zona_e_epi_da_mensagem_do_routing():
    """O ods.s3.alert do contrato de 30/10 nao traz zona/EPI/duracao: o A5 le o texto que ele mesmo definiu."""
    from src.a5.integrations.contracts.ods import AlertaS3Payload

    a = AlertaS3Payload(
        alert_id="d3fb0041-d4fc-4b29-8033-cdb2dd1705e2", event_id="6d9f2b1c-3e4a-4b5c-8d6e-7f8a9b0c1d2e",
        title="EPI ausente: luva", message="Pessoa sem luva em galpao-solda há 8 s", severity="HIGH",
        recipients=["role:supervisor"], channels=["SCREEN", "PUSH"], state="CREATED",
        created_at=datetime(2026, 10, 30, 13, 50, tzinfo=timezone.utc),
    )
    m = GestaoAlertasService._montar(a)
    assert (m.zona_id, m.epi, m.duracao_ms, m.pessoa_id, m.deteccoes) == ("galpao-solda", "luva", 8000, "", [])
    alheio = a.model_copy(update={"message": "Crachá recusado na portaria"})  # alerta de outra aplicacao
    assert GestaoAlertasService._montar(alheio).zona_id == ""


def test_so_reconhece_alerta_criado_e_mute_expirado_continua_muted():
    s3 = S3ClientMock()
    service = _service(s3)
    service.silenciar(A_PROD, "joana", minutos=1)
    with pytest.raises(AcaoRecusada) as e:
        service.reconhecer(A_PROD, "joana")  # MUTED -> ACKNOWLEDGE nao existe no contrato do S3
    assert e.value.codigo == "INVALID_TRANSITION"


def test_historico_pagina_com_next_from_at_sem_repetir_nem_perder():
    s3 = S3ClientMock()
    todos = s3.consultar_alertas()
    assert len(todos) == 7
    ids, inicio = [], None
    while True:
        pagina, proximo = s3.consultar_pagina(de=inicio, limite=3)
        assert len(pagina) <= 3
        ids += [a.alert_id for a in pagina]
        if proximo is None:
            break
        inicio = proximo
    assert sorted(ids) == sorted(a.alert_id for a in todos) and len(set(ids)) == 7
    ordem = [(a.created_at, a.alert_id) for a in s3.consultar_alertas()]
    assert ordem == sorted(ordem)  # contrato: created_at e depois alert_id (do mais antigo ao mais novo)
    corte = todos[2].created_at
    assert all(a.created_at < corte for a in s3.consultar_alertas(ate=corte))  # to_at exclusivo
    assert s3.consultar_alertas(de=corte)[0].created_at == corte  # from_at inclusivo
