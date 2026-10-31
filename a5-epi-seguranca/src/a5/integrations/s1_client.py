"""
Cliente de saida para o S1 (Zonas e contagem - squad VER-6).

A5 -> S1: artefato ZONES (um por camera), anunciado por `ods.artifact.published`. Em METERS quando a
camera tem homografia no I3 (com `space_id`); sem calibracao, em PIXELS.
O S1 nao responde ao A5.

>>> MOCK: guarda em memoria o que seria publicado. <<<
"""
from abc import ABC, abstractmethod

from src.a5.integrations._unicos import unico

from src.a5.integrations.contracts.artefatos import ConteudoZones, DescritorArtefato


class S1Client(ABC):
    @abstractmethod
    def publicar_zonas(self, descritor: DescritorArtefato, conteudo: ConteudoZones) -> bool:
        """Anuncia o artefato ZONES de uma camera. Retorna sucesso."""


class S1ClientMock(S1Client):
    def __init__(self):
        self.publicados: list[tuple[DescritorArtefato, ConteudoZones]] = []

    def publicar_zonas(self, descritor: DescritorArtefato, conteudo: ConteudoZones) -> bool:
        self.publicados.append((descritor, conteudo))
        return True


_client_singleton = S1ClientMock()


def get_s1_client() -> S1Client:
    from src.a5.integrations.bus import get_bus, usa_kafka

    if usa_kafka("s1"):
        from src.a5.integrations.kafka_clients import S1ClientKafka

        return unico("s1", lambda: S1ClientKafka(get_bus()))
    return _client_singleton
