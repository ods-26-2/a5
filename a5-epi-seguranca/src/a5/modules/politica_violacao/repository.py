"""Persistencia das politicas (todas as versoes) e dos turnos (banco)."""
from sqlalchemy import func

from src.a5.db.session import sessao
from src.a5.db.tables import PoliticaRow, TurnoRow
from src.a5.modules.politica_violacao.models import EquipamentoExigido, PoliticaViolacao, Turno, Zona


def _para_modelo(r: PoliticaRow) -> PoliticaViolacao:
    return PoliticaViolacao(
        id=r.politica_id,
        versao=r.versao,
        zona=Zona(**r.zona),
        equipamentos_obrigatorios=[EquipamentoExigido(**e) for e in r.equipamentos],
        tempo_tolerancia_segundos=r.tempo_tolerancia_segundos,
        criada_em=r.criada_em,
    )


class PoliticaRepository:
    """Guarda todas as versoes; a vigente de uma zona e a ultima salva para ela."""

    def salvar(self, politica: PoliticaViolacao) -> PoliticaViolacao:
        with sessao() as s:
            s.add(PoliticaRow(
                politica_id=politica.id,
                versao=politica.versao,
                zona_id=politica.zona.id,
                zona=politica.zona.model_dump(mode="json"),
                equipamentos=[e.model_dump(mode="json") for e in politica.equipamentos_obrigatorios],
                tempo_tolerancia_segundos=politica.tempo_tolerancia_segundos,
                criada_em=politica.criada_em,
            ))
        return politica

    def proxima_versao(self, politica_id: str) -> int:
        with sessao() as s:
            atual = s.query(func.max(PoliticaRow.versao)).filter(PoliticaRow.politica_id == politica_id).scalar()
            return 1 + (atual or 0)

    def zona_da_politica(self, politica_id: str) -> str | None:
        with sessao() as s:
            return s.query(PoliticaRow.zona_id).filter(PoliticaRow.politica_id == politica_id).limit(1).scalar()

    def vigente(self, zona_id: str) -> PoliticaViolacao | None:
        versoes = self.versoes_da_zona(zona_id)
        return versoes[-1] if versoes else None

    def versoes_da_zona(self, zona_id: str) -> list[PoliticaViolacao]:
        with sessao() as s:
            linhas = s.query(PoliticaRow).filter(PoliticaRow.zona_id == zona_id).order_by(PoliticaRow.pk).all()
            return [_para_modelo(r) for r in linhas]

    def listar_vigentes(self) -> list[PoliticaViolacao]:
        with sessao() as s:
            por_zona: dict[str, PoliticaRow] = {}
            for r in s.query(PoliticaRow).order_by(PoliticaRow.pk):
                por_zona[r.zona_id] = r
            return [_para_modelo(r) for r in por_zona.values()]

    def adicionar_turno(self, turno: Turno) -> Turno:
        with sessao() as s:
            s.add(TurnoRow(zona_id=turno.zona_id, inicio=turno.inicio, fim=turno.fim))
        return turno

    def substituir_turnos(self, zona_id: str, turnos: list[Turno]) -> list[Turno]:
        with sessao() as s:
            s.query(TurnoRow).filter(TurnoRow.zona_id == zona_id).delete()
            s.add_all(TurnoRow(zona_id=zona_id, inicio=t.inicio, fim=t.fim) for t in turnos)
        return turnos

    def listar_turnos(self, zona_id: str) -> list[Turno]:
        with sessao() as s:
            linhas = s.query(TurnoRow).filter(TurnoRow.zona_id == zona_id).order_by(TurnoRow.pk).all()
            return [Turno(zona_id=r.zona_id, inicio=r.inicio, fim=r.fim) for r in linhas]


_repo_singleton = PoliticaRepository()


def get_politica_repository() -> PoliticaRepository:
    return _repo_singleton
