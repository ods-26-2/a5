"""RF13 - status de conexao: banco, P6, S3, S4 e os destinos de saida (S1, S2, I9), hoje mockados."""
from src.a5.integrations.p6_client import get_p6_client
from src.a5.integrations.s3_client import get_s3_client
from src.a5.integrations.s4_client import get_s4_client


def check_dependencies() -> dict:
    status = {"a5": "ok"}

    try:
        get_s3_client().listar_alertas()
        status["s3"] = "ok"
    except Exception as exc:  # pragma: no cover
        status["s3"] = f"erro: {exc}"

    try:
        p6 = get_p6_client()
        n = len(p6.listar_cameras())
        status["p6"] = f"ok ({'kafka' if type(p6).__name__ == 'P6ClientKafka' else 'mock'}, {n} camera(s))"
    except Exception as exc:  # pragma: no cover
        status["p6"] = f"erro: {exc}"

    try:
        from src.a5.integrations.i3_client import get_i3_client

        i3 = get_i3_client()
        i3.obter_calibracao("cam-galpao")
        status["i3"] = f"ok ({'kafka' if type(i3).__name__ == 'I3ClientKafka' else 'mock'})"
    except Exception as exc:  # pragma: no cover
        status["i3"] = f"erro: {exc}"

    try:
        from sqlalchemy import text

        from src.a5.db.session import sessao

        with sessao() as s:
            s.execute(text("select 1"))
        status["banco"] = "ok"
    except Exception as exc:  # pragma: no cover
        status["banco"] = f"erro: {exc}"

    from src.a5.integrations.bus import get_bus

    bus = get_bus()
    if bus is not None:
        status["barramento"] = bus.saude()
        return status
    for destino in ("s1", "s2", "i9"):
        status[destino] = "ok (mock: so recebe, nao verifica handshake)"
    status["s4"] = "ok (mock nao verifica handshake)"
    return status
