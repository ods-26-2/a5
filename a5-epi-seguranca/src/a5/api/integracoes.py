"""O que o A5 publica para os outros componentes (S1, S2, I9, S3): consulta e reenvio."""
import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from src.a5.auth.deps import exigir_login, pode_configurar
from src.a5.config import settings
from src.a5.auth.permissions import permissoes_s3
from src.a5.auth.service import get_auth_service
from src.a5.integrations.contracts.ods import EventoS2
from src.a5.integrations.s3_client import get_s3_client
from src.a5.modules.publicacao.service import PublicacaoService

router = APIRouter(prefix="/integracoes", tags=["integracoes"])
service = PublicacaoService()


@router.get("/artefatos")
def artefatos_publicados(_=Depends(exigir_login)):
    """Ultimo artefato enviado a cada destino, com o descritor e o conteudo. Serve para conferir
    com os outros squads exatamente o que o A5 manda."""
    return service.listar_publicados()


@router.post("/sincronizar")
def sincronizar(_=Depends(pode_configurar)):
    """Reenvia o que mudou desde o ultimo envio bem-sucedido (util depois de uma falha)."""
    return service.sincronizar()


@router.post("/reanunciar")
def reanunciar(_=Depends(pode_configurar)):
    """Repete em ods.artifact.published o anuncio da versao vigente de cada artefato (ZONES, PPE_CATALOG,
    ROUTING, RULES), sem criar versao nova. Para quando um consumidor (ex.: I9) diz que nao recebeu."""
    return service.reanunciar()


def _arquivo_json(conteudo: dict, nome: str, versao: str | None = None) -> JSONResponse:
    cab = {"Content-Disposition": f'attachment; filename="{nome}"'}
    if versao:
        cab["X-Artifact-Version"] = versao
    return JSONResponse(conteudo, headers=cab)


@router.get("/s3/routing")
def arquivo_routing_s3(_=Depends(exigir_login)):
    """Arquivo ROUTING do A5 para a build do S3 (`{"routes": [...]}`, uma rota por event_type). A versao
    (`artifact_version`) vai no cabecalho X-Artifact-Version: o S3 a repete em cada alerta."""
    from src.a5.modules.severidade.service import SeveridadeService

    publicado = next((a for a in service.listar_publicados() if a["artifact_id"] == "routing-a5"), None)
    return _arquivo_json(
        {"routes": SeveridadeService(publicacao=service).routes_6c()}, "routing-a5.json",
        publicado["artifact_version"] if publicado else None,
    )


@router.get("/s3/permissoes")
def arquivo_permissoes_s3(_=Depends(exigir_login)):
    """Arquivo de permissoes de acao para a build do S3: quem pode reconhecer, silenciar e encerrar
    (usuarios ativos do A5 agrupados por papel)."""
    return _arquivo_json(permissoes_s3(get_auth_service().listar()), "permissoes-a5.json")


class EventoSimulado(BaseModel):
    zona_id: str
    equipamento: str
    status: Literal["CONFIRMED", "UNCERTAIN"] = "CONFIRMED"
    duracao_ms: int = Field(8000, ge=0)


@router.post("/simular/evento-s2")
def simular_evento_s2(dados: EventoSimulado, _=Depends(pode_configurar)):
    """SO EM DESENVOLVIMENTO. Faz de conta que o S2 mandou ao S3 um evento consolidado (`ods.s2.event`):
    o S3 mock calcula a severidade com o ROUTING que o A5 publicou e cria o alerta, que aparece na
    supervisao. Serve para testar de ponta a ponta o que o A5 define em Severidade."""
    if settings.env != "development":
        raise HTTPException(status_code=404, detail="Disponivel apenas em desenvolvimento.")
    s3 = get_s3_client()
    if not hasattr(s3, "receber_evento"):
        raise HTTPException(status_code=501, detail="O S3 configurado nao e o mock.")
    agora = datetime.now(timezone.utc)
    evento = EventoS2(
        event_id=str(uuid.uuid4()), rule_id=f"a5-{dados.zona_id}-{dados.equipamento}", status=dados.status,
        zone_id=dados.zona_id, equipment_item=dados.equipamento, started_at=agora, duration_ms=dados.duracao_ms,
    )
    alerta = s3.receber_evento(evento)
    if alerta is None:
        raise HTTPException(status_code=409, detail="O S3 nao criou alerta: sem ROUTING publicado ou sem rota para o evento.")
    return alerta
