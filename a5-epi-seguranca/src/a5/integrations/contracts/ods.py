"""
Payloads das mensagens da arquitetura 6c que o A5 consome ou envia, com os nomes de
campo e enums do documento (secoes 6 e 7). Nada aqui e inventado pelo A5; onde o A5
precisa de algo que o 6c nao traz, isso e resolvido na camada de dominio, nao aqui.
"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# ---- S3 -> A5: ods.s3.alert ----------------------------------------------------------

SeveridadeS3 = Literal["HIGH", "MEDIUM", "LOW"]
EstadoAlertaS3 = Literal["CREATED", "ACKNOWLEDGED", "MUTED", "CLOSED"]


class CaixaAlerta(BaseModel):
    label: str
    x: float
    y: float
    width: float
    height: float


class ContextoAlerta(BaseModel):
    """Dados repassados "de baixo" pela cadeia (I1 -> I9 -> S2 -> S3): o S3 so os anexa ao alerta,
    o A5 nao os calcula. >>> O nome e a forma do campo (`context`) ainda nao estao no 6c. <<<
    Mockado no fixture ate o S3 definir o campo."""
    zone_id: str
    entity_id: str | None = None
    equipment_item: str
    duration_ms: int | None = None
    boxes: list[CaixaAlerta] = Field(default_factory=list)  # normalizadas [0,1] pela camera


class AlertaS3Payload(BaseModel):
    alert_id: str
    event_id: str | None = None  # ausente em alertas de negocio
    title: str
    message: str
    severity: SeveridadeS3
    recipients: list[str]  # user:<id>, group:<id> ou role:<id>
    channels: list[Literal["SOUND", "SCREEN", "PUSH"]]
    clip_id: str | None = None
    state: EstadoAlertaS3
    created_at: datetime
    acknowledged_by: str | None = None
    acknowledged_at: datetime | None = None
    muted_until: datetime | None = None
    closed_by: str | None = None
    closed_at: datetime | None = None
    context: ContextoAlerta | None = None  # extensao pedida ao S3 (ver ContextoAlerta)


# ---- S2 -> S3: ods.s2.event (o A5 NAO recebe este evento; so o S3 o consome) ----------
# Aqui so para o mock do S3 poder calcular a severidade com o ROUTING que o A5 publicou.

class EventoS2(BaseModel):
    event_id: str
    event_type: str = "PPE_NON_COMPLIANT"
    rule_id: str | None = None
    status: Literal["CONFIRMED", "UNCERTAIN"]
    phase: Literal["STARTED", "UPDATED", "ENDED"] = "STARTED"
    confidence: float = 0.9
    entity_id: str | None = None
    zone_id: str | None = None
    equipment_item: str | None = None
    started_at: datetime | None = None
    duration_ms: int = 0
    source_ids: list[str] = Field(default_factory=list)


# ---- A5 -> S3: ods.s3.alert_action.command / reply ----------------------------------

AcaoS3 = Literal["ACKNOWLEDGE", "MUTE", "CLOSE"]


class AcaoAlertaS3(BaseModel):
    alert_id: str
    action: AcaoS3
    actor: str  # user:<id>
    mute_until: datetime | None = None  # obrigatorio em MUTE
    reason: str | None = None


class ErroReply(BaseModel):
    code: str  # ALERT_NOT_FOUND, INVALID_TRANSITION
    message: str


class ReplyAcaoS3(BaseModel):
    status: Literal["OK", "ERROR"]
    alert_id: str | None = None
    state: EstadoAlertaS3 | None = None
    error: ErroReply | None = None


# ---- S4 -> A5: ods.s4.clip ------------------------------------------------------------

class PontoInteresseS4(BaseModel):
    at: datetime
    label: str


class ClipeS4(BaseModel):
    clip_id: str
    event_id: str | None = None
    media_type: Literal["CLIP", "SNAPSHOT"] = "CLIP"
    media_uri: str  # referencia (s4://...), nunca a midia embutida
    start_at: datetime
    end_at: datetime
    points_of_interest: list[PontoInteresseS4] = Field(default_factory=list)
    hash_sha256: str
    expires_at: datetime | None = None
