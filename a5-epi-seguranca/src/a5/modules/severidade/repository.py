"""Persistencia da rota de alerta (severidade, destinatarios, canais) no banco."""
from datetime import datetime, timezone

from src.a5.db.session import sessao
from src.a5.db.tables import AjusteRow, RotaAlertaRow
from src.a5.modules.severidade.models import RotaAlerta

_CHAVE_DUVIDA = "incluir_duvida"


class SeveridadeRepository:
    def obter(self) -> RotaAlerta:
        with sessao() as s:
            r = s.get(RotaAlertaRow, "ROTA")
            aj = s.get(AjusteRow, _CHAVE_DUVIDA)
            return RotaAlerta(
                severidade=r.severidade, destinatarios=list(r.destinatarios), canais=list(r.canais),
                incluir_duvida=bool(aj.valor.get("valor")) if aj else False,
                atualizada_em=r.atualizada_em, atualizada_por=r.atualizada_por,
            )

    def salvar(self, rota: RotaAlerta, por: str | None) -> RotaAlerta:
        with sessao() as s:
            r = s.get(RotaAlertaRow, "ROTA") or RotaAlertaRow(status="ROTA")
            r.severidade, r.destinatarios, r.canais = rota.severidade, list(rota.destinatarios), list(rota.canais)
            r.atualizada_em, r.atualizada_por = datetime.now(timezone.utc), por
            s.merge(r)
            s.merge(AjusteRow(chave=_CHAVE_DUVIDA, valor={"valor": rota.incluir_duvida}))
        return self.obter()


def get_severidade_repository() -> SeveridadeRepository:
    return SeveridadeRepository()
