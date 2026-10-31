"""Persistencia do cadastro de zonas (banco)."""
from src.a5.db.session import sessao
from src.a5.db.tables import ZonaRow
from src.a5.modules.politica_violacao.models import Ponto
from src.a5.modules.zonas.models import ZonaCadastro


def _para_modelo(r: ZonaRow) -> ZonaCadastro:
    return ZonaCadastro(
        id=r.id, nome=r.nome, descricao=r.descricao, camera_id=r.camera_id,
        espaco_coordenadas=r.espaco_coordenadas, poligono=[Ponto(**p) for p in r.poligono],
        ativa=r.ativa, atualizada_em=r.atualizada_em,
    )


class ZonaRepository:
    def listar(self) -> list[ZonaCadastro]:
        with sessao() as s:
            return [_para_modelo(r) for r in s.query(ZonaRow).order_by(ZonaRow.id)]

    def buscar(self, zona_id: str) -> ZonaCadastro | None:
        with sessao() as s:
            r = s.get(ZonaRow, zona_id)
            return _para_modelo(r) if r else None

    def remover(self, zona_id: str) -> bool:
        with sessao() as s:
            r = s.get(ZonaRow, zona_id)
            if r is None:
                return False
            s.delete(r)
            return True

    def salvar(self, zona: ZonaCadastro) -> ZonaCadastro:
        with sessao() as s:
            r = s.get(ZonaRow, zona.id) or ZonaRow(id=zona.id)
            r.nome, r.descricao, r.camera_id = zona.nome, zona.descricao, zona.camera_id
            r.espaco_coordenadas = zona.espaco_coordenadas
            r.poligono = [p.model_dump() for p in zona.poligono]
            r.ativa, r.atualizada_em = zona.ativa, zona.atualizada_em
            s.merge(r)
        return zona


_repo_singleton = ZonaRepository()


def get_zona_repository() -> ZonaRepository:
    return _repo_singleton
