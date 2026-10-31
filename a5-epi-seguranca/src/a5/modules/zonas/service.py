"""
Modulo Zonas.

Cadastro das zonas monitoradas (id, nome, camera, poligono). Cada zona pertence a
exatamente UMA camera do P6, e cada camera atende no maximo UMA zona ativa. A
politica de violacao (RF2) referencia uma zona cadastrada e guarda um retrato
completo dela (camera, resolucao e coordenadas) a cada versao.

Camera ocupada: so zonas ATIVAS seguram a camera. Desativar libera; reativar exige
que a camera ainda esteja livre.
"""
from datetime import datetime, timezone

from src.a5.integrations.p6_client import CameraP6, P6Client, get_p6_client
from src.a5.modules.zonas.models import AtualizarZona, NovaZona, ZonaCadastro
from src.a5.modules.zonas.repository import ZonaRepository, get_zona_repository


class CameraInvalida(ValueError):
    """A camera nao existe no P6 ou nao pode ser trocada."""


class CameraOcupada(ValueError):
    """A camera ja pertence a outra zona ativa."""


def _agora() -> datetime:
    return datetime.now(timezone.utc)


class ZonaService:
    def __init__(self, repo: ZonaRepository | None = None, p6: P6Client | None = None):
        self._repo = repo or get_zona_repository()
        self._p6 = p6 or get_p6_client()

    # ---- cameras -------------------------------------------------------------

    def camera(self, camera_id: str) -> CameraP6 | None:
        return next((c for c in self._p6.listar_cameras() if c.id == camera_id), None)

    def zona_da_camera(self, camera_id: str, exceto: str | None = None) -> ZonaCadastro | None:
        """Zona ativa que segura a camera (ignora `exceto`, util ao reativar/editar)."""
        return next(
            (z for z in self._repo.listar() if z.ativa and z.camera_id == camera_id and z.id != exceto),
            None,
        )

    # ---- zonas ---------------------------------------------------------------

    def listar(self, incluir_inativas: bool = False) -> list[ZonaCadastro]:
        return [z for z in self._repo.listar() if incluir_inativas or z.ativa]

    def obter(self, zona_id: str) -> ZonaCadastro | None:
        return self._repo.buscar(zona_id)

    def obter_ativa(self, zona_id: str) -> ZonaCadastro:
        zona = self._repo.buscar(zona_id)
        if zona is None:
            raise ValueError(f"A zona '{zona_id}' nao esta cadastrada: cadastre-a em Zonas antes de definir a politica.")
        if not zona.ativa:
            raise ValueError(f"A zona '{zona_id}' esta desativada.")
        return zona

    def criar(self, nova: NovaZona) -> ZonaCadastro:
        existente = self._repo.buscar(nova.id)
        if existente:
            dica = " (esta desativada: reative-a em vez de criar outra)" if not existente.ativa else ""
            raise ValueError(f"A zona '{nova.id}' ja existe{dica}.")
        if self.camera(nova.camera_id) is None:
            raise CameraInvalida(f"A camera '{nova.camera_id}' nao existe no P6.")
        dona = self.zona_da_camera(nova.camera_id)
        if dona is not None:
            raise CameraOcupada(f"A camera '{nova.camera_id}' ja pertence a zona '{dona.id}'.")
        return self._repo.salvar(ZonaCadastro(**nova.model_dump(), atualizada_em=_agora()))

    def atualizar(self, zona_id: str, dados: AtualizarZona) -> ZonaCadastro:
        zona = self._repo.buscar(zona_id)
        if zona is None:
            raise LookupError(f"Zona '{zona_id}' nao encontrada.")
        if dados.camera_id is not None and dados.camera_id != zona.camera_id:
            raise CameraInvalida("A camera de uma zona nao muda: crie outra zona para outra camera.")
        if dados.ativa and not zona.ativa:
            dona = self.zona_da_camera(zona.camera_id, exceto=zona_id)
            if dona is not None:
                raise CameraOcupada(
                    f"Nao da para reativar: a camera '{zona.camera_id}' ja pertence a zona '{dona.id}'."
                )
        campos = dados.model_dump(exclude_unset=True)
        campos.pop("camera_id", None)
        campos = {k: v for k, v in campos.items() if v is not None or k in ("nome", "descricao")}
        if "poligono" in dados.model_fields_set and dados.poligono is not None:
            campos["poligono"] = dados.poligono
        novo = zona.model_copy(update={**campos, "atualizada_em": _agora()})
        return self._repo.salvar(novo)

    def apagar(self, zona_id: str) -> None:
        """Remove o cadastro de vez. Quem chama garante que nao ha politica nem historico."""
        if not self._repo.remover(zona_id):
            raise LookupError(f"Zona '{zona_id}' nao encontrada.")

    def desativar(self, zona_id: str) -> ZonaCadastro:
        return self.atualizar(zona_id, AtualizarZona(ativa=False))
