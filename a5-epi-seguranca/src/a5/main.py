"""Ponto de entrada do backend do A5 (FastAPI)."""
import logging
import sys
import threading
import time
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

def _configurar_log() -> None:
    """Logs do A5 (a5.*) no nivel de A5_LOG_LEVEL, na saida padrao (`docker compose logs backend`). Horario em UTC
    (ISO 8601 com Z), como pede o roteiro de teste das aplicacoes; o barramento poe message_id e correlation_id."""
    from src.a5.config import settings

    log = logging.getLogger("a5")
    if not log.handlers:
        h = logging.StreamHandler(sys.stdout)
        fmt = logging.Formatter("%(asctime)s.%(msecs)03dZ %(levelname)s %(name)s: %(message)s", "%Y-%m-%dT%H:%M:%S")
        fmt.converter = time.gmtime
        h.setFormatter(fmt)
        log.addHandler(h)
        log.propagate = False
    log.setLevel(settings.log_level.upper())


_configurar_log()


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
    parar = threading.Event()
    if bus is None:
        PublicacaoService().sincronizar()  # mocks: imediato, nada a esperar
    else:
        bus.iniciar()  # consumidor do Kafka
        # Com Kafka, publicar pode esperar reply (S2): roda em segundo plano para a API subir na hora.
        threading.Thread(target=_publicacao_em_segundo_plano, args=(parar,), name="a5-publicacao", daemon=True).start()
    yield
    parar.set()
    from src.a5.modules.publicacao.service import acordar_publicacao

    acordar_publicacao.set()  # tira o laco de segundo plano da espera
    if bus is not None:
        bus.parar()


def _publicacao_em_segundo_plano(parar: threading.Event) -> None:
    """Partida com Kafka: publica o que mudou, reanuncia as versoes vigentes e, a cada A5_RESINCRONIZAR_S,
    tenta de novo o que falhou (o que ja foi entregue nao e reenviado). A cada A5_REANUNCIAR_A_CADA_S repete os
    anuncios: o broker da nuvem apaga ods.artifact.published em ~1 dia e quem sobe depois ficaria sem eles."""
    from src.a5.config import settings
    from src.a5.modules.publicacao.service import PublicacaoService

    from src.a5.modules.publicacao.service import acordar_publicacao

    log = logging.getLogger("a5.publicacao")
    servico = PublicacaoService()
    primeira = True
    ultimo_anuncio = time.monotonic()
    while not parar.is_set():
        acordar_publicacao.clear()
        try:
            r = servico.sincronizar(incluir_regras=True)
            if r["enviados"] or r["erros"]:
                log.info("publicacao: enviados=%s erros=%s pendentes=%s", r["enviados"], r["erros"], r["pendentes"])
            periodico = (settings.reanunciar_a_cada_s > 0
                         and time.monotonic() - ultimo_anuncio >= settings.reanunciar_a_cada_s)
            if (primeira and settings.reanunciar_na_partida) or periodico:
                log.info("reanuncio%s: %s", " na partida" if primeira else "", servico.reanunciar())
                ultimo_anuncio = time.monotonic()
            primeira = False
        except Exception:  # broker fora: tenta de novo no proximo ciclo
            log.exception("falha ao publicar artefatos")
        # Dorme ate o proximo ciclo ou ate uma rota da API pedir (ex.: politica salva com RULES pendente).
        acordar_publicacao.wait(settings.resincronizar_s if settings.resincronizar_s > 0 else None)


app = FastAPI(
    lifespan=lifespan,
    title="A5 · EPI - Segurança",
    description="Backend do componente A5 (Squad VER-3, ODS 2026/2 v6). "
    "Com A5_BUS=kafka fala com S1, S2, I9, S3 e S4 pelo Kafka da nuvem; P6 e I3 sao mock.",
    version="0.1.0",
)

@app.exception_handler(ErroDoBarramento)
async def _barramento_fora(_, exc: ErroDoBarramento):
    """Broker fora ou sem resposta: 504 se foi falta de reply, 503 nos demais casos."""
    status = 504 if isinstance(exc, TempoEsgotado) else 503
    logging.getLogger("a5.bus").warning("requisicao recusada por falha do barramento: %s", exc)
    detalhe = ("Um dos sistemas integrados não respondeu a tempo. Tente de novo em instantes."
               if status == 504 else "Não foi possível falar com os sistemas integrados agora. Tente de novo em instantes.")
    return JSONResponse(status_code=status, content={"detail": detalhe, "tecnico": f"Barramento: {exc}"})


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
