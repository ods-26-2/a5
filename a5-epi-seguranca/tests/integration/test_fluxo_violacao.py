"""
Fluxo ponta-a-ponta usando os mocks: cadastra EPI, define politica, consulta
alertas (S3 mock), reconhece e desliga.
Cobre RF1-RF8 no nivel de integracao entre os 4 modulos do A5.
"""
from src.a5.auth.permissions import Papel
from src.a5.modules.catalogo_epi.repository import CatalogoRepository
from src.a5.modules.catalogo_epi.service import CatalogoEPIService
from src.a5.modules.front_supervisao.service import FrontSupervisaoService
from src.a5.modules.gestao_alertas.service import GestaoAlertasService
from src.a5.modules.politica_violacao.models import NovaPolitica
from src.a5.modules.politica_violacao.repository import PoliticaRepository
from src.a5.modules.politica_violacao.service import PoliticaViolacaoService
from src.a5.modules.zonas.models import NovaZona
from src.a5.modules.zonas.repository import ZonaRepository
from src.a5.modules.zonas.service import ZonaService


def test_fluxo_completo_com_mocks():
    catalogo_repo = CatalogoRepository()
    catalogo = CatalogoEPIService(repo=catalogo_repo)

    zonas = ZonaService(repo=ZonaRepository())
    zonas.criar(NovaZona(id="zona-producao-1", nome="Producao 1", camera_id="cam-linha-1"))
    politica = PoliticaViolacaoService(repo=PoliticaRepository(), catalogo_service=catalogo, zona_service=zonas)
    politica.definir_politica(
        NovaPolitica(
            zona={"id": "zona-producao-1", "nome": "Producao 1"},
            equipamentos_obrigatorios=["capacete", "luvas"],
            tempo_tolerancia_segundos=15,
        )
    )
    assert catalogo.epi_exigido_na_zona("zona-producao-1", "capacete")

    gestao = GestaoAlertasService()

    alertas = gestao.alertas_ativos("zona-producao-1")
    assert len(alertas) >= 1

    supervisao = FrontSupervisaoService(gestao_alertas=gestao)
    ocorrencias = supervisao.listar_ocorrencias("zona-producao-1")
    assert len(ocorrencias) == len(alertas)
    assert all(o.evidencia_url for o in ocorrencias)
    assert all(o.deteccoes for o in ocorrencias)  # caixas vem no contexto do alerta (S3)

    alerta_id = alertas[0].alerta_id
    assert gestao.reconhecer(alerta_id, "supervisor.joana") is True
    registro = gestao.desligar_manualmente(alerta_id, "supervisor.joana", Papel.SUPERVISOR)
    assert registro.alerta_id == alerta_id
