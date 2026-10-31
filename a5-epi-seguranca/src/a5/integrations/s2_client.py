"""
Cliente de saida para o S2 (Eventos e regras - squad VER-6).

A5 -> S2: `ods.s2.rules.command` (substitui o conjunto de regras da aplicacao) e o anuncio do
artefato RULES. Reply do S2: {status, applied_rule_ids} ou erro INVALID_RULE, UNKNOWN_EVENT_TYPE,
UNKNOWN_ZONE. O S2 nao envia mais nada ao A5 (os eventos chegam ao A5 so pelo alerta do S3).

>>> MOCK: aceita tudo e guarda o comando em memoria. <<<
"""
from abc import ABC, abstractmethod

from src.a5.integrations._unicos import unico

from src.a5.integrations.contracts.artefatos import ConteudoRegras, DescritorArtefato, ReplyRegras
from src.a5.integrations.contracts.envelope import EnvelopeODS, comando


class S2Client(ABC):
    @abstractmethod
    def enviar_regras(self, descritor: DescritorArtefato, conteudo: ConteudoRegras) -> ReplyRegras:
        """Envia o conjunto completo de regras; devolve a reply do S2."""


class S2ClientMock(S2Client):
    def __init__(self):
        self.comandos: list[EnvelopeODS] = []
        self.descritores: list[DescritorArtefato] = []

    def enviar_regras(self, descritor: DescritorArtefato, conteudo: ConteudoRegras) -> ReplyRegras:
        self.descritores.append(descritor)
        self.comandos.append(comando("ods.s2.rules.command", "S2", conteudo.model_dump(mode="json")))
        return ReplyRegras(status="OK", applied_rule_ids=[r.rule_id for r in conteudo.rules])


_client_singleton = S2ClientMock()


def get_s2_client() -> S2Client:
    from src.a5.integrations.bus import get_bus, usa_kafka

    if usa_kafka("s2"):
        from src.a5.integrations.kafka_clients import S2ClientKafka

        return unico("s2", lambda: S2ClientKafka(get_bus()))
    return _client_singleton
