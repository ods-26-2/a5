"""Severidade dos alertas: o A5 define, o S3 calcula (artefato ROUTING)."""
from fastapi import APIRouter, Depends, HTTPException

from src.a5.auth.deps import exigir_login, pode_configurar
from src.a5.modules.severidade.models import AtualizarRota, RotaAlerta, RotaSalva
from src.a5.modules.severidade.service import SeveridadeService

router = APIRouter(prefix="/severidade", tags=["severidade"])
service = SeveridadeService()


@router.get("", response_model=RotaAlerta)
def obter_rota(_=Depends(exigir_login)):
    """Severidade, destinatarios e canais dos alertas de EPI (e se a duvida tambem gera alerta)."""
    return service.obter()


@router.put("", response_model=RotaSalva)
def atualizar_rota(dados: AtualizarRota, usuario=Depends(pode_configurar)):
    """Altera a rota e envia o ROUTING atualizado ao S3. O S3 passa a calcular a severidade dos
    novos alertas com ela; alertas ja criados nao mudam."""
    try:
        return service.atualizar(dados, usuario.id if usuario else None)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
