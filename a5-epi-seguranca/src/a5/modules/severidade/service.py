"""
Modulo Severidade dos alertas.

O A5 define, para cada situacao do evento de EPI (violacao CONFIRMADA ou DUVIDA), qual a severidade,
quem recebe e por quais canais. Isso vai ao S3 no artefato ROUTING; o S3 e quem CALCULA a severidade
de cada alerta, aplicando a rota ao evento consolidado que recebe do S2.

Regras: ha ao menos um destinatario (role:<papel> de um papel que existe) e um canal. O S3 aceita uma
rota por tipo de evento: a severidade e unica, e o A5 so escolhe se a duvida tambem gera alerta.
"""
from src.a5.auth.permissions import Papel
from src.a5.modules.politica_violacao.routing import rota_6c
from src.a5.modules.severidade.models import AtualizarRota, RotaAlerta, RotaSalva
from src.a5.modules.severidade.repository import SeveridadeRepository, get_severidade_repository

_PAPEIS = {p.value for p in Papel}


class SeveridadeService:
    def __init__(self, repo: SeveridadeRepository | None = None, publicacao=None):
        self._repo = repo or get_severidade_repository()
        self._publicacao = publicacao

    def obter(self) -> RotaAlerta:
        return self._repo.obter()

    def routes_6c(self) -> list[dict]:
        """`routes[]` do ROUTING: uma so, pois o S3 aceita uma rota por event_type."""
        r = self._repo.obter()
        return [rota_6c(r.severidade, r.destinatarios, r.canais, r.incluir_duvida)]

    def atualizar(self, dados: AtualizarRota, usuario_id: str | None = None) -> RotaSalva:
        atual = self._repo.obter()
        nova = atual.model_copy(update={k: v for k, v in dados.model_dump(exclude_unset=True).items() if v is not None})
        self._validar(nova)
        salva = self._repo.salvar(nova, usuario_id)
        resultado = self._publicador().sincronizar()
        erro = resultado["erros"].get("routing-a5")
        return RotaSalva(**salva.model_dump(), publicado=erro is None, erro_publicacao=erro)

    @staticmethod
    def _validar(rota: RotaAlerta) -> None:
        if not rota.destinatarios:
            raise ValueError("Informe ao menos um destinatário.")
        for d in rota.destinatarios:
            papel = d.removeprefix("role:") if d.startswith("role:") else None
            if papel not in _PAPEIS:
                raise ValueError(f"Destinatário inválido: '{d}'. Use role:<papel> com um destes papéis: {', '.join(sorted(_PAPEIS))}.")
        if len(set(rota.destinatarios)) != len(rota.destinatarios):
            raise ValueError("Destinatários repetidos.")
        if not rota.canais:
            raise ValueError("Informe ao menos um canal.")

    def _publicador(self):
        if self._publicacao is None:
            from src.a5.modules.publicacao.service import PublicacaoService  # evita import circular

            self._publicacao = PublicacaoService()
        return self._publicacao
