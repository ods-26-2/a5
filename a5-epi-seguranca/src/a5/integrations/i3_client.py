"""
Cliente para o I3 (Calibracao de camera - Camada 1): fonte da homografia que o A5 usa para
enviar as zonas ao S1 em METROS.

Contrato 6c: artefato CALIBRATION (dono I3), um por camera, `artifact_id = cal-<source_id>`, com
`homography_px_to_m` (3x3: pixel do quadro bruto -> metros no plano do chao de `space_id`),
`image_width/height` (resolucao para a qual vale) e `reference_frame.space_id`. A homografia so
vale para pontos NO CHAO; o A5 projeta so o poligono da zona (area no chao).

>>> MOCK: le mocks/fixtures/i3_calibracoes.json (algumas cameras ficam sem calibracao de proposito).
    O 6c nao lista o A5 entre os consumidores de CALIBRATION (so S1, S5, I9, A4, A8): a pergunta ao
    I3/B5 esta em docs/contratos.md. <<<
"""
import json
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel

FIXTURES = Path(__file__).resolve().parent.parent / "mocks" / "fixtures" / "i3_calibracoes.json"


class CalibracaoI3(BaseModel):
    source_id: str
    artifact_version: str
    valid_from: datetime
    image_width: int
    image_height: int
    homography_px_to_m: list[list[float]]  # [3][3]
    space_id: str

    @property
    def artifact_id(self) -> str:
        return f"cal-{self.source_id}"


class I3Client(ABC):
    @abstractmethod
    def obter_calibracao(self, camera_id: str) -> CalibracaoI3 | None:
        """Calibracao vigente da camera, ou None se a camera nao foi calibrada."""


class I3ClientMock(I3Client):
    def __init__(self, fixture_path: Path = FIXTURES):
        dados = json.loads(fixture_path.read_text(encoding="utf-8"))
        self._por_camera = {
            d["source_id"]: CalibracaoI3(
                source_id=d["source_id"], artifact_version=d["artifact_version"], valid_from=d["valid_from"],
                image_width=d["image_width"], image_height=d["image_height"],
                homography_px_to_m=d["homography_px_to_m"], space_id=d["reference_frame"]["space_id"],
            )
            for d in dados
        }

    def obter_calibracao(self, camera_id: str) -> CalibracaoI3 | None:
        return self._por_camera.get(camera_id)


_client_singleton = I3ClientMock()


def get_i3_client() -> I3Client:
    # TODO: quando existir I3ClientReal (artefato CALIBRATION no registro de B5), escolher aqui
    return _client_singleton
