"""
Clientes reais (pelo barramento) de S1, S2, I9, S3 e S4. Usados com A5_BUS=kafka; sem isso valem os mocks.

Quem manda o que (6c e contrato do S3 de 30/10):
  A5 -> todos   ods.artifact.published (ZONES, RULES, PPE_CATALOG, ROUTING), descritor como payload
  A5 -> S2      ods.s2.rules.command            <- ods.s2.rules.reply
  A5 -> S3      ods.s3.alert_action.command     <- ods.s3.alert_action.reply
  A5 -> S3      ods.s3.alerts.query             <- ods.s3.alerts.reply (paginado por next_from_at)
  S3 -> A5      ods.s3.alert                    (criacao e cada mudanca de estado; atualiza por alert_id)
  A5 -> S4      ods.s4.clip.query               <- ods.s4.clip.query.reply (A5_S4_CLIP_REPLY_SCHEMA);  S4 -> A5  ods.s4.clip

O conteudo dos artefatos nao viaja no anuncio: o consumidor le pela `uri` do descritor. Como nao existe o registro
de B5, o A5 serve o conteudo em GET /registro/<artifact_id>/<n> (defina A5_REGISTRY_BASE_URL com o endereco publico).
"""
import logging
import threading
from datetime import datetime

from pydantic import ValidationError

from src.a5.config import settings
from src.a5.integrations.bus import Barramento, ErroDoBarramento
from src.a5.integrations.contracts.artefatos import (
    ConteudoPpeCatalog,
    ConteudoRegras,
    ConteudoZones,
    DescritorArtefato,
    ReplyRegras,
)
from src.a5.integrations.contracts.envelope import comando, consulta, evento_servico
from src.a5.integrations.contracts.ods import AcaoAlertaS3, AlertaS3Payload, ClipeS4, ErroReply, ReplyAcaoS3
from src.a5.integrations.i9_client import I9Client
from src.a5.integrations.s1_client import S1Client
from src.a5.integrations.s2_client import S2Client
from src.a5.integrations.s3_client import S3Client
from src.a5.integrations.s4_client import S4Client, S4ClientMock

log = logging.getLogger("a5.kafka")


def anunciar(bus: Barramento, descritor: DescritorArtefato) -> None:
    """ods.artifact.published: o dono anuncia a versao; quem usa recarrega pela uri."""
    bus.publicar(evento_servico("ods.artifact.published", descritor.model_dump(mode="json")))


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z") if dt else None


class S1ClientKafka(S1Client):
    def __init__(self, bus: Barramento):
        self._bus = bus

    def publicar_zonas(self, descritor: DescritorArtefato, conteudo: ConteudoZones) -> bool:
        anunciar(self._bus, descritor)
        return True


class I9ClientKafka(I9Client):
    def __init__(self, bus: Barramento):
        self._bus = bus

    def publicar_catalogo(self, descritor: DescritorArtefato, conteudo: ConteudoPpeCatalog) -> bool:
        anunciar(self._bus, descritor)
        return True


class S2ClientKafka(S2Client):
    def __init__(self, bus: Barramento):
        self._bus = bus

    def enviar_regras(self, descritor: DescritorArtefato, conteudo: ConteudoRegras) -> ReplyRegras:
        reply = self._bus.requisitar(
            comando("ods.s2.rules.command", "S2", conteudo.model_dump(mode="json")), "ods.s2.rules.reply",
        )["payload"]
        erro = reply.get("error") or {}
        resposta = ReplyRegras(
            status=reply.get("status", "ERROR"), applied_rule_ids=list(reply.get("applied_rule_ids", [])),
            error_code=erro.get("code") if isinstance(erro, dict) else None,
        )
        if resposta.status == "OK":
            anunciar(self._bus, descritor)  # o S2 ja aplicou: agora a versao e anunciada
        return resposta


class S3ClientKafka(S3Client):
    """Alertas e historico vem do S3; o A5 so manda acoes, consultas e o ROUTING."""

    def __init__(self, bus: Barramento):
        self._bus = bus
        self._alertas: dict[str, AlertaS3Payload] = {}
        self._sequencia: dict[str, int] = {}
        self._trava = threading.Lock()
        self._hidratado = False
        bus.assinar("ods.s3.alert", self._ao_receber_alerta)

    # ---- S3 -> A5: ods.s3.alert ----
    def _ao_receber_alerta(self, env: dict) -> None:
        """Atualiza pelo alert_id (ACK, MUTE, CLOSE e clip_id chegam como nova publicacao do mesmo alerta)."""
        try:
            alerta = AlertaS3Payload(**env["payload"])
        except ValidationError as exc:
            log.warning("ods.s3.alert descartado: payload fora do contrato (%s)", exc.errors()[0]["loc"])
            return
        seq = env.get("sequence")
        with self._trava:
            if seq is not None and seq < self._sequencia.get(alerta.alert_id, -1):
                return  # chegou fora de ordem: ja temos algo mais novo
            if seq is not None:
                self._sequencia[alerta.alert_id] = seq
            self._alertas[alerta.alert_id] = alerta

    def listar_alertas(self) -> list[AlertaS3Payload]:
        if not self._hidratado:
            for estado in ("CREATED", "ACKNOWLEDGED", "MUTED"):  # os que ainda nao foram encerrados
                for a in self.consultar_alertas(estado=estado, limite=500):
                    with self._trava:
                        self._alertas.setdefault(a.alert_id, a)
            self._hidratado = True
        with self._trava:
            return [a.model_copy(deep=True) for a in self._alertas.values()]

    # ---- A5 -> S3: ods.s3.alerts.query ----
    def consultar_pagina(self, de=None, ate=None, estado=None, severidade=None, limite=100):
        filtros = {"from_at": _iso(de), "to_at": _iso(ate), "state": estado, "severity": severidade,
                   "limit": max(1, min(limite, 500))}
        reply = self._bus.requisitar(
            consulta("ods.s3.alerts.query", "S3", {k: v for k, v in filtros.items() if v is not None}),
            "ods.s3.alerts.reply",
        )["payload"]
        if reply.get("status") != "OK":
            erro = reply.get("error") or {}
            raise ErroDoBarramento(f"S3 recusou a consulta: {erro.get('code', 'ERROR')}")
        alertas = [AlertaS3Payload(**a) for a in reply.get("alerts", [])]
        proximo = reply.get("next_from_at")
        return alertas, (datetime.fromisoformat(proximo.replace("Z", "+00:00")) if proximo else None)

    # ---- A5 -> S3: ods.s3.alert_action.command ----
    def enviar_acao(self, acao: AcaoAlertaS3) -> ReplyAcaoS3:
        payload = acao.model_dump(mode="json", exclude_none=True)
        if acao.mute_until is not None:
            payload["mute_until"] = _iso(acao.mute_until)
        reply = self._bus.requisitar(
            comando("ods.s3.alert_action.command", "S3", payload), "ods.s3.alert_action.reply",
            chave=acao.alert_id,  # o S3 usa alert_id como chave de particao
        )["payload"]
        erro = reply.get("error")
        return ReplyAcaoS3(
            status=reply.get("status", "ERROR"), alert_id=reply.get("alert_id"), state=reply.get("state"),
            error=ErroReply(code=erro.get("code", "ERROR"), message=erro.get("message", "")) if isinstance(erro, dict) else None,
        )

    # ---- A5 -> S3: artefato ROUTING ----
    def publicar_routing(self, descritor: dict, conteudo: dict) -> bool:
        anunciar(self._bus, DescritorArtefato(**descritor))
        return True


class S4ClientKafka(S4Client):
    """Descritores de clipe: do cache de `ods.s4.clip` ou, se ainda nao chegou, por `ods.s4.clip.query`."""

    def __init__(self, bus: Barramento):
        self._bus = bus
        self._clipes: dict[str, ClipeS4] = {}
        self._trava = threading.Lock()
        bus.assinar("ods.s4.clip", self._ao_receber_clipe)

    def _ao_receber_clipe(self, env: dict) -> None:
        try:
            clipe = ClipeS4(**env["payload"])
        except ValidationError as exc:
            log.warning("ods.s4.clip descartado: payload fora do contrato (%s)", exc.errors()[0]["loc"])
            return
        with self._trava:
            self._clipes[clipe.clip_id] = clipe

    def obter_clipe(self, clip_id: str) -> ClipeS4 | None:
        with self._trava:
            if clip_id in self._clipes:
                return self._clipes[clip_id]
        try:
            reply = self._bus.requisitar(
                consulta("ods.s4.clip.query", "S4", {"clip_id": clip_id}), settings.s4_clip_reply_schema,
            )["payload"]
        except ErroDoBarramento as exc:  # sem evidencia nao derruba a tela de historico
            log.warning("clipe %s indisponivel: %s", clip_id, exc)
            return None
        clipes = reply.get("clips", []) if reply.get("status") == "OK" else []
        if not clipes:
            return None  # nao existe ou ja expirou
        clipe = ClipeS4(**clipes[0])
        with self._trava:
            self._clipes[clip_id] = clipe
        return clipe

    def url_de_reproducao(self, media_uri: str) -> str:
        if settings.s4_playback_base:
            return media_uri.replace("s4://", settings.s4_playback_base.rstrip("/") + "/", 1)
        return S4ClientMock().url_de_reproducao(media_uri)
