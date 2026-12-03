import pytest
from pydantic import ValidationError

from src.a5.config import settings
from src.a5.integrations.i3_client import get_i3_client
from src.a5.modules.zonas.homografia import poligono_em_metros
from src.a5.integrations.i9_client import get_i9_client
from src.a5.integrations.s1_client import get_s1_client
from src.a5.integrations.s2_client import get_s2_client
from src.a5.modules.catalogo_epi.repository import CatalogoRepository
from src.a5.modules.catalogo_epi.service import CatalogoEPIService
from src.a5.modules.politica_violacao.models import EquipamentoExigido, NovaPolitica, PoliticaViolacao
from src.a5.modules.politica_violacao.repository import PoliticaRepository
from src.a5.modules.politica_violacao.service import PoliticaViolacaoService
from src.a5.modules.zonas.models import NovaZona
from src.a5.modules.zonas.repository import ZonaRepository
from src.a5.modules.zonas.service import ZonaService


def _service(poligono=None):
    catalogo = CatalogoEPIService(repo=CatalogoRepository())
    zonas = ZonaService(repo=ZonaRepository())
    zonas.criar(NovaZona(id="zona-1", nome="Zona 1", camera_id="cam-galpao", poligono=poligono or []))
    zonas.criar(NovaZona(id="zona-2", nome="Zona 2", camera_id="cam-doca"))  # 1280x720
    zonas.criar(NovaZona(id="z", camera_id="cam-solda"))
    service = PoliticaViolacaoService(repo=PoliticaRepository(), catalogo_service=catalogo, zona_service=zonas)
    return service, catalogo


def _nova(zona_id="zona-1", equipamentos=("capacete",), **extra):
    return NovaPolitica(
        zona={"id": zona_id, "nome": "Zona 1"},
        equipamentos_obrigatorios=list(equipamentos),
        **extra,
    )


def test_definir_politica_publica_zona_regras_e_catalogo_direto_aos_destinos():
    service, _ = _service(poligono=[{"x": 0.5, "y": 0.25}, {"x": 1.0, "y": 0.25}, {"x": 0.75, "y": 1.0}])
    politica = service.definir_politica(_nova(equipamentos=["capacete", "colete", "luvas"]))
    assert politica.zona.id == "zona-1" and politica.versao == 1

    # S1 recebe ZONES, um artefato por camera, com um unico source_id. cam-galpao tem homografia no I3:
    # o poligono (pixels do quadro da calibracao) vai em METROS, com o space_id da calibracao.
    zones = {d.artifact_id: c for d, c in get_s1_client().publicados}
    z = zones["zones-a5-cam-galpao"]
    assert (z.coordinates, z.space_id, z.source_ids) == ("METERS", "galpao-1", ["cam-galpao"])
    assert z.zones[0].zone_id == "zona-1"
    cal = get_i3_client().obter_calibracao("cam-galpao")
    esperado = poligono_em_metros(cal.homography_px_to_m, [(960.0, 270.0), (1920.0, 270.0), (1440.0, 1080.0)])
    assert z.zones[0].polygon == esperado
    assert (z.zones[0].enter_hysteresis_ms, z.zones[0].exit_hysteresis_ms) == (500, 1500)
    assert z.zones[0].classes == ["pessoa"]  # so a pessoa ocupa a zona (o I2 tambem rastreia capacete e colete)

    # I9 recebe PPE_CATALOG com itens e exigencia por zona, sem body_part
    descritor, cat = get_i9_client().publicados[-1]
    assert (descritor.kind, descritor.owner) == ("PPE_CATALOG", "A5")
    assert "body_part" not in cat.items[0].model_dump()
    assert [(r.zone_id, r.items) for r in cat.required] == [("zona-1", ["capacete", "colete", "luvas"])]
    capacete = next(i for i in cat.items if i.equipment_item == "capacete")
    assert "helmet" in capacete.class_aliases

    # S2 recebe ods.s2.rules.command com o conjunto de regras
    cmd = get_s2_client().comandos[-1]
    assert (cmd.schema_name, cmd.producer, cmd.target) == ("ods.s2.rules.command", "A5", "S2")
    assert [r["rule_id"] for r in cmd.payload["rules"]] == [
        "a5-zona-1-capacete", "a5-zona-1-colete", "a5-zona-1-luvas",
    ]


def test_regras_tem_a_tolerancia_da_politica_e_a_confianca_calibrada_pelo_i9():
    service, _ = _service()
    service.definir_politica(_nova(equipamentos=[
        {"epi_id": "capacete", "tempo_tolerancia_segundos": 3},
        {"epi_id": "luvas"},
    ], tempo_tolerancia_segundos=20))
    regras = {r["equipment_item"]: r for r in get_s2_client().comandos[-1].payload["rules"]}
    cap = regras["capacete"]
    assert (cap["event_type"], cap["zone_id"], cap["min_duration_ms"], cap["debounce_ms"]) == (
        "PPE_NON_COMPLIANT", "zona-1", 3000, 2000,
    )
    assert regras["luvas"]["min_duration_ms"] == 20000
    for r in regras.values():
        # obrigatorios no 6c: vao com o padrao do A5 (calibrado pelo I9 em 02/12), nao da politica
        assert (r["min_confidence"], r["uncertain_below"]) == (0.30, 0.40)
        assert "class" not in r


def test_zona_sem_area_desenhada_vai_como_quadro_inteiro(monkeypatch):
    monkeypatch.setattr(settings, "zonas_coordenadas", "PIXELS")  # aqui o que vale e o quadro, em pixels
    service, _ = _service()
    service.definir_politica(_nova(zona_id="zona-2"))  # camera de 1280x720, sem poligono
    z = {d.artifact_id: c for d, c in get_s1_client().publicados}["zones-a5-cam-doca"]
    assert z.coordinates == "PIXELS" and z.space_id is None
    assert z.zones[0].polygon == [[0.0, 0.0], [1280.0, 0.0], [1280.0, 720.0], [0.0, 720.0]]


def test_regras_sao_o_conjunto_completo_de_todas_as_zonas():
    """O comando do S2 substitui tudo: a regra de uma zona nao pode apagar as das outras."""
    service, _ = _service()
    service.definir_politica(_nova(zona_id="zona-1", equipamentos=["capacete"]))
    service.definir_politica(_nova(zona_id="zona-2", equipamentos=["luvas"]))
    ids = [r["rule_id"] for r in get_s2_client().comandos[-1].payload["rules"]]
    assert sorted(ids) == ["a5-zona-1-capacete", "a5-zona-2-luvas"]


def test_so_reenvia_o_que_mudou():
    service, _ = _service()
    service.definir_politica(_nova(equipamentos=["capacete"]))
    qtd = (len(get_s1_client().publicados), len(get_s2_client().comandos), len(get_i9_client().publicados))
    service.definir_politica(_nova(equipamentos=["capacete"]))  # versao 2, mesmo conteudo
    assert (len(get_s1_client().publicados), len(get_s2_client().comandos), len(get_i9_client().publicados)) == qtd


def test_politica_so_para_zona_cadastrada_e_ativa():
    service, _ = _service()
    with pytest.raises(ValueError, match="cadastre"):
        service.definir_politica(_nova(zona_id="zona-que-nao-existe"))
    service._zonas.desativar("zona-2")
    with pytest.raises(ValueError, match="desativada"):
        service.definir_politica(_nova(zona_id="zona-2"))


def test_equipamento_aceita_alias_e_caixa_diferente():
    service, _ = _service()
    politica = service.definir_politica(_nova(equipamentos=["HELMET", "Colete", "LUVA"]))
    assert [e.epi_id for e in politica.equipamentos_obrigatorios] == ["capacete", "colete", "luvas"]


def test_epi_desconhecido_falha():
    service, _ = _service()
    with pytest.raises(ValueError, match="nao existe"):
        service.definir_politica(_nova(equipamentos=["epi-fantasma"]))


def test_epi_repetido_via_alias_falha():
    service, _ = _service()
    with pytest.raises(ValueError, match="mais de uma vez"):
        service.definir_politica(_nova(equipamentos=["capacete", "helmet"]))


def test_cada_definicao_cria_nova_versao_e_a_ultima_e_a_vigente():
    service, _ = _service()
    service.definir_politica(_nova(equipamentos=["capacete"]))
    v2 = service.definir_politica(_nova(equipamentos=["capacete", "colete"]))
    assert v2.versao == 2
    assert service.politica_vigente("zona-1").versao == 2
    assert [p.versao for p in service.listar_versoes("zona-1")] == [1, 2]
    assert len(service.listar_vigentes()) == 1
    assert [r["rule_id"] for r in get_s2_client().comandos[-1].payload["rules"]] == [
        "a5-zona-1-capacete", "a5-zona-1-colete",
    ]


def test_id_de_politica_nao_pode_ser_reusado_em_outra_zona():
    service, _ = _service()
    service.definir_politica(_nova(zona_id="zona-1", id="obra-civil-sp"))
    with pytest.raises(ValueError, match="ja pertence"):
        service.definir_politica(_nova(zona_id="zona-2", id="obra-civil-sp"))


def test_tolerancia_por_equipamento_herda_o_padrao_da_politica():
    service, _ = _service()
    nova = NovaPolitica(
        zona={"id": "zona-1"},
        equipamentos_obrigatorios=[{"epi_id": "capacete", "tempo_tolerancia_segundos": 3}, {"epi_id": "luvas"}],
        tempo_tolerancia_segundos=20,
    )
    reqs = {r.epi_id: r for r in service.definir_politica(nova).requisitos()}
    assert (reqs["capacete"].tempo_tolerancia_segundos, reqs["luvas"].tempo_tolerancia_segundos) == (3, 20)


def test_politica_nao_tem_confianca_nem_classe_de_pessoa():
    campos = set(NovaPolitica.model_fields) | set(PoliticaViolacao.model_fields)
    assert not {"confianca_minima", "classe_pessoa"} & campos
    assert "confianca_minima" not in EquipamentoExigido.model_fields


def test_catalogo_da_zona_reflete_a_politica_vigente():
    service, catalogo = _service()
    service.definir_politica(_nova(equipamentos=["capacete", "luvas"]))
    assert catalogo.epi_exigido_na_zona("zona-1", "luvas")
    service.definir_politica(_nova(equipamentos=["capacete", "colete"]))
    assert catalogo.epi_exigido_na_zona("zona-1", "colete")
    assert not catalogo.epi_exigido_na_zona("zona-1", "luvas")


def test_zona_com_poligono_invalido_e_recusada():
    with pytest.raises(ValidationError):
        NovaPolitica(
            zona={"id": "z", "poligono": [{"x": 0.1, "y": 0.1}, {"x": 0.5, "y": 0.5}]},
            equipamentos_obrigatorios=["capacete"],
        )
    with pytest.raises(ValidationError):
        NovaPolitica(
            zona={"id": "z", "poligono": [{"x": 0, "y": 0}, {"x": 2, "y": 0}, {"x": 1, "y": 1}]},
            equipamentos_obrigatorios=["capacete"],
        )


def test_politica_sem_equipamentos_e_recusada():
    with pytest.raises(ValidationError):
        NovaPolitica(zona={"id": "z"}, equipamentos_obrigatorios=[])


def test_zones_fica_no_registro_antes_do_anuncio(monkeypatch):
    """O S1 baixa a versao assim que recebe o anuncio: ela ja precisa estar no registro (sem 404/410)."""
    from fastapi.testclient import TestClient

    from src.a5.main import app

    monkeypatch.setattr(settings, "zonas_coordenadas", "PIXELS")
    s1 = get_s1_client()
    original = s1.publicar_zonas
    vistos = []

    def publicar(d, conteudo):
        n = d.artifact_version.rsplit("-", 1)[1]
        vistos.append(TestClient(app).get(f"/registro/{d.artifact_id}/{n}").status_code)
        return original(d, conteudo)

    monkeypatch.setattr(s1, "publicar_zonas", publicar)
    service, _ = _service()
    service.definir_politica(_nova(zona_id="zona-2"))
    assert vistos and set(vistos) == {200}


def test_camera_sem_resolucao_conhecida_nao_publica_zones(monkeypatch):
    from src.a5.integrations.p6_client import get_p6_client
    from src.a5.modules.publicacao.service import PublicacaoService

    monkeypatch.setattr(settings, "zonas_coordenadas", "PIXELS")
    _service()  # cria zonas em cam-galpao, cam-doca e cam-solda

    class P6SemDoca:
        def listar_cameras(self):
            return [c for c in get_p6_client().listar_cameras() if c.id != "cam-doca"]

    conteudos, erros = PublicacaoService(p6=P6SemDoca()).montar_zones()
    assert "cam-doca" not in conteudos and "resolucao" in erros["zones-a5-cam-doca"].lower()
    assert "cam-galpao" in conteudos  # as outras cameras seguem normalmente
