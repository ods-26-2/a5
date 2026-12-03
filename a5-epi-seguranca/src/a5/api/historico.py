"""RF10, RF11 - historico de alertas (vem do S3) e relatorios analiticos, com exportacao CSV."""
import csv
import io
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from src.a5.auth.deps import pode_ver_relatorios
from src.a5.modules.gestao_alertas.models import AlertaHistorico
from src.a5.modules.gestao_alertas.service import GestaoAlertasService

router = APIRouter(prefix="/historico", tags=["historico-relatorios"])
service = GestaoAlertasService()

# Horario de Brasilia no CSV (quem abre e o supervisor). Sem horario de verao desde 2019: -03:00 fixo.
# O deslocamento vai junto no ISO-8601 (ex.: 2026-12-03T18:40:21-03:00), entao o instante continua exato.
BRASILIA = timezone(timedelta(hours=-3), "BRT")

_COLUNAS = ["criado_em", "estado", "severidade", "zona_id", "epi", "pessoa_id", "alerta_id", "reconhecido_por", "reconhecido_em", "encerrado_por", "encerrado_em", "motivo_encerramento", "evidencia_url"]


def _csv(linhas: list[list], cabecalho: list[str], nome: str) -> Response:
    saida = io.StringIO()
    escritor = csv.writer(saida)
    escritor.writerow(cabecalho)
    escritor.writerows(linhas)
    return Response(
        # BOM para o Excel abrir acentos corretamente.
        content="﻿" + saida.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nome}"'},
    )


@router.get("", response_model=list[AlertaHistorico])
def historico(
    zona_id: str | None = None,
    usuario: str | None = None,
    estado: str | None = None,
    severidade: str | None = None,
    desde: datetime | None = None,
    ate: datetime | None = None,
    _=Depends(pode_ver_relatorios),
):
    """Alertas do S3 em qualquer estado. estado: CREATED | ACKNOWLEDGED | MUTED | CLOSED;
    severidade: alta | media | baixa; desde/ate: ISO-8601 (sem fuso = UTC)."""
    return service.historico(zona_id=zona_id, usuario=usuario, estado=estado, severidade=severidade, desde=desde, ate=ate)


@router.get("/exportar")
def exportar_historico(
    zona_id: str | None = None,
    usuario: str | None = None,
    estado: str | None = None,
    severidade: str | None = None,
    desde: datetime | None = None,
    ate: datetime | None = None,
    _=Depends(pode_ver_relatorios),
):
    """Mesmos filtros do historico, em CSV."""
    alertas = service.historico(zona_id=zona_id, usuario=usuario, estado=estado, severidade=severidade, desde=desde, ate=ate)
    def iso(d: datetime | None) -> str:
        if d is None:
            return ""
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(BRASILIA).isoformat(timespec="seconds")

    linhas = [
        [iso(a.criado_em), a.estado, a.severidade, a.zona_id, a.epi, a.pessoa_id, a.alerta_id,
         a.reconhecido_por or "", iso(a.reconhecido_em), a.encerrado_por or "", iso(a.encerrado_em),
         a.motivo_encerramento or "", a.evidencia_url or ""]
        for a in alertas
    ]
    return _csv(linhas, _COLUNAS, "historico-a5.csv")


@router.get("/relatorio/{zona_id}")
def relatorio_por_zona(
    zona_id: str,
    desde: datetime | None = None,
    ate: datetime | None = None,
    _=Depends(pode_ver_relatorios),
):
    return service.relatorio_por_zona(zona_id, desde=desde, ate=ate)


@router.get("/relatorio/{zona_id}/exportar")
def exportar_relatorio(
    zona_id: str,
    desde: datetime | None = None,
    ate: datetime | None = None,
    _=Depends(pode_ver_relatorios),
):
    rel = service.relatorio_por_zona(zona_id, desde=desde, ate=ate)
    linhas = [["total", "", rel["total"]]]
    linhas += [["severidade", k, v] for k, v in sorted(rel["por_severidade"].items())]
    linhas += [["epi", k, v] for k, v in sorted(rel["por_epi"].items())]
    return _csv(linhas, ["dimensao", "valor", "violacoes"], f"relatorio-{zona_id}.csv")
