"""RF4, RF5, RF6 - alertas ativos (S3), ACK, MUTE e desligamento manual (CLOSE)."""
from contextlib import contextmanager

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from src.a5.auth.deps import exigir_login
from src.a5.auth.models import Usuario
from src.a5.auth.permissions import Papel, usuario_pode_desligar_alarme
from src.a5.modules.gestao_alertas.models import AlertaA5, RegistroDesligamento
from src.a5.modules.gestao_alertas.service import AcaoRecusada, GestaoAlertasService

router = APIRouter(prefix="/alertas", tags=["gestao-alertas"])
service = GestaoAlertasService()


class AcaoAlerta(BaseModel):
    usuario: str | None = None  # ignorado quando ha login: vale o usuario da sessao
    minutos: int | None = None  # so no MUTE (mute_until = agora + minutos; padrao em config)


class DesligamentoRequest(BaseModel):
    usuario: str | None = None
    papel: Papel | None = None  # ignorado quando ha login: vale o papel da sessao
    motivo: str | None = None


@contextmanager
def _s3_erros():
    """Reply ERROR do S3: ALERT_NOT_FOUND -> 404, UNAUTHORIZED_ACTOR -> 403, INVALID_PAYLOAD -> 422,
    INVALID_TRANSITION (e o resto) -> 409. Broker fora ou sem reply: 503/504 (handler em main.py)."""
    try:
        yield
    except AcaoRecusada as exc:
        status = {"ALERT_NOT_FOUND": 404, "UNAUTHORIZED_ACTOR": 403, "INVALID_PAYLOAD": 422}.get(exc.codigo, 409)
        explicacao = _EXPLICACAO.get(exc.codigo, f"A central de alertas recusou a ação: {exc}")
        raise HTTPException(status_code=status, detail=f"{explicacao} ({exc.codigo})")


# O que dizer na tela para cada recusa do S3 (o codigo vai junto, entre parenteses).
_EXPLICACAO = {
    "INVALID_TRANSITION": "O alerta já está em outro estado (por exemplo, já foi encerrado). A lista foi atualizada.",
    "ALERT_NOT_FOUND": "Este alerta não existe mais na central de alertas.",
    "UNAUTHORIZED_ACTOR": "A central de alertas recusou: seu usuário não tem permissão para esta ação.",
    "INVALID_PAYLOAD": "A central de alertas recusou o pedido por estar incompleto.",
}
MOTIVO_MINIMO = 3


def _autor(sessao: Usuario | None, usuario: str | None) -> str:
    nome = sessao.id if sessao else usuario
    if not nome:
        raise HTTPException(status_code=422, detail="Informe o usuario (ou faca login).")
    return nome


@router.get("", response_model=list[AlertaA5])
def alertas_ativos(zona_id: str | None = None, _=Depends(exigir_login)):
    return service.alertas_ativos(zona_id)


@router.post("/{alerta_id}/ack")
def reconhecer(alerta_id: str, acao: AcaoAlerta, sessao=Depends(exigir_login)):
    with _s3_erros():
        service.reconhecer(alerta_id, _autor(sessao, acao.usuario))
    return {"status": "reconhecido"}


@router.post("/{alerta_id}/mute")
def silenciar(alerta_id: str, acao: AcaoAlerta, sessao=Depends(exigir_login)):
    with _s3_erros():
        service.silenciar(alerta_id, _autor(sessao, acao.usuario), acao.minutos)
    return {"status": "silenciado"}


@router.post("/{alerta_id}/desligar", response_model=RegistroDesligamento)
def desligar(alerta_id: str, req: DesligamentoRequest, sessao=Depends(exigir_login)):
    papel = sessao.papel if sessao else req.papel
    if papel is None:
        raise HTTPException(status_code=422, detail="Informe o papel (ou faca login).")
    if not usuario_pode_desligar_alarme(papel):
        raise HTTPException(status_code=403, detail="Seu perfil não pode encerrar alertas. Peça a um supervisor.")
    motivo = (req.motivo or "").strip()
    if len(motivo) < MOTIVO_MINIMO:
        raise HTTPException(status_code=422, detail="Escreva o motivo do encerramento: ele fica registrado no histórico.")
    try:
        with _s3_erros():
            return service.desligar_manualmente(alerta_id, _autor(sessao, req.usuario), papel, motivo)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
