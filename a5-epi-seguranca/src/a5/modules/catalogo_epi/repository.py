"""Persistencia do catalogo global de EPIs e das entradas por zona (banco)."""
from src.a5.db.session import sessao
from src.a5.db.tables import CatalogoEntradaRow, EpiRow
from src.a5.modules.catalogo_epi.models import CatalogoEntrada, EPI


def _epi(r: EpiRow) -> EPI:
    return EPI(id=r.id, nome=r.nome, ativo=r.ativo, aliases=list(r.aliases or []))


def _entrada(r: CatalogoEntradaRow) -> CatalogoEntrada:
    return CatalogoEntrada(id=str(r.pk), zona_id=r.zona_id, epi_id=r.epi_id, ativo=r.ativo)


class CatalogoRepository:
    def listar_epis(self) -> list[EPI]:
        with sessao() as s:
            return [_epi(r) for r in s.query(EpiRow).order_by(EpiRow.nome)]

    def buscar_epi(self, epi_id: str) -> EPI | None:
        with sessao() as s:
            r = s.get(EpiRow, epi_id)
            return _epi(r) if r else None

    def salvar_epi(self, epi: EPI) -> EPI:
        with sessao() as s:
            r = s.get(EpiRow, epi.id) or EpiRow(id=epi.id)
            r.nome, r.ativo, r.aliases = epi.nome, epi.ativo, list(epi.aliases)
            s.merge(r)
        return epi

    def listar_por_zona(self, zona_id: str) -> list[CatalogoEntrada]:
        with sessao() as s:
            linhas = (
                s.query(CatalogoEntradaRow)
                .filter(CatalogoEntradaRow.zona_id == zona_id, CatalogoEntradaRow.ativo.is_(True))
                .order_by(CatalogoEntradaRow.pk)
            )
            return [_entrada(r) for r in linhas]

    def adicionar(self, zona_id: str, epi_id: str) -> CatalogoEntrada:
        with sessao() as s:
            r = CatalogoEntradaRow(zona_id=zona_id, epi_id=epi_id, ativo=True)
            s.add(r)
            s.flush()
            return _entrada(r)

    def buscar_entrada(self, entrada_id: str) -> CatalogoEntrada | None:
        with sessao() as s:
            r = s.get(CatalogoEntradaRow, int(entrada_id)) if entrada_id.isdigit() else None
            return _entrada(r) if r else None

    def desativar(self, entrada_id: str) -> bool:
        with sessao() as s:
            r = s.get(CatalogoEntradaRow, int(entrada_id)) if entrada_id.isdigit() else None
            if r is None:
                return False
            r.ativo = False
            return True


_repo_singleton = CatalogoRepository()


def get_catalogo_repository() -> CatalogoRepository:
    return _repo_singleton
