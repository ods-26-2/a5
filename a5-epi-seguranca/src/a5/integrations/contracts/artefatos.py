"""
Artefatos que o A5 publica (arquitetura 6c, secao 8) e o descritor de `ods.artifact.published`.

  A5 -> S1  ZONES        poligonos das zonas em METROS (homografia do I3) ou, sem calibracao, PIXELS
  A5 -> S2  RULES        regras de violacao (tambem por `ods.s2.rules.command`)
  A5 -> I9  PPE_CATALOG  itens de EPI e exigencia por zona
  A5 -> S3  ROUTING      severidade (definida pelo A5; o S3 calcula), destinatarios e canais

Os formatos seguem o 6c. Onde o A5 decidiu nao enviar um campo que o 6c lista (o body_part no catalogo,
o filtro `class`), isso esta marcado no campo e em docs/contratos.md.
"""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DescritorArtefato(BaseModel):
    """Payload de ods.artifact.published."""
    artifact_id: str
    artifact_version: str
    kind: str  # ZONES | RULES | PPE_CATALOG | ROUTING
    owner: str = "A5"
    uri: str  # sem registro real (B5): registry://a5/<artifact_id>/<n>, ou o endpoint /registro do A5 se A5_REGISTRY_BASE_URL estiver definido
    hash_sha256: str
    valid_from: datetime
    schema_version: str = "1.0"


# ---- ZONES (A5 -> S1) -----------------------------------------------------------------

class ZonaS1(BaseModel):
    zone_id: str
    name: str
    # [[x, y]], >= 3 pontos. Em METERS: metros no plano do chao de `space_id` (pela homografia do I3);
    # em PIXELS: pixels do quadro bruto. Quadro inteiro = 4 cantos.
    polygon: list[list[float]]
    enter_hysteresis_ms: int
    exit_hysteresis_ms: int
    # Classes do I2 que contam como ocupante (opcional no 6c; ausente = todas). O S1 pediu (02/12): na cadeia do
    # VER3 o I2 rastreia tambem capacete e colete, que nao podem contar como pessoas na zona.
    classes: list[str] | None = None
    # max_occupancy e opcional no 6c e o A5 nao usa


class ConteudoZones(BaseModel):
    coordinates: str = "PIXELS"  # METERS | PIXELS
    space_id: str | None = None  # obrigatorio em METERS (sistema de mundo da calibracao); ausente em PIXELS
    source_ids: list[str]  # o A5 envia um artefato por camera: exatamente uma
    zones: list[ZonaS1]  # vazio = a camera ficou sem zona ativa


# ---- PPE_CATALOG (A5 -> I9) -----------------------------------------------------------

class ItemCatalogo(BaseModel):
    equipment_item: str
    name: str
    # EXTRA (nao esta no 6c): nomes de classe que o detector pode emitir para o item.
    class_aliases: list[str] = Field(default_factory=list)
    # body_part (HEAD, EYES...) existe no exemplo do 6c, mas o A5 decidiu nao enviar.


class ExigenciaZona(BaseModel):
    zone_id: str
    items: list[str]


class ConteudoPpeCatalog(BaseModel):
    items: list[ItemCatalogo]
    required: list[ExigenciaZona]


# ---- RULES (A5 -> S2) -----------------------------------------------------------------

class RegraS2(BaseModel):
    """Regra PPE_NON_COMPLIANT. A politica do A5 define so a tolerancia (min_duration_ms). min_confidence e
    uncertain_below sao obrigatorios no 6c: vao com valores padrao do A5 (config), que nao sao editados
    na politica. O filtro opcional `class` nao e enviado."""
    model_config = ConfigDict(populate_by_name=True)

    rule_id: str
    event_type: str = "PPE_NON_COMPLIANT"
    zone_id: str
    equipment_item: str
    min_confidence: float  # abaixo disso a condicao e ignorada
    uncertain_below: float  # entre min_confidence e este valor o evento sai UNCERTAIN
    min_duration_ms: int
    debounce_ms: int


class ConteudoRegras(BaseModel):
    """Payload de ods.s2.rules.command: substitui o conjunto INTEIRO de regras da aplicacao."""
    artifact_version: str
    rules: list[RegraS2]


class ReplyRegras(BaseModel):
    status: str  # OK | ERROR
    applied_rule_ids: list[str] = Field(default_factory=list)
    error_code: str | None = None  # INVALID_RULE, UNKNOWN_EVENT_TYPE, UNKNOWN_ZONE
