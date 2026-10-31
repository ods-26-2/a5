"""
Modulo Politica de Violacao.

RF2  - Definir politica de violacao: uma politica por zona, versionada, com os
       equipamentos obrigatorios e a TOLERANCIA (tempo) de cada um. A confianca da
       deteccao nao e definida aqui. Cada nova versao e publicada: as regras vao ao S2,
       a exigencia por zona vai ao I9 (catalogo) e a zona ao S1 (ver modules/publicacao).
RF12 - Configurar turnos de monitoramento ativo por zona.
"""
from datetime import datetime, timezone

from src.a5.modules.catalogo_epi.service import CatalogoEPIService
from src.a5.modules.politica_violacao.models import (
    EquipamentoExigido,
    NovaPolitica,
    PoliticaViolacao,
    Turno,
    Zona,
)
from src.a5.modules.politica_violacao.repository import PoliticaRepository, get_politica_repository
from src.a5.modules.publicacao.service import PublicacaoService
from src.a5.modules.zonas.models import ZonaCadastro
from src.a5.modules.zonas.service import ZonaService


class PoliticaViolacaoService:
    def __init__(
        self,
        repo: PoliticaRepository | None = None,
        catalogo_service: CatalogoEPIService | None = None,
        zona_service: ZonaService | None = None,
        publicacao: PublicacaoService | None = None,
    ):
        self._repo = repo or get_politica_repository()
        self._catalogo = catalogo_service or CatalogoEPIService()
        self._zonas = zona_service or ZonaService()
        self._publicacao = publicacao or PublicacaoService()

    def definir_politica(self, nova: NovaPolitica) -> PoliticaViolacao:
        """Cria a proxima versao da politica da zona e publica o que mudou (S2, I9, S1)."""
        equipamentos = self._resolver_equipamentos(nova.equipamentos_obrigatorios)
        # A zona vem sempre do cadastro (tem de existir e estar ativa); a politica
        # guarda um retrato completo dela nesta versao.
        cadastro = self._zonas.obter_ativa(nova.zona.id)
        nova = nova.model_copy(update={"zona": self._retrato(cadastro)})

        politica_id = nova.id or f"politica-{nova.zona.id}"
        dona = self._repo.zona_da_politica(politica_id)
        if dona is not None and dona != nova.zona.id:
            raise ValueError(f"O id '{politica_id}' ja pertence a politica da zona '{dona}'.")

        politica = PoliticaViolacao(
            id=politica_id,
            versao=self._repo.proxima_versao(politica_id),
            zona=nova.zona,
            equipamentos_obrigatorios=equipamentos,
            tempo_tolerancia_segundos=nova.tempo_tolerancia_segundos,
            criada_em=datetime.now(timezone.utc),
        )
        self._repo.salvar(politica)

        # O catalogo da zona (RF1) passa a refletir o que a politica exige.
        self._catalogo.sincronizar_zona(politica.zona.id, [e.epi_id for e in equipamentos])

        self._publicacao.sincronizar()
        return politica

    def _retrato(self, zona: ZonaCadastro) -> Zona:
        camera = self._zonas.camera(zona.camera_id)
        return Zona(
            id=zona.id,
            nome=zona.nome,
            camera_id=zona.camera_id,
            largura_quadro=camera.largura if camera else None,
            altura_quadro=camera.altura if camera else None,
            poligono=zona.poligono,
        )

    def reaplicar_zona(self, zona: ZonaCadastro) -> PoliticaViolacao | None:
        """Zona alterada no cadastro: se a politica vigente guarda outro retrato,
        cria nova versao com os mesmos equipamentos e publica de novo."""
        vigente = self._repo.vigente(zona.id)
        if vigente is None or vigente.zona == self._retrato(zona):
            return None
        return self.definir_politica(
            NovaPolitica(
                id=vigente.id,
                zona=self._retrato(zona),
                equipamentos_obrigatorios=vigente.equipamentos_obrigatorios,
                tempo_tolerancia_segundos=vigente.tempo_tolerancia_segundos,
            )
        )

    def _resolver_equipamentos(self, itens: list[EquipamentoExigido]) -> list[EquipamentoExigido]:
        """Troca alias/nome pelo id canonico e recusa EPI desconhecido ou repetido."""
        resolvidos: list[EquipamentoExigido] = []
        vistos: set[str] = set()
        for item in itens:
            epi_id = self._catalogo.resolver_epi(item.epi_id)
            if epi_id is None:
                raise ValueError(f"EPI '{item.epi_id}' nao existe no catalogo global.")
            if epi_id in vistos:
                raise ValueError(f"EPI '{epi_id}' aparece mais de uma vez na politica.")
            vistos.add(epi_id)
            resolvidos.append(item.model_copy(update={"epi_id": epi_id}))
        return resolvidos

    def politica_vigente(self, zona_id: str) -> PoliticaViolacao | None:
        return self._repo.vigente(zona_id)

    def listar_versoes(self, zona_id: str) -> list[PoliticaViolacao]:
        return self._repo.versoes_da_zona(zona_id)

    def listar_vigentes(self) -> list[PoliticaViolacao]:
        return self._repo.listar_vigentes()

    def definir_turno(self, turno: Turno) -> Turno:
        return self._repo.adicionar_turno(turno)

    def listar_turnos(self, zona_id: str) -> list[Turno]:
        return self._repo.listar_turnos(zona_id)

    def substituir_turnos(self, zona_id: str, turnos: list[Turno]) -> list[Turno]:
        """RF12 - troca a grade de turnos da zona de uma vez."""
        novos = [t.model_copy(update={"zona_id": zona_id}) for t in turnos]
        return self._repo.substituir_turnos(zona_id, novos)

    def monitoramento_ativo(self, zona_id: str, agora: datetime | None = None) -> bool:
        """RF12 - a zona esta em turno agora? Sem turnos cadastrados = sempre ativa.
        Turno que cruza a meia-noite (22:00-06:00) e tratado como um unico periodo."""
        turnos = self._repo.listar_turnos(zona_id)
        if not turnos:
            return True
        agora = agora or datetime.now()
        minuto = agora.hour * 60 + agora.minute
        for t in turnos:
            ini, fim = t.minutos()
            if (ini <= minuto < fim) if ini < fim else (minuto >= ini or minuto < fim):
                return True
        return False
