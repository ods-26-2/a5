"""
Artefato ROUTING do A5 (6c, secao 8): como o S3 transforma eventos em alertas.

Dono: A5; consome: S3. O A5 DEFINE aqui a severidade, os destinatarios e os canais; o S3 CALCULA a
severidade de cada alerta aplicando estas rotas ao evento consolidado que recebe do S2.

O 6c so tem HIGH/MEDIUM/LOW (nao existe "critica") e o canal SOUND, que o A5 exige (quem deve
reagir nao esta olhando a tela). A rota casa por `event_type` + `min_status`: o 6c nao tem chave
por EPI ou zona, e o S3 aceita uma rota por `event_type` (contrato do S3 de 30/10): a severidade e unica
para o tipo de evento. O que o supervisor edita (modules/severidade) e severidade, destinatarios, canais
e se a duvida tambem gera alerta; o texto abaixo e fixo.

>>> O registro de artefatos (B5) nao existe: `uri` e fabricada (ver A5_REGISTRY_BASE_URL). <<<
"""
import hashlib
import json
from datetime import datetime, timezone

from src.a5.config import settings

EVENT_TYPE = "PPE_NON_COMPLIANT"

# Texto da rota (modelo {campo} preenchido pelo S3 com os campos do evento).
# O S3 aceita UMA rota por event_type: o texto e a severidade valem para confirmado e duvida.
MODELO = {
    "title": "EPI ausente: {equipment_item}",
    "message": "Pessoa sem {equipment_item} em {zone_id} há {duration_s} s",
    "capture": True,
}

# Valores iniciais (a confirmar com a equipe de segurança do cliente).
PADRAO = {
    "severity": "HIGH",
    "recipients": ["role:supervisor", "role:operador"],
    "channels": ["SOUND", "SCREEN", "PUSH"],
    "incluir_duvida": False,  # min_status CONFIRMED: so violacao confirmada vira alerta
}

ORDEM_SEVERIDADE = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}


def rota_6c(severity: str, recipients: list[str], channels: list[str], incluir_duvida: bool = False) -> dict:
    """A unica entrada de `routes[]` do A5 no formato do 6c. `min_status` UNCERTAIN faz o S3 criar
    alerta tambem para evento em duvida (com a mesma severidade); CONFIRMED so para confirmado."""
    return {
        "event_type": EVENT_TYPE,
        "min_status": "UNCERTAIN" if incluir_duvida else "CONFIRMED",
        "severity": severity,
        "recipients": list(recipients),
        "channels": list(channels),
        **MODELO,
    }


def montar_routing(routes: list[dict], versao: int = 1) -> dict:
    conteudo = {"routes": routes}
    corpo = json.dumps(conteudo, sort_keys=True, ensure_ascii=False).encode()
    return {
        "artifact": {
            "artifact_id": "routing-a5",
            "artifact_version": f"routing-a5-{versao}",
            "kind": "ROUTING",
            "owner": "A5",
            "uri": f"{settings.registry_base_url.rstrip('/')}/routing-a5/{versao}",
            "hash_sha256": hashlib.sha256(corpo).hexdigest(),
            "valid_from": datetime.now(timezone.utc).isoformat(),
            "schema_version": "1.0",
        },
        "content": conteudo,
    }
