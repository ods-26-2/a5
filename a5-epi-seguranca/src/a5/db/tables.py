"""Tabelas do A5. Estruturas pequenas e proprias; listas (poligono, aliases, equipamentos) ficam em JSON."""
from datetime import datetime

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from src.a5.db.session import Base, DataHoraUTC


class UsuarioRow(Base):
    __tablename__ = "usuarios"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    nome: Mapped[str] = mapped_column(String(200))
    papel: Mapped[str] = mapped_column(String(32))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    senha_sal: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)  # sem senha = nao entra
    senha_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)


class SessaoRow(Base):
    __tablename__ = "sessoes"

    token: Mapped[str] = mapped_column(String(128), primary_key=True)
    usuario_id: Mapped[str] = mapped_column(ForeignKey("usuarios.id"), index=True)
    expira_em: Mapped[datetime] = mapped_column(DataHoraUTC)


class EpiRow(Base):
    __tablename__ = "epis"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    nome: Mapped[str] = mapped_column(String(200))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    aliases: Mapped[list] = mapped_column(JSON, default=list)


class ZonaRow(Base):
    __tablename__ = "zonas"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    nome: Mapped[str | None] = mapped_column(String(200), nullable=True)
    descricao: Mapped[str | None] = mapped_column(Text, nullable=True)
    camera_id: Mapped[str] = mapped_column(String(64), index=True)
    espaco_coordenadas: Mapped[str] = mapped_column(String(32), default="imagem_normalizada")
    poligono: Mapped[list] = mapped_column(JSON, default=list)  # [{"x":..,"y":..}], vazio = quadro inteiro
    ativa: Mapped[bool] = mapped_column(Boolean, default=True)
    atualizada_em: Mapped[datetime] = mapped_column(DataHoraUTC)


class CatalogoEntradaRow(Base):
    __tablename__ = "catalogo_entradas"

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    zona_id: Mapped[str] = mapped_column(String(64), index=True)
    epi_id: Mapped[str] = mapped_column(String(64))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)


class PoliticaRow(Base):
    """Uma linha por VERSAO da politica; a vigente de uma zona e a de maior `pk` dela."""

    __tablename__ = "politicas"
    __table_args__ = (UniqueConstraint("politica_id", "versao"),)

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    politica_id: Mapped[str] = mapped_column(String(100), index=True)
    versao: Mapped[int] = mapped_column(Integer)
    zona_id: Mapped[str] = mapped_column(String(64), index=True)
    zona: Mapped[dict] = mapped_column(JSON)  # retrato da zona nesta versao (camera, resolucao, poligono)
    equipamentos: Mapped[list] = mapped_column(JSON)  # [{"epi_id":..,"tempo_tolerancia_segundos":..}]
    tempo_tolerancia_segundos: Mapped[int] = mapped_column(Integer)
    criada_em: Mapped[datetime] = mapped_column(DataHoraUTC)


class TurnoRow(Base):
    __tablename__ = "turnos"

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    zona_id: Mapped[str] = mapped_column(String(64), index=True)
    inicio: Mapped[str] = mapped_column(String(5))
    fim: Mapped[str] = mapped_column(String(5))


class ArtefatoPublicadoRow(Base):
    """Ultimo artefato enviado a cada destino (ZONES por camera, RULES, PPE_CATALOG, ROUTING).
    Evita reenviar o mesmo conteudo e mostra na tela o que cada squad recebeu."""

    __tablename__ = "artefatos_publicados"

    artifact_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    kind: Mapped[str] = mapped_column(String(32), index=True)
    destino: Mapped[str] = mapped_column(String(8))
    artifact_version: Mapped[str] = mapped_column(String(100))
    hash_sha256: Mapped[str] = mapped_column(String(64))
    publicado_em: Mapped[datetime] = mapped_column(DataHoraUTC)
    descritor: Mapped[dict] = mapped_column(JSON)
    conteudo: Mapped[dict] = mapped_column(JSON)


class ArtefatoVersaoRow(Base):
    """Historico imutavel: cada versao publicada, com o conteudo exato que o registro serve.
    Quem fixou uma versao antiga (ou leu um anuncio antigo) continua conseguindo baixa-la."""

    __tablename__ = "artefatos_versoes"

    artifact_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    numero_versao: Mapped[int] = mapped_column(Integer, primary_key=True)
    artifact_version: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(32))
    hash_sha256: Mapped[str] = mapped_column(String(64))  # dos bytes servidos (o do descritor)
    publicado_em: Mapped[datetime] = mapped_column(DataHoraUTC)
    descritor: Mapped[dict] = mapped_column(JSON)
    conteudo: Mapped[dict] = mapped_column(JSON)


class RotaAlertaRow(Base):
    """Rota de alerta do A5 (artefato ROUTING): severidade, destinatarios e canais. Uma linha so
    (`status` = "ROTA"); o S3 aceita uma rota por tipo de evento."""

    __tablename__ = "rotas_alerta"

    status: Mapped[str] = mapped_column(String(16), primary_key=True)
    severidade: Mapped[str] = mapped_column(String(8))
    destinatarios: Mapped[list] = mapped_column(JSON)
    canais: Mapped[list] = mapped_column(JSON)
    atualizada_em: Mapped[datetime | None] = mapped_column(DataHoraUTC, nullable=True)
    atualizada_por: Mapped[str | None] = mapped_column(String(64), nullable=True)


class AjusteRow(Base):
    """Ajustes simples chave/valor do A5 (ex.: `incluir_duvida` da rota de alerta)."""

    __tablename__ = "ajustes"

    chave: Mapped[str] = mapped_column(String(64), primary_key=True)
    valor: Mapped[dict] = mapped_column(JSON)


class CameraP6Row(Base):
    """Cameras que o P6 ja anunciou no Kafka (ods.session.started / ods.p4.frame). Guardadas porque o broker apaga
    as mensagens antigas (retencao): sem isso, a camera some da lista quando o A5 reinicia fora de uma sessao."""

    __tablename__ = "cameras_p6"

    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    nome: Mapped[str] = mapped_column(String(200))
    largura: Mapped[int] = mapped_column(Integer)
    altura: Mapped[int] = mapped_column(Integer)
    resolucao_conhecida: Mapped[bool] = mapped_column(Boolean, default=False)
    visto_em: Mapped[datetime] = mapped_column(DataHoraUTC)
