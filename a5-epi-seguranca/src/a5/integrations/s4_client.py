"""
Cliente para o S4 (Evidencia de midia - Camada 3, MOD-2).

Contrato 6c: `ods.s4.clip` (clip_id, event_id, media_type CLIP/SNAPSHOT, media_uri,
start_at, end_at, points_of_interest[{at, label}], hash_sha256, expires_at). A midia vai
por referencia (`media_uri`, ex.: s4://clips/...), recuperada pelo acesso controlado do S4.
O S4 grava sozinho todo `ods.s2.event` CONFIRMED/UNCERTAIN em STARTED; o alerta aponta o
clipe por `clip_id`.

>>> MOCK: monta o descritor a partir do clip_id e converte s4:// numa URL de
demonstracao (o 6c nao define como o front reproduz uma `media_uri`). <<<
"""
from abc import ABC, abstractmethod

from src.a5.integrations._unicos import unico
from datetime import datetime, timedelta, timezone

from src.a5.integrations.contracts.ods import ClipeS4, PontoInteresseS4


class S4Client(ABC):
    @abstractmethod
    def obter_clipe(self, clip_id: str) -> ClipeS4 | None:
        ...

    @abstractmethod
    def url_de_reproducao(self, media_uri: str, clip_id: str | None = None) -> str:
        """Endereco que o front usa no <video> para o clipe (media_uri e clip_id do descritor)."""

    def clipe_do_evento(self, event_id: str) -> ClipeS4 | None:
        """Clipe gravado para um evento do S2 (o S4 grava cada ods.s2.event com o mesmo event_id). Reserva para
        quando o alerta do S3 ainda nao trouxe o clip_id."""
        return None

    def clipe_do_alerta(self, clip_id: str | None, event_id: str | None) -> ClipeS4 | None:
        """Pelo clip_id do alerta; sem ele (ou se o S4 nao achar esse clip_id), pelo event_id."""
        clipe = self.obter_clipe(clip_id) if clip_id else None
        return clipe or (self.clipe_do_evento(event_id) if event_id else None)


class S4ClientMock(S4Client):
    INICIO = datetime(2026, 9, 23, 10, 14, 55, tzinfo=timezone.utc)

    def obter_clipe(self, clip_id: str) -> ClipeS4 | None:
        return ClipeS4(
            clip_id=clip_id,
            media_type="CLIP",
            media_uri=f"s4://clips/{clip_id}.mp4",
            start_at=self.INICIO,
            end_at=self.INICIO + timedelta(seconds=6),
            points_of_interest=[PontoInteresseS4(at=self.INICIO + timedelta(seconds=3), label="inicio do evento")],
            hash_sha256="0" * 64,
            expires_at=self.INICIO + timedelta(days=30),
        )

    def url_de_reproducao(self, media_uri: str, clip_id: str | None = None) -> str:
        return media_uri.replace("s4://", "https://s4.mock.local/", 1)


def get_s4_client() -> S4Client:
    from src.a5.integrations.bus import get_bus, usa_kafka

    if usa_kafka("s4"):
        from src.a5.integrations.kafka_clients import S4ClientKafka

        return unico("s4", lambda: S4ClientKafka(get_bus()))
    return S4ClientMock()
