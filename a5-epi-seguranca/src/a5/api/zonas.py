"""Cadastro de zonas monitoradas. Alterar a geometria de uma zona com politica
gera automaticamente uma nova versao da politica. Toda mudanca de zona e publicada:
ZONES para o S1 e, se houver politica, RULES para o S2 e PPE_CATALOG para o I9."""
from fastapi import APIRouter, Depends, HTTPException

from src.a5.auth.deps import exigir_login, pode_configurar
from src.a5.modules.catalogo_epi.service import CatalogoEPIService
from src.a5.modules.gestao_alertas.service import GestaoAlertasService
from src.a5.modules.politica_violacao.service import PoliticaViolacaoService
from src.a5.modules.publicacao.service import PublicacaoService
from src.a5.modules.zonas.models import AtualizarZona, NovaZona, ZonaCadastro
from src.a5.modules.zonas.service import CameraInvalida, CameraOcupada, ZonaService

router = APIRouter(prefix="/zonas", tags=["zonas"])
service = ZonaService()
politicas = PoliticaViolacaoService()
historico = GestaoAlertasService()
catalogo = CatalogoEPIService()
publicacao = PublicacaoService()


@router.get("", response_model=list[ZonaCadastro])
def listar_zonas(incluir_inativas: bool = False, _=Depends(exigir_login)):
    return service.listar(incluir_inativas)


@router.post("", response_model=ZonaCadastro, status_code=201)
def criar_zona(nova: NovaZona, _=Depends(pode_configurar)):
    try:
        zona = service.criar(nova)
        publicacao.sincronizar()
        return zona
    except CameraInvalida as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except ValueError as exc:  # inclui CameraOcupada: id ou camera ja usados
        raise HTTPException(status_code=409, detail=str(exc))


@router.get("/{zona_id}", response_model=ZonaCadastro)
def obter_zona(zona_id: str, _=Depends(exigir_login)):
    zona = service.obter(zona_id)
    if zona is None:
        raise HTTPException(status_code=404, detail="Zona nao encontrada.")
    return zona


@router.put("/{zona_id}", response_model=ZonaCadastro)
def atualizar_zona(zona_id: str, dados: AtualizarZona, _=Depends(pode_configurar)):
    try:
        zona = service.atualizar(zona_id, dados)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except CameraInvalida as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except CameraOcupada as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if zona.ativa:
        politicas.reaplicar_zona(zona)
    publicacao.sincronizar()  # area nova, zona desativada/reativada: ZONES (e regras) mudam
    return zona


@router.delete("/{zona_id}")
def remover_zona(zona_id: str, definitivo: bool = False, _=Depends(pode_configurar)):
    """Sem `definitivo`: desativa (a zona some da lista e nao aceita novas politicas; versoes e
    historico continuam). Com `definitivo=true`: apaga o cadastro, mas so se a zona nunca teve
    politica nem alerta no historico do S3, porque a auditoria referencia o id da zona."""
    zona = service.obter(zona_id)
    if zona is None:
        raise HTTPException(status_code=404, detail=f"Zona '{zona_id}' nao encontrada.")
    if not definitivo:
        zona = service.desativar(zona_id)
        publicacao.sincronizar()
        return zona
    if politicas.listar_versoes(zona_id):
        raise HTTPException(status_code=409, detail="A zona tem politica (versoes guardadas): desative em vez de apagar.")
    if historico.alertas_da_zona(zona_id):
        raise HTTPException(status_code=409, detail="A zona tem alertas no historico do S3: desative em vez de apagar.")
    service.apagar(zona_id)
    politicas.substituir_turnos(zona_id, [])
    catalogo.sincronizar_zona(zona_id, [])
    publicacao.sincronizar()
    return {"status": "apagada", "zona_id": zona_id}
