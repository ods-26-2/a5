"""Dados iniciais do catalogo global de EPIs (so entram se a tabela estiver vazia)."""

EPIS_INICIAIS = [
    ("capacete", "Capacete", ["capacete", "helmet", "hard hat"]),
    ("colete", "Colete refletivo", ["colete", "vest", "safety vest"]),
    ("luvas", "Luvas", ["luva", "luvas", "glove", "gloves"]),
    ("oculos", "Oculos de protecao", ["oculos", "glasses", "goggles"]),
    ("mascara", "Mascara", ["mascara", "mask"]),
    ("protetor_auricular", "Protetor auricular", ["protetor auricular", "earmuffs"]),
    ("bota", "Bota de seguranca", ["bota", "boot", "boots"]),
]


def semear_epis() -> None:
    from src.a5.db.session import sessao
    from src.a5.db.tables import EpiRow

    with sessao() as s:
        if s.query(EpiRow).count() == 0:
            s.add_all(EpiRow(id=i, nome=n, aliases=a, ativo=True) for i, n, a in EPIS_INICIAIS)


def semear_rotas() -> None:
    """Rota inicial do ROUTING (so entra se a tabela estiver vazia)."""
    from src.a5.db.session import sessao
    from src.a5.db.tables import RotaAlertaRow
    from src.a5.modules.politica_violacao.routing import PADRAO

    with sessao() as s:
        if s.query(RotaAlertaRow).count() == 0:
            s.add(RotaAlertaRow(
                status="ROTA", severidade=PADRAO["severity"],
                destinatarios=list(PADRAO["recipients"]), canais=list(PADRAO["channels"]),
            ))
