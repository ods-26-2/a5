"""Cameras do P6 (mock) e o quadro usado como fundo ao desenhar a zona."""
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from src.a5.auth.deps import exigir_login
from src.a5.config import settings
from src.a5.integrations.i3_client import get_i3_client
from src.a5.integrations.p6_client import P6Client, get_p6_client
from src.a5.modules.zonas.service import ZonaService

router = APIRouter(prefix="/cameras", tags=["cameras"])
zonas = ZonaService()


class CameraDisponivel(BaseModel):
    id: str
    nome: str
    largura: int
    altura: int
    disponivel: bool = True  # sempre: uma camera pode ter varias zonas (mantido por compatibilidade)
    zona_id: str | None = None  # primeira zona ativa da camera (compatibilidade); a lista completa e zonas_ids
    zonas_ids: list[str] = []
    fonte: str
    # Calibracao (homografia) do I3: com ela a zona vai ao S1 em metros; sem ela, em pixels.
    calibrada: bool = False
    space_id: str | None = None
    coordenadas_s1: str = "PIXELS"


@router.get("", response_model=list[CameraDisponivel])
def listar_cameras(somente_livres: bool = False, _=Depends(exigir_login)):
    """Cameras do P6, com as zonas ativas de cada uma. Uma camera pode ter varias zonas, entao toda camera
    serve para criar zona (`somente_livres` ficou so por compatibilidade e devolve todas)."""
    itens = []
    for c in get_p6_client().listar_cameras():
        da_camera = zonas.zonas_da_camera(c.id)
        cal = get_i3_client().obter_calibracao(c.id) if settings.zonas_coordenadas == "METERS" else None
        itens.append(CameraDisponivel(
            **c.model_dump(), zona_id=da_camera[0].id if da_camera else None, zonas_ids=[z.id for z in da_camera],
            calibrada=cal is not None, space_id=cal.space_id if cal else None,
            coordenadas_s1="METERS" if cal else "PIXELS",
        ))
    return itens


@router.get("/{camera_id}/frame")
def quadro_da_camera(camera_id: str, _=Depends(exigir_login)):
    """Um quadro atual da camera (imagem). No mock e uma imagem desenhada."""
    p6: P6Client = get_p6_client()
    try:
        frame = p6.obter_frame(camera_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return Response(
        content=frame.conteudo,
        media_type=frame.content_type,
        headers={"X-Frame-Simulado": str(frame.simulado).lower(), "Cache-Control": "no-store"},
    )
