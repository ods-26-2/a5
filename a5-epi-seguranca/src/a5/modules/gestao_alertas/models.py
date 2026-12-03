from datetime import datetime
from typing import Literal

from pydantic import BaseModel



class Deteccao(BaseModel):
    """Caixa a desenhar sobre o clipe, normalizada [0,1] pela resolucao da camera.
    Vem do I9 (bbox em pixels), nao do alerta do S3."""
    label: str
    x: float
    y: float
    width: float
    height: float


class AlertaA5(BaseModel):
    """Alerta do S3 (ods.s3.alert); zona/pessoa/EPI/duracao/caixas vem da extensao `context`."""
    alerta_id: str
    event_id: str | None = None
    clip_id: str | None = None
    zona_id: str
    pessoa_id: str
    epi: str
    severidade: Literal["alta", "media", "baixa"]  # HIGH / MEDIUM / LOW do S3
    titulo: str
    mensagem: str
    criado_em: datetime
    estado: Literal["CREATED", "ACKNOWLEDGED", "MUTED", "CLOSED"]
    reconhecido: bool = False
    silenciado: bool = False
    silenciado_ate: datetime | None = None
    destinatarios: list[str] = []  # user:/group:/role:<id> (ROUTING); o som e o push so tocam para quem esta aqui
    canais: list[Literal["SOUND", "SCREEN", "PUSH"]] = []  # o S3 so publica; quem toca som/push e o A5
    duracao_ms: int | None = None
    deteccoes: list["Deteccao"] = []


class AlertaHistorico(AlertaA5):
    """Alerta do historico (S3, qualquer estado) com quem agiu e a evidencia (S4)."""
    reconhecido_por: str | None = None
    reconhecido_em: datetime | None = None
    encerrado_por: str | None = None
    encerrado_em: datetime | None = None
    evidencia_url: str | None = None
    motivo_encerramento: str | None = None  # guardado pelo A5 (o S3 recebe, mas nao devolve)


class RegistroDesligamento(BaseModel):
    """Resposta do desligamento manual (CLOSE aceito pelo S3). O S3 grava closed_by/closed_at; o A5 guarda
    o motivo, que o S3 nao devolve no alerta."""
    alerta_id: str
    usuario: str
    registrado_em: datetime
    motivo: str | None = None
