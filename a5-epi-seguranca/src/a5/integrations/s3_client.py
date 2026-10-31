"""
Cliente para o S3 (Alertas e notificacoes - Camada 3, tambem entregue pelo VER-3).

Contrato 6c:
  - S3 -> A5  `ods.s3.alert` (alert_id, event_id, title, message, severity HIGH/MEDIUM/LOW,
    recipients, channels, clip_id, state CREATED/ACKNOWLEDGED/MUTED/CLOSED, ...). Nao traz
    zona, pessoa, EPI, caixas nem duracao: isso vem de `ods.s2.event` por `event_id`.
  - A5 -> S3  `ods.s3.alert_action.command` (ACKNOWLEDGE, MUTE com mute_until, CLOSE),
    com reply OK/ERROR (ALERT_NOT_FOUND, INVALID_TRANSITION), idempotente por message_id.
  - A5 -> S3  `ods.s3.alerts.query` (de/ate, state, severity, limit <= 500) -> reply com
    `alerts` e `next_from_at`: e DAQUI que vem o historico de alertas do A5.
  - A5 -> S3  artefato ROUTING (como o S3 cria alertas a partir dos eventos): o A5 DEFINE a
    severidade, os destinatarios e os canais; o S3 CALCULA a severidade de cada alerta aplicando
    a rota ao `ods.s2.event` (evento consolidado) que recebe do S2.

>>> MOCK: fixture JSON no formato 6c + maquina de estados em memoria. <<<
"""
import json
import uuid
from abc import ABC, abstractmethod

from src.a5.integrations._unicos import unico
from datetime import datetime, timezone
from pathlib import Path

from src.a5.integrations.contracts.envelope import EnvelopeODS, comando
from src.a5.integrations.contracts.ods import (
    AcaoAlertaS3,
    AlertaS3Payload,
    ContextoAlerta,
    ErroReply,
    EventoS2,
    ReplyAcaoS3,
)

FIXTURES = Path(__file__).resolve().parent.parent / "mocks" / "fixtures" / "s3_alertas.json"

# Transicoes validas por acao (contrato do S3 de 30/10: estado atual -> permitido)
_PERMITIDAS = {
    "ACKNOWLEDGE": {"CREATED"},
    "MUTE": {"CREATED", "ACKNOWLEDGED"},
    "CLOSE": {"CREATED", "ACKNOWLEDGED", "MUTED"},
}


class S3Client(ABC):
    @abstractmethod
    def listar_alertas(self) -> list[AlertaS3Payload]:
        """Alertas como o S3 os publica (todos os estados)."""

    @abstractmethod
    def consultar_pagina(
        self,
        de: datetime | None = None,
        ate: datetime | None = None,
        estado: str | None = None,
        severidade: str | None = None,
        limite: int = 100,
    ) -> tuple[list[AlertaS3Payload], datetime | None]:
        """ods.s3.alerts.query, uma pagina: `de` inclusivo, `ate` exclusivo (sobre created_at), limite 1..500,
        ordem created_at e depois alert_id. Devolve (alertas, next_from_at); next_from_at so existe quando
        ha proxima pagina (repetir a consulta com de = next_from_at)."""

    def consultar_alertas(
        self,
        de: datetime | None = None,
        ate: datetime | None = None,
        estado: str | None = None,
        severidade: str | None = None,
        limite: int = 500,
    ) -> list[AlertaS3Payload]:
        """Segue o `next_from_at` ate juntar `limite` alertas (ou acabar o historico)."""
        todos: list[AlertaS3Payload] = []
        inicio = de
        while len(todos) < limite:
            pagina, proximo = self.consultar_pagina(inicio, ate, estado, severidade, min(500, limite - len(todos)))
            todos += pagina
            if proximo is None or (inicio is not None and proximo <= inicio):
                break
            inicio = proximo
        return todos

    @abstractmethod
    def enviar_acao(self, acao: AcaoAlertaS3) -> ReplyAcaoS3:
        """ods.s3.alert_action.command; devolve a reply (OK ou ERROR)."""

    @abstractmethod
    def publicar_routing(self, descritor: dict, conteudo: dict) -> bool:
        """Anuncia o artefato ROUTING (ods.artifact.published)."""


class _Seguro(dict):
    def __missing__(self, chave):  # campo ausente no evento fica como esta no modelo
        return "{" + chave + "}"


def _rota_para(rotas: list[dict], evento: EventoS2) -> dict | None:
    """Rota do ROUTING para o evento. Casa por event_type e min_status: CONFIRMED so recebe eventos
    confirmados; UNCERTAIN recebe tambem os confirmados quando nao ha rota CONFIRMED. A rota cujo
    min_status e igual ao status do evento tem preferencia."""
    candidatas = [
        r for r in rotas
        if r["event_type"] == evento.event_type and (r["min_status"] == "UNCERTAIN" or evento.status == "CONFIRMED")
    ]
    exata = [r for r in candidatas if r["min_status"] == evento.status]
    return (exata or candidatas or [None])[0]


class S3ClientMock(S3Client):
    def __init__(self, fixture_path: Path = FIXTURES):
        self._fixture_path = fixture_path
        self.reiniciar()

    def reiniciar(self) -> None:
        """Volta ao estado inicial do fixture (usado pelos testes)."""
        dados = json.loads(self._fixture_path.read_text(encoding="utf-8"))
        self._alertas = {a["alert_id"]: AlertaS3Payload(**a) for a in dados}
        self.comandos_enviados: list[EnvelopeODS] = []
        self.routing_publicado: tuple[dict, dict] | None = None

    def listar_alertas(self) -> list[AlertaS3Payload]:
        return [a.model_copy(deep=True) for a in self._alertas.values()]

    def consultar_pagina(self, de=None, ate=None, estado=None, severidade=None, limite=100):
        limite = max(1, min(limite, 500))
        alertas = [
            a for a in self._alertas.values()
            if (de is None or a.created_at >= de)
            and (ate is None or a.created_at < ate)
            and (estado is None or a.state == estado)
            and (severidade is None or a.severity == severidade)
        ]
        alertas.sort(key=lambda a: (a.created_at, a.alert_id))
        pagina = alertas[:limite]
        proximo = None
        if len(alertas) > limite:
            # a pagina termina antes do milissegundo do next_from_at, para nao repetir alertas
            candidato = alertas[limite].created_at
            while pagina and pagina[-1].created_at >= candidato:
                pagina.pop()
            proximo = candidato
        return [a.model_copy(deep=True) for a in pagina], proximo

    def enviar_acao(self, acao: AcaoAlertaS3) -> ReplyAcaoS3:
        self.comandos_enviados.append(
            comando("ods.s3.alert_action.command", "S3", acao.model_dump(mode="json", exclude_none=True))
        )
        alerta = self._alertas.get(acao.alert_id)
        if alerta is None:
            return ReplyAcaoS3(
                status="ERROR", error=ErroReply(code="ALERT_NOT_FOUND", message="Alerta inexistente.")
            )
        if alerta.state not in _PERMITIDAS[acao.action]:
            return ReplyAcaoS3(
                status="ERROR",
                alert_id=acao.alert_id,
                error=ErroReply(
                    code="INVALID_TRANSITION",
                    message=f"{acao.action} nao e permitido em {alerta.state}.",
                ),
            )
        agora = datetime.now(timezone.utc)
        if acao.action == "ACKNOWLEDGE":
            alerta.state, alerta.acknowledged_by, alerta.acknowledged_at = "ACKNOWLEDGED", acao.actor, agora
        elif acao.action == "MUTE":
            if acao.mute_until is None:
                return ReplyAcaoS3(
                    status="ERROR",
                    alert_id=acao.alert_id,
                    error=ErroReply(code="INVALID_TRANSITION", message="MUTE exige mute_until."),
                )
            alerta.state, alerta.muted_until = "MUTED", acao.mute_until
        else:
            alerta.state, alerta.closed_by, alerta.closed_at = "CLOSED", acao.actor, agora
        return ReplyAcaoS3(status="OK", alert_id=acao.alert_id, state=alerta.state)

    def publicar_routing(self, descritor: dict, conteudo: dict) -> bool:
        self.routing_publicado = (descritor, conteudo)
        return True

    def receber_evento(self, evento: EventoS2) -> AlertaS3Payload | None:
        """S2 -> S3 (`ods.s2.event`): CALCULA a severidade pela rota que o A5 publicou e cria o
        alerta. So a fase STARTED cria alerta (UPDATED e ENDED nao); o mesmo event_id nao cria dois.
        Sem ROUTING publicado ou sem rota para o evento, o S3 nao cria alerta (devolve None)."""
        if evento.phase != "STARTED":
            return None
        for a in self._alertas.values():
            if a.event_id == evento.event_id:
                return a.model_copy(deep=True)
        if self.routing_publicado is None:
            return None
        rota = _rota_para(self.routing_publicado[1]["routes"], evento)
        if rota is None:
            return None
        campos = _Seguro(
            equipment_item=evento.equipment_item or "", zone_id=evento.zone_id or "",
            duration_s=evento.duration_ms // 1000,
        )
        alerta = AlertaS3Payload(
            alert_id=str(uuid.uuid4()),
            event_id=evento.event_id,
            title=rota["title"].format_map(campos),
            message=rota["message"].format_map(campos),
            severity=rota["severity"],
            recipients=list(rota["recipients"]),
            channels=list(rota["channels"]),
            clip_id=str(uuid.uuid4()) if rota.get("capture") else None,
            state="CREATED",
            created_at=datetime.now(timezone.utc),
            context=ContextoAlerta(
                zone_id=evento.zone_id or "", entity_id=evento.entity_id,
                equipment_item=evento.equipment_item or "", duration_ms=evento.duration_ms,
            ),
        )
        self._alertas[alerta.alert_id] = alerta
        return alerta.model_copy(deep=True)


_client_singleton = S3ClientMock()  # um so, para que todas as telas vejam o mesmo estado


def get_s3_client() -> S3Client:
    from src.a5.integrations.bus import get_bus, usa_kafka

    if usa_kafka("s3"):
        from src.a5.integrations.kafka_clients import S3ClientKafka

        return unico("s3", lambda: S3ClientKafka(get_bus()))
    return _client_singleton
