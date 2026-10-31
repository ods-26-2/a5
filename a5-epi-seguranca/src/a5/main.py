"""Ponto de entrada do backend do A5 (FastAPI)."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from src.a5.integrations.bus import ErroDoBarramento, TempoEsgotado

from src.a5.api import (
    acessos,
    alertas,
    cameras,
    catalogo,
    historico,
    integracoes,
    monitoramento,
    politica,
    severidade,
    supervisao,
    registro,
    zonas,
)

@asynccontextmanager
async def lifespan(_: FastAPI):
    """Cria as tabelas, garante o catalogo/usuarios iniciais e publica o que ainda nao foi enviado."""
    from src.a5.auth.service import get_auth_service
    from src.a5.db.session import init_db
    from src.a5.modules.publicacao.service import PublicacaoService

    from src.a5.integrations.bus import get_bus

    init_db()
    get_auth_service()
    bus = get_bus()
    if bus is not None:
        bus.iniciar()  # consumidor do Kafka (so com A5_BUS=kafka)
    try:
        PublicacaoService().sincronizar()
    except ErroDoBarramento as exc:  # broker fora na partida: o A5 sobe e /integracoes/sincronizar tenta de novo
        logging.getLogger("a5").error("nao foi possivel publicar na partida: %s", exc)
    yield
    if bus is not None:
        bus.parar()


app = FastAPI(
    lifespan=lifespan,
    title="A5 · EPI - Segurança",
    description="Backend do componente A5 (Squad VER-3, ODS 2026/2 v6). "
    "Componentes P6, S1, S2, I9, S3 e S4 estao mockados em src/a5/integrations/.",
    version="0.1.0",
)

@app.exception_handler(ErroDoBarramento)
async def _barramento_fora(_, exc: ErroDoBarramento):
    """Broker fora ou sem resposta: 504 se foi falta de reply, 503 nos demais casos."""
    status = 504 if isinstance(exc, TempoEsgotado) else 503
    return JSONResponse(status_code=status, content={"detail": f"Barramento: {exc}"})


app.include_router(acessos.router)
app.include_router(cameras.router)
app.include_router(zonas.router)
app.include_router(catalogo.router)
app.include_router(politica.router)
app.include_router(severidade.router)
app.include_router(alertas.router)
app.include_router(supervisao.router)
app.include_router(historico.router)
app.include_router(monitoramento.router)
app.include_router(integracoes.router)
app.include_router(registro.router)


@app.get("/health", tags=["saude"])
def health():
    """RF13 - status agregado do A5 e das dependencias externas mockadas."""
    from src.a5.integrations.health import check_dependencies

    return check_dependencies()
