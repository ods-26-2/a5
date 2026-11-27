"""Casos de erro e rotas que os outros testes nao exercitavam: saude, subida, usuarios, catalogo, turnos,
acoes de alerta recusadas pelo S3 e o ramo Postgres/Supabase do banco."""
import pytest
from fastapi.testclient import TestClient

from src.a5.db import session as db_session
from src.a5.db.session import _criar_engine
from src.a5.integrations.contracts.ods import ErroReply, ReplyAcaoS3
from src.a5.integrations.s3_client import get_s3_client
from src.a5.main import app

client = TestClient(app)
ALERTA = "0f1e2d3c-4b5a-4968-8776-655443322110"


def _h(usuario: str, senha: str) -> dict:
    token = client.post("/auth/login", json={"id": usuario, "senha": senha}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


ADMIN = lambda: _h("administrador", "admin123")  # noqa: E731


# ---- saude e subida -------------------------------------------------------------------

def test_health_lista_banco_e_dependencias():
    r = client.get("/health").json()
    assert r["a5"] == "ok" and r["banco"] == "ok" and r["s3"] == "ok"
    assert r["p6"].startswith("ok") and r["i3"].startswith("ok")
    assert {"s1", "s2", "i9", "s4"} <= r.keys()


def test_subida_da_aplicacao_publica_o_que_falta():
    with TestClient(app) as c:  # roda o lifespan
        assert c.get("/health").status_code == 200
        assert c.get("/integracoes/artefatos").status_code == 200


def test_banco_postgres_usa_psycopg_e_o_pooler_6543_desliga_prepared_statements():
    pytest.importorskip("psycopg", reason="driver do Postgres nao instalado (vem no requirements/Docker)")
    e = _criar_engine("postgresql://u:p@db.exemplo.supabase.co:5432/postgres")
    assert e.dialect.driver == "psycopg" and e.url.port == 5432
    pooler = _criar_engine("postgres://u:p@aws-0-sa.pooler.supabase.com:6543/postgres")
    assert pooler.dialect.driver == "psycopg" and pooler.url.port == 6543
    assert _opcoes_de_conexao("postgresql://u:p@h:6543/postgres") == {"prepare_threshold": None}
    assert _opcoes_de_conexao("postgresql://u:p@h:5432/postgres") == {}
    sqlite = _criar_engine("sqlite://")
    assert sqlite.dialect.name == "sqlite"


def _opcoes_de_conexao(url: str) -> dict:
    """connect_args que o A5 passa ao create_engine para esta URL (captura sem conectar)."""
    capturado = {}
    original = db_session.create_engine
    db_session.create_engine = lambda u, **kw: capturado.update(kw.get("connect_args", {})) or original("sqlite://")
    try:
        _criar_engine(url)
    finally:
        db_session.create_engine = original
    return capturado


# ---- usuarios (so administrador) ------------------------------------------------------

def test_usuarios_crud_e_erros():
    adm = ADMIN()
    assert client.get("/usuarios", headers=_h("operador", "operador123")).status_code == 403
    novo = {"id": "lucia", "nome": "Lucia", "papel": "auditor", "senha": "senha-forte"}
    assert client.post("/usuarios", json=novo, headers=adm).status_code == 200
    assert client.post("/usuarios", json=novo, headers=adm).status_code == 400  # id repetido
    assert client.get("/usuarios/lucia", headers=adm).json()["papel"] == "auditor"
    assert client.get("/usuarios/ninguem", headers=adm).status_code == 404
    assert client.patch("/usuarios/lucia", json={"papel": "supervisor"}, headers=adm).json()["papel"] == "supervisor"
    assert client.patch("/usuarios/ninguem", json={"nome": "x"}, headers=adm).status_code == 404
    client.patch("/usuarios/lucia", json={"ativo": False}, headers=adm)
    login = client.post("/auth/login", json={"id": "lucia", "senha": "senha-forte"})
    assert login.status_code == 401  # usuario desativado nao entra
    # desativado nao entra no arquivo de permissoes do S3
    membros = client.get("/integracoes/s3/permissoes").json()["members"]
    assert "user:lucia" not in [m for ids in membros.values() for m in ids]


# ---- catalogo de EPIs -----------------------------------------------------------------

def test_catalogo_epis_criar_atualizar_desativar_e_erros():
    adm = ADMIN()
    assert client.post("/catalogo/epis", json={"id": "Face Shield", "nome": "x"}, headers=adm).status_code == 422
    novo = {"id": "protetor_x9", "nome": "Protetor X9", "aliases": ["escudo-x9"]}
    assert client.post("/catalogo/epis", json=novo, headers=adm).status_code == 201
    assert client.post("/catalogo/epis", json=novo, headers=adm).status_code == 400  # repetido
    assert client.put("/catalogo/epis/protetor_x9", json={"nome": "Escudo X9"}, headers=adm).json()["nome"] == "Escudo X9"
    assert client.put("/catalogo/epis/nao_existe", json={"nome": "x"}, headers=adm).status_code == 404
    assert client.delete("/catalogo/epis/protetor_x9", headers=adm).json()["ativo"] is False
    ativos = client.get("/catalogo/epis?incluir_inativos=false").json()
    assert "protetor_x9" not in [e["id"] for e in ativos]
    assert client.post("/catalogo/epis", json=novo, headers=_h("supervisor", "supervisor123")).status_code == 403


def test_epi_exigido_por_politica_nao_pode_ser_desativado():
    client.post("/zonas", json={"id": "z1", "camera_id": "cam-galpao"})
    client.post("/politica/zonas/z1", json={"zona": {"id": "z1"}, "equipamentos_obrigatorios": ["capacete"]})
    r = client.delete("/catalogo/epis/capacete", headers=ADMIN())
    assert r.status_code == 409 and "z1" in r.json()["detail"]
    # zona com politica: o catalogo da zona so muda salvando nova versao da politica
    assert client.post("/catalogo/zonas/z1", json={"zona_id": "z1", "epi_id": "luvas"}).status_code == 409


def test_catalogo_por_zona_sem_politica():
    client.post("/zonas", json={"id": "z2", "camera_id": "cam-doca"})
    entrada = client.post("/catalogo/zonas/z2", json={"zona_id": "z2", "epi_id": "luvas"})
    assert entrada.status_code == 200
    assert [e["epi_id"] for e in client.get("/catalogo/zonas/z2").json()] == ["luvas"]
    assert client.delete(f"/catalogo/entradas/{entrada.json()['id']}").json() == {"status": "desativada"}
    assert client.delete("/catalogo/entradas/nao-existe").status_code == 404
    assert client.post("/catalogo/zonas/z2", json={"zona_id": "z2", "epi_id": "nao_existe"}).status_code == 400


# ---- turnos e politica ----------------------------------------------------------------

def test_turnos_da_zona_e_monitoramento_ativo():
    client.post("/zonas", json={"id": "z3", "camera_id": "cam-solda"})
    assert client.get("/monitoramento/zonas/z3/ativo").json() == {"zona_id": "z3", "ativo": True}  # sem grade = sempre
    assert client.get("/monitoramento/zonas/z3/turnos").json() == []
    r = client.put("/monitoramento/zonas/z3/turnos", json=[])
    assert r.status_code == 200 and r.json() == []


def test_politica_erros_e_artefato_routing():
    assert client.get("/politica/zonas/sem-politica").status_code == 404
    assert client.post("/politica/zonas/inexistente", json={"zona": {"id": "x"}, "equipamentos_obrigatorios": ["capacete"]}).status_code == 400
    routing = client.get("/politica/routing").json()
    assert routing["artifact"]["kind"] == "ROUTING" and len(routing["content"]["routes"]) == 1
    client.post("/zonas", json={"id": "z4", "camera_id": "cam-galpao"})
    client.post("/politica/zonas/z4", json={"zona": {"id": "z4"}, "equipamentos_obrigatorios": ["capacete"]})
    assert [p["versao"] for p in client.get("/politica/zonas/z4/versoes").json()] == [1]
    assert len(client.get("/politica").json()) == 1


# ---- alertas: respostas de erro do S3 -------------------------------------------------

def _s3_responde(monkeypatch, codigo: str):
    erro = ReplyAcaoS3(status="ERROR", error=ErroReply(code=codigo, message="recusado"))
    monkeypatch.setattr(get_s3_client(), "enviar_acao", lambda acao: erro)


@pytest.mark.parametrize("codigo,http", [("UNAUTHORIZED_ACTOR", 403), ("INVALID_PAYLOAD", 422), ("ALERT_NOT_FOUND", 404), ("INVALID_TRANSITION", 409)])
def test_codigos_de_erro_do_s3_viram_status_http(monkeypatch, codigo, http):
    _s3_responde(monkeypatch, codigo)
    for rota, corpo in (("ack", {"usuario": "maria"}), ("mute", {"usuario": "maria"})):
        r = client.post(f"/alertas/{ALERTA}/{rota}", json=corpo)
        assert r.status_code == http and codigo in r.json()["detail"]


def test_acao_sem_usuario_nem_login_e_422():
    assert client.post(f"/alertas/{ALERTA}/ack", json={}).status_code == 422
    assert client.post(f"/alertas/{ALERTA}/desligar", json={"usuario": "maria"}).status_code == 422  # sem papel


def test_alertas_ativos_trazem_destinatarios_e_canais():
    a = next(x for x in client.get("/alertas").json() if x["alerta_id"] == ALERTA)
    assert a["destinatarios"] == ["role:supervisor"] and "SOUND" in a["canais"]


def test_rotas_do_s3_exigem_login_quando_configurado(monkeypatch):
    from src.a5.config import settings

    monkeypatch.setattr(settings, "exigir_login", True)
    assert client.get("/integracoes/s3/routing").status_code == 401
    assert client.get("/severidade").status_code == 401
    assert client.put("/severidade", json={"severidade": "LOW"}).status_code == 401
    assert client.put("/severidade", json={"severidade": "LOW"}, headers=_h("operador", "operador123")).status_code == 403
    assert client.get("/integracoes/s3/permissoes", headers=_h("auditor", "auditor123")).status_code == 200
