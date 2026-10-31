from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Severidade = Literal["HIGH", "MEDIUM", "LOW"]
Canal = Literal["SOUND", "SCREEN", "PUSH"]


class RotaAlerta(BaseModel):
    """Como o S3 deve tratar um evento de EPI. O A5 define; o S3 calcula e aplica (uma rota por tipo de evento)."""
    severidade: Severidade
    destinatarios: list[str]  # role:<papel>
    canais: list[Canal]
    incluir_duvida: bool = False  # True: evento em duvida (UNCERTAIN) tambem gera alerta, com esta severidade
    atualizada_em: datetime | None = None
    atualizada_por: str | None = None


class AtualizarRota(BaseModel):
    """Campos ausentes ficam como estao."""
    severidade: Severidade | None = None
    destinatarios: list[str] | None = None
    canais: list[Canal] | None = None
    incluir_duvida: bool | None = None


class RotaSalva(RotaAlerta):
    publicado: bool  # False = salva, mas o envio ao S3 falhou; /integracoes/sincronizar tenta de novo
    erro_publicacao: str | None = None
