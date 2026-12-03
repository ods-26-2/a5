"""
Banco de dados do A5 (SQLAlchemy 2.0).

Por padrao usa SQLite em arquivo (`a5.db` na pasta onde o backend roda), sem instalar nada.
Para outro banco (ex.: Supabase/Postgres), basta `A5_DATABASE_URL` (ver README);
o resto do codigo nao muda. As tabelas sao criadas na primeira conexao (`init_db`).

O que fica aqui e so o que o A5 e dono: usuarios e sessoes, catalogo de EPIs, zonas,
politicas (todas as versoes), turnos e o registro dos artefatos enviados. Alertas e
historico de alertas NAO ficam aqui: vem do S3.
"""
from contextlib import contextmanager
from datetime import timezone
from typing import Iterator

from sqlalchemy import DateTime, create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.types import TypeDecorator

from src.a5.config import settings


class Base(DeclarativeBase):
    pass


class DataHoraUTC(TypeDecorator):
    """datetime sempre com fuso UTC na aplicacao; no banco guarda UTC sem fuso (SQLite nao guarda fuso)."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, valor, dialect):
        if valor is None:
            return None
        if valor.tzinfo is None:
            return valor
        return valor.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, valor, dialect):
        return None if valor is None else valor.replace(tzinfo=timezone.utc)


def _criar_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        opcoes: dict = {"connect_args": {"check_same_thread": False}}
        if url in ("sqlite://", "sqlite:///:memory:"):
            opcoes["poolclass"] = StaticPool  # memoria: uma unica conexao compartilhada
        return create_engine(url, **opcoes)
    url = normalizar_url(url)
    opcoes = {"pool_pre_ping": True}
    if ":6543/" in url:
        # Supabase "transaction pooler": nao aceita prepared statements do psycopg.
        opcoes["connect_args"] = {"prepare_threshold": None}
    return create_engine(url, **opcoes)


def normalizar_url(url: str) -> str:
    """Aceita a URL como o Supabase/Heroku entregam (`postgres://` ou `postgresql://`) e usa o driver psycopg 3."""
    for antigo in ("postgres://", "postgresql://"):
        if url.startswith(antigo):
            return "postgresql+psycopg://" + url[len(antigo):]
    return url


engine = _criar_engine(settings.database_url)
_SessionLocal = sessionmaker(engine, expire_on_commit=False)
_iniciado = False


def init_db() -> None:
    """Cria as tabelas que faltam e o catalogo inicial de EPIs (so se a tabela estiver vazia)."""
    global _iniciado
    if _iniciado:
        return
    from src.a5.db import tables  # noqa: F401  (registra os modelos em Base.metadata)
    from src.a5.db.seed import semear_epis, semear_rotas

    Base.metadata.create_all(engine)
    _iniciado = True
    semear_epis()
    semear_rotas()


@contextmanager
def sessao() -> Iterator[Session]:
    """Transacao: confirma ao sair sem erro, desfaz se houver excecao."""
    init_db()
    s = _SessionLocal()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def get_session() -> Iterator[Session]:
    """Para uso como dependencia do FastAPI, se algum dia for preciso."""
    with sessao() as s:
        yield s


def limpar_dados_de_configuracao() -> None:
    """Uso em testes: apaga zonas, politicas, turnos, entradas de catalogo e artefatos enviados.
    Volta a severidade ao padrao. Mantem usuarios, sessoes e o catalogo global de EPIs."""
    from src.a5.db import tables as t

    init_db()
    with sessao() as s:
        for modelo in (t.ArtefatoPublicadoRow, t.ArtefatoVersaoRow, t.TurnoRow, t.PoliticaRow, t.CatalogoEntradaRow, t.ZonaRow, t.RotaAlertaRow, t.AjusteRow, t.CameraP6Row):
            s.query(modelo).delete()
    from src.a5.db.seed import semear_rotas

    semear_rotas()  # a severidade volta ao padrao
