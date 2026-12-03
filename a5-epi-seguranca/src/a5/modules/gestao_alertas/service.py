"""
Modulo Gestao de Alertas.

Tudo aqui vem do S3 (alertas e historico) ou vai para o S3 (acoes do operador). O A5 nao
guarda alertas nem historico proprio.

RF4  - Alertas de violacao roteados por S3 (ods.s3.alert).
RF5  - Reconhecimento (ACKNOWLEDGE); o S3 registra acknowledged_by/acknowledged_at.
RF6  - Desligamento manual por profissional competente = CLOSE; o S3 registra closed_by/closed_at.
RF10 - Relatorios analiticos de violacoes, calculados sobre o historico do S3.
RF11 - Historico com filtros: periodo, estado e severidade vao na ods.s3.alerts.query; zona e
       usuario sao filtrados aqui, sobre o que o S3 devolveu.
"""
import re
from datetime import datetime, timedelta, timezone

from src.a5.auth.permissions import Papel, usuario_pode_desligar_alarme
from src.a5.config import settings
from src.a5.db.session import sessao
from src.a5.db.tables import AjusteRow
from src.a5.integrations.contracts.ods import AcaoAlertaS3, AlertaS3Payload
from src.a5.integrations.s3_client import S3Client, get_s3_client
from src.a5.integrations.s4_client import S4Client, get_s4_client
from src.a5.modules.gestao_alertas.models import (
    AlertaA5,
    AlertaHistorico,
    Deteccao,
    RegistroDesligamento,
)

# O ods.s3.alert (contrato do S3 de 30/10) NAO traz zona, EPI nem duracao. Como o A5 escreve o texto
# da rota (routing.MODELO), ele le esses campos de volta da mensagem. Provisorio: o certo e o S3
# repassar os campos do evento (ou o A5 consumir o ods.s2.event).
_MENSAGEM = re.compile(r"^Pessoa sem (?P<epi>.+) em (?P<zona>.+) há (?P<seg>\d+) s$")


def _contexto_da_mensagem(mensagem: str) -> tuple[str, str, int | None]:
    m = _MENSAGEM.match(mensagem)
    return (m["zona"], m["epi"], int(m["seg"]) * 1000) if m else ("", "", None)


_MOTIVO = "motivo_encerramento:"  # chave em `ajustes` (motivo do CLOSE, por alerta)
_SEVERIDADE = {"HIGH": "alta", "MEDIUM": "media", "LOW": "baixa"}
_SEVERIDADE_S3 = {v: k for k, v in _SEVERIDADE.items()}


def _utc(dt: datetime | None) -> datetime | None:
    """Datas sem fuso (vindas da query string) sao tratadas como UTC."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class AcaoRecusada(Exception):
    """O S3 respondeu ERROR ao comando (ALERT_NOT_FOUND, INVALID_TRANSITION, UNAUTHORIZED_ACTOR, INVALID_PAYLOAD)."""

    def __init__(self, codigo: str, mensagem: str):
        super().__init__(mensagem)
        self.codigo = codigo


class GestaoAlertasService:
    def __init__(
        self,
        s3_client: S3Client | None = None,
        s4_client: S4Client | None = None,
    ):
        self._s3 = s3_client or get_s3_client()
        self._s4 = s4_client or get_s4_client()

    # ---- S3: alertas (a unica entrada de dados de violacao do A5) ---------------------

    @staticmethod
    def _montar(alerta: AlertaS3Payload) -> AlertaA5:
        c = alerta.context  # extensao pedida ao S3 (nao esta no contrato de 30/10): zona, pessoa, EPI, duracao, caixas
        zona, epi, duracao = (c.zone_id, c.equipment_item, c.duration_ms) if c else _contexto_da_mensagem(alerta.message)
        return AlertaA5(
            alerta_id=alerta.alert_id,
            event_id=alerta.event_id,
            clip_id=alerta.clip_id,
            zona_id=zona,
            pessoa_id=(c.entity_id or "") if c else "",
            epi=epi,
            severidade=_SEVERIDADE[alerta.severity],
            titulo=alerta.title,
            mensagem=alerta.message,
            criado_em=alerta.created_at,
            estado=alerta.state,
            reconhecido=alerta.acknowledged_by is not None,
            silenciado=alerta.state == "MUTED",
            silenciado_ate=alerta.muted_until,
            destinatarios=list(alerta.recipients),
            canais=list(alerta.channels),
            duracao_ms=duracao,
            deteccoes=[Deteccao(**b.model_dump()) for b in c.boxes] if c else [],
        )

    def alertas_ativos(self, zona_id: str | None = None) -> list[AlertaA5]:
        """RF4 - alertas do S3 ainda nao encerrados (CLOSED). So o CLOSE (decisao humana) tira
        o alerta da lista."""
        alertas = [self._montar(a) for a in self._s3.listar_alertas() if a.state != "CLOSED"]
        return [a for a in alertas if not zona_id or a.zona_id == zona_id]

    def _enviar(self, acao: AcaoAlertaS3) -> None:
        reply = self._s3.enviar_acao(acao)
        if reply.status != "OK":
            erro = reply.error
            raise AcaoRecusada(erro.code if erro else "ERROR", erro.message if erro else "S3 recusou.")

    def reconhecer(self, alerta_id: str, usuario: str) -> bool:
        """RF5 - ACKNOWLEDGE."""
        self._enviar(AcaoAlertaS3(alert_id=alerta_id, action="ACKNOWLEDGE", actor=f"user:{usuario}"))
        return True

    def silenciar(self, alerta_id: str, usuario: str, minutos: int | None = None) -> bool:
        """MUTE com mute_until (obrigatorio no 6c), distinto do desligamento (RF6)."""
        ate = datetime.now(timezone.utc) + timedelta(minutes=minutos or settings.silencio_padrao_minutos)
        self._enviar(AcaoAlertaS3(alert_id=alerta_id, action="MUTE", actor=f"user:{usuario}", mute_until=ate))
        return True

    def desligar_manualmente(self, alerta_id: str, usuario: str, papel: Papel, motivo: str | None = None):
        """RF6 - restrito a profissional competente (RF9/permissoes). Envia CLOSE ao S3 (o
        6c nao tem "desligar alarme": encerrar o alerta e o equivalente)."""
        if not usuario_pode_desligar_alarme(papel):
            raise PermissionError(f"Papel '{papel}' nao pode desligar o alarme manualmente.")
        self._enviar(AcaoAlertaS3(alert_id=alerta_id, action="CLOSE", actor=f"user:{usuario}", reason=motivo))
        registro = RegistroDesligamento(
            alerta_id=alerta_id, usuario=usuario, registrado_em=datetime.now(timezone.utc), motivo=motivo
        )
        if motivo:
            # O S3 recebe o motivo (reason), mas nao o devolve no alerta: o A5 guarda para o historico.
            with sessao() as s:
                s.merge(AjusteRow(chave=f"{_MOTIVO}{alerta_id}", valor=registro.model_dump(mode="json")))
        return registro

    @staticmethod
    def motivo_do_encerramento(alerta_id: str) -> str | None:
        with sessao() as s:
            r = s.get(AjusteRow, f"{_MOTIVO}{alerta_id}")
            return (r.valor or {}).get("motivo") if r else None

    # ---- historico (S3: ods.s3.alerts.query) ------------------------------------------

    def _historico(self, alerta: AlertaS3Payload) -> AlertaHistorico:
        base = self._montar(alerta)
        clipe = self._s4.obter_clipe(alerta.clip_id) if alerta.clip_id else None
        return AlertaHistorico(
            **base.model_dump(),
            reconhecido_por=alerta.acknowledged_by,
            reconhecido_em=alerta.acknowledged_at,
            encerrado_por=alerta.closed_by,
            encerrado_em=alerta.closed_at,
            evidencia_url=self._s4.url_de_reproducao(clipe.media_uri, clipe.clip_id) if clipe else None,
            motivo_encerramento=self.motivo_do_encerramento(alerta.alert_id) if alerta.closed_by else None,
        )

    def historico(
        self,
        zona_id: str | None = None,
        usuario: str | None = None,
        estado: str | None = None,
        severidade: str | None = None,
        desde: datetime | None = None,
        ate: datetime | None = None,
        limite: int = 500,
    ) -> list[AlertaHistorico]:
        """RF11 - historico de alertas do S3 (todos os estados), mais recentes primeiro.
        `severidade` aceita alta/media/baixa; `usuario` casa com quem reconheceu ou encerrou."""
        alertas = self._s3.consultar_alertas(
            de=_utc(desde), ate=_utc(ate), estado=estado,
            severidade=_SEVERIDADE_S3.get(severidade) if severidade else None, limite=limite,
        )
        alertas.sort(key=lambda a: (a.created_at, a.alert_id), reverse=True)  # o S3 entrega do mais antigo ao mais novo
        itens = [self._historico(a) for a in alertas]
        if zona_id:
            itens = [a for a in itens if a.zona_id == zona_id]
        if usuario:
            quem = {usuario, f"user:{usuario}"}
            itens = [a for a in itens if a.reconhecido_por in quem or a.encerrado_por in quem]
        return itens

    def alertas_da_zona(self, zona_id: str) -> list[AlertaHistorico]:
        return self.historico(zona_id=zona_id)

    def relatorio_por_zona(
        self, zona_id: str, desde: datetime | None = None, ate: datetime | None = None
    ) -> dict:
        """RF10 - relatorio analitico: violacoes por severidade e por tipo de EPI, no periodo."""
        alertas = self.historico(zona_id=zona_id, desde=desde, ate=ate)
        por_severidade: dict[str, int] = {}
        por_epi: dict[str, int] = {}
        for a in alertas:
            por_severidade[a.severidade] = por_severidade.get(a.severidade, 0) + 1
            por_epi[a.epi] = por_epi.get(a.epi, 0) + 1
        return {
            "zona_id": zona_id,
            "total": len(alertas),
            "por_severidade": por_severidade,
            "por_epi": por_epi,
        }
