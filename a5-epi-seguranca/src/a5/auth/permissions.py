"""
RF9 - Perfis de acesso (Operador, Supervisor, Auditor) com permissoes granulares.

Comeca simples (enum + funcoes puras) de proposito: e facil de testar e de trocar
por um esquema mais robusto (RBAC com banco) depois, sem afetar quem ja usa
`usuario_pode_desligar_alarme` etc.
"""
from enum import Enum


class Papel(str, Enum):
    OPERADOR = "operador"
    SUPERVISOR = "supervisor"
    AUDITOR = "auditor"
    ADMINISTRADOR = "administrador"


# RF6 - desligamento manual restrito a "profissional competente".
PAPEIS_QUE_PODEM_DESLIGAR_ALARME = {Papel.SUPERVISOR, Papel.ADMINISTRADOR}


def usuario_pode_desligar_alarme(papel: Papel) -> bool:
    return papel in PAPEIS_QUE_PODEM_DESLIGAR_ALARME


def usuario_pode_ver_relatorios(papel: Papel) -> bool:
    return papel in {Papel.SUPERVISOR, Papel.AUDITOR, Papel.ADMINISTRADOR}


def usuario_pode_configurar_politica(papel: Papel) -> bool:
    return papel in {Papel.SUPERVISOR, Papel.ADMINISTRADOR}


# Quem pode agir sobre um alerta no S3 (vira o arquivo de permissoes que o A5 entrega ao S3).
PAPEIS_QUE_PODEM_RECONHECER = {Papel.OPERADOR, Papel.SUPERVISOR, Papel.ADMINISTRADOR}
PAPEIS_QUE_PODEM_SILENCIAR = {Papel.OPERADOR, Papel.SUPERVISOR, Papel.ADMINISTRADOR}


def permissoes_s3(usuarios) -> dict:
    """Arquivo de permissoes do S3 (contrato de 30/10, secao 5): `members` diz quem esta em cada role:
    e `actions` quem pode ACKNOWLEDGE, MUTE e CLOSE. So usuarios ativos entram."""
    def roles(papeis):
        return [f"role:{p.value}" for p in Papel if p in papeis]

    members = {}
    for p in Papel:
        ids = [f"user:{u.id}" for u in usuarios if u.ativo and u.papel == p]
        if ids:
            members[f"role:{p.value}"] = ids
    return {
        "members": members,
        "actions": {
            "ACKNOWLEDGE": roles(PAPEIS_QUE_PODEM_RECONHECER),
            "MUTE": roles(PAPEIS_QUE_PODEM_SILENCIAR),
            "CLOSE": roles(PAPEIS_QUE_PODEM_DESLIGAR_ALARME),
        },
    }
