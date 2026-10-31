"""
Cliente de saida para o I9 (Relacao pessoa-equipamento - squad VER-3).

A5 -> I9: artefato PPE_CATALOG (itens de EPI e exigencia por zona), anunciado por
`ods.artifact.published`. O I9 nao envia nada ao A5.

>>> MOCK: guarda em memoria o que seria publicado. <<<
"""
from abc import ABC, abstractmethod

from src.a5.integrations._unicos import unico

from src.a5.integrations.contracts.artefatos import ConteudoPpeCatalog, DescritorArtefato


class I9Client(ABC):
    @abstractmethod
    def publicar_catalogo(self, descritor: DescritorArtefato, conteudo: ConteudoPpeCatalog) -> bool:
        """Anuncia o artefato PPE_CATALOG. Retorna sucesso."""


class I9ClientMock(I9Client):
    def __init__(self):
        self.publicados: list[tuple[DescritorArtefato, ConteudoPpeCatalog]] = []

    def publicar_catalogo(self, descritor: DescritorArtefato, conteudo: ConteudoPpeCatalog) -> bool:
        self.publicados.append((descritor, conteudo))
        return True


_client_singleton = I9ClientMock()


def get_i9_client() -> I9Client:
    from src.a5.integrations.bus import get_bus, usa_kafka

    if usa_kafka("i9"):
        from src.a5.integrations.kafka_clients import I9ClientKafka

        return unico("i9", lambda: I9ClientKafka(get_bus()))
    return _client_singleton
