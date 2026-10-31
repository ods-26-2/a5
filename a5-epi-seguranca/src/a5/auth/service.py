"""
RF9 - usuarios, login e sessoes (guardados no banco).

Senhas ficam como hash PBKDF2 com sal. Sessoes sao tokens aleatorios com validade.
E simples de proposito: trocar por SSO/Supabase Auth mantendo `identidade()` e
`exigir_papel()` (auth/deps.py) como unica porta de entrada na API.
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from src.a5.auth.models import AtualizarUsuario, NovoUsuario, Usuario
from src.a5.auth.permissions import Papel
from src.a5.db.session import sessao
from src.a5.db.tables import SessaoRow, UsuarioRow

_ITERACOES = 120_000
VALIDADE_SESSAO = timedelta(hours=8)


def _hash(senha: str, sal: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", senha.encode(), sal, _ITERACOES).hex()


class AuthService:
    """Usuarios e sessoes guardados no banco (tabelas `usuarios` e `sessoes`)."""

    @staticmethod
    def _usuario(r: UsuarioRow) -> Usuario:
        return Usuario(id=r.id, nome=r.nome, papel=Papel(r.papel), ativo=r.ativo)

    # --- usuarios ---
    def listar(self) -> list[Usuario]:
        with sessao() as s:
            return [self._usuario(r) for r in s.query(UsuarioRow).order_by(UsuarioRow.id)]

    def obter(self, usuario_id: str) -> Usuario | None:
        with sessao() as s:
            r = s.get(UsuarioRow, usuario_id)
            return self._usuario(r) if r else None

    @staticmethod
    def _definir_senha(r: UsuarioRow, senha: str) -> None:
        if len(senha) < 4:
            raise ValueError("A senha precisa de pelo menos 4 caracteres.")
        sal = secrets.token_bytes(16)
        r.senha_sal, r.senha_hash = sal, _hash(senha, sal)

    def cadastrar(self, novo: NovoUsuario) -> Usuario:
        with sessao() as s:
            if s.get(UsuarioRow, novo.id) is not None:
                raise ValueError(f"O usuario '{novo.id}' ja existe.")
            r = UsuarioRow(id=novo.id, nome=novo.nome, papel=novo.papel.value, ativo=True)
            if novo.senha is not None:
                self._definir_senha(r, novo.senha)
            s.add(r)
            return self._usuario(r)

    def atualizar(self, usuario_id: str, dados: AtualizarUsuario) -> Usuario:
        with sessao() as s:
            r = s.get(UsuarioRow, usuario_id)
            if r is None:
                raise LookupError(f"Usuario '{usuario_id}' nao encontrado.")
            atual = self._usuario(r)
            campos = dados.model_dump(exclude_none=True, exclude={"senha"})
            novo = atual.model_copy(update=campos)
            if atual.papel == Papel.ADMINISTRADOR and (
                novo.papel != Papel.ADMINISTRADOR or not novo.ativo
            ):
                outros = (
                    s.query(UsuarioRow)
                    .filter(
                        UsuarioRow.id != usuario_id,
                        UsuarioRow.papel == Papel.ADMINISTRADOR.value,
                        UsuarioRow.ativo.is_(True),
                    )
                    .count()
                )
                if not outros:
                    raise ValueError("Precisa existir pelo menos um administrador ativo.")
            if dados.senha is not None:
                self._definir_senha(r, dados.senha)
            r.nome, r.papel, r.ativo = novo.nome, novo.papel.value, novo.ativo
            if not novo.ativo:
                s.query(SessaoRow).filter(SessaoRow.usuario_id == usuario_id).delete()
            return novo

    # --- sessoes ---
    def login(self, usuario_id: str, senha: str) -> tuple[str, Usuario] | None:
        with sessao() as s:
            r = s.get(UsuarioRow, usuario_id)
            if r is None or r.senha_hash is None or not r.ativo:
                return None
            if not hmac.compare_digest(_hash(senha, r.senha_sal), r.senha_hash):
                return None
            token = secrets.token_urlsafe(32)
            s.add(SessaoRow(token=token, usuario_id=usuario_id, expira_em=datetime.now(timezone.utc) + VALIDADE_SESSAO))
            return token, self._usuario(r)

    def usuario_do_token(self, token: str) -> Usuario | None:
        with sessao() as s:
            sess = s.get(SessaoRow, token)
            if sess is None:
                return None
            r = s.get(UsuarioRow, sess.usuario_id)
            if sess.expira_em < datetime.now(timezone.utc) or r is None or not r.ativo:
                s.delete(sess)
                return None
            return self._usuario(r)

    def logout(self, token: str) -> None:
        with sessao() as s:
            sess = s.get(SessaoRow, token)
            if sess is not None:
                s.delete(sess)


_auth_singleton: AuthService | None = None


def get_auth_service() -> AuthService:
    global _auth_singleton
    if _auth_singleton is None:
        _auth_singleton = AuthService()
        _semear(_auth_singleton)
    return _auth_singleton


def _semear(auth: AuthService) -> None:
    """Usuarios iniciais. Em desenvolvimento cria um de cada papel (senha = id + '123');
    fora dele, so o administrador, e a senha vem de A5_ADMIN_SENHA."""
    from src.a5.config import settings

    if settings.env == "development":
        for papel in Papel:
            if auth.obter(papel.value) is not None:
                continue
            auth.cadastrar(NovoUsuario(
                id=papel.value, nome=papel.value.capitalize(), papel=papel,
                senha=(settings.admin_senha or "admin123") if papel == Papel.ADMINISTRADOR else f"{papel.value}123",
            ))
    elif settings.admin_senha and auth.obter("administrador") is None:
        auth.cadastrar(NovoUsuario(
            id="administrador", nome="Administrador", papel=Papel.ADMINISTRADOR,
            senha=settings.admin_senha,
        ))
