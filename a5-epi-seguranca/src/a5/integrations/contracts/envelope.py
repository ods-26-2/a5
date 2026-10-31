"""
Envelope comum das mensagens da arquitetura 6c (secao 3 do documento).

Seis campos fixos (message_type, message_id, schema, schema_version, producer,
published_at) + campos de contexto conforme o perfil. Comandos tem `target` e sempre
recebem reply; sao idempotentes pelo `message_id`. Eventos de sinal (I9, S2, S3...)
trazem source_id/session_id/captured_at/sequence/artifact_version.
"""
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


def _agora() -> datetime:
    return datetime.now(timezone.utc)


class EnvelopeODS(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    message_type: Literal["event", "command", "query", "reply"]
    message_id: str = Field(default_factory=lambda: str(uuid4()))
    schema_name: str = Field(alias="schema")  # ex.: "ods.s3.alert_action.command"
    schema_version: str = "1.0"
    producer: str  # ex.: "A5"
    target: str | None = None  # so em command e query
    correlation_id: str | None = None
    published_at: datetime = Field(default_factory=_agora)
    captured_at: datetime | None = None
    source_id: str | None = None
    session_id: str | None = None
    sequence: int | None = None
    artifact_version: str | None = None
    payload: dict[str, Any]


def comando(schema: str, target: str, payload: dict[str, Any]) -> EnvelopeODS:
    """Comando do A5 (producer A5) para `target`, no envelope 6c."""
    return EnvelopeODS(
        message_type="command", schema=schema, producer="A5", target=target, payload=payload
    )


def consulta(schema: str, target: str, payload: dict[str, Any]) -> EnvelopeODS:
    """Consulta do A5 (message_type query, perfil CMD) para `target`; recebe uma reply."""
    return EnvelopeODS(message_type="query", schema=schema, producer="A5", target=target, payload=payload)


def evento_servico(schema: str, payload: dict[str, Any], correlation_id: str | None = None) -> EnvelopeODS:
    """Evento do A5 no perfil EV-SERVICO sem campos de sinal (ex.: `ods.artifact.published`)."""
    return EnvelopeODS(message_type="event", schema=schema, producer="A5", correlation_id=correlation_id, payload=payload)
