"""
Cliente para o P6 (Gravacao e fonte de replay - Camada 1, squad TRA-2).

>>> MOCK. O P6 real ainda nao entrega o que o A5 precisa aqui. <<<

O que o A5 precisa do P6 para o cadastro de zonas:
  1. a lista de cameras (fontes) disponiveis, cada uma com id e resolucao;
  2. um quadro (imagem) de cada camera, para servir de fundo ao desenhar a zona.

Na arquitetura 6c, o P6 anuncia as fontes em `ods.p6.recordings.query` (campo
`sources` de cada gravacao) e o video segue por canal proprio de streaming; so os
metadados por quadro (`ods.p4.frame`) tem contrato. Nao existe, no 6c, uma chamada
que devolva UM quadro parado de uma camera. Por isso o mock devolve um quadro
desenhado (SVG) e a pergunta ao P6/TRA-2 fica aberta (ver docs/contratos.md).

Quando o P6 real existir, criar `P6ClientReal` que implementa `P6Client` e trocar
em `get_p6_client()`. Nada no resto do A5 deve mudar.
"""
from abc import ABC, abstractmethod

from pydantic import BaseModel


class CameraP6(BaseModel):
    id: str  # source_id no 6c (ex.: "cam-galpao")
    nome: str
    largura: int  # resolucao do quadro bruto, em pixels
    altura: int
    fonte: str = "p6-mock"


class FrameP6(BaseModel):
    camera_id: str
    content_type: str
    conteudo: bytes
    largura: int
    altura: int
    simulado: bool = True


class P6Client(ABC):
    @abstractmethod
    def listar_cameras(self) -> list[CameraP6]:
        """Todas as cameras (fontes) conhecidas pelo P6."""

    @abstractmethod
    def obter_frame(self, camera_id: str) -> FrameP6:
        """Um quadro atual da camera. Levanta LookupError se a camera nao existe."""


_CAMERAS_MOCK = [
    CameraP6(id="cam-galpao", nome="Galpão principal", largura=1920, altura=1080),
    CameraP6(id="cam-solda", nome="Setor de solda", largura=1920, altura=1080),
    CameraP6(id="cam-doca", nome="Doca de carga", largura=1280, altura=720),
    CameraP6(id="cam-patio", nome="Pátio externo", largura=1920, altura=1080),
    CameraP6(id="cam-almox", nome="Almoxarifado", largura=1280, altura=720),
    CameraP6(id="cam-linha-1", nome="Linha de montagem 1", largura=1920, altura=1080),
    CameraP6(id="cam-linha-2", nome="Linha de montagem 2", largura=1920, altura=1080),
    CameraP6(id="cam-obra-a", nome="Obra · bloco A", largura=1280, altura=720),
    CameraP6(id="cam-obra-b", nome="Obra · bloco B", largura=1280, altura=720),
    CameraP6(id="cam-entrada", nome="Entrada de pessoal", largura=1280, altura=720),
]


def _quadro_svg(camera: CameraP6, indice: int, rotulo: str = "QUADRO SIMULADO (P6 mock)") -> bytes:
    """Cena industrial simulada, so para o supervisor ter referencia visual ao desenhar."""
    w, h = camera.largura, camera.altura
    fs = max(11.0, min(60.0, w / 40))  # texto proporcional a imagem (fica legivel depois de reduzida na tela)
    m = fs  # margem
    # Deslocamentos diferentes por camera para as imagens nao serem identicas.
    d = (indice * 97) % 240
    maquinas = "".join(
        f'<rect x="{w * (0.08 + 0.27 * i) + (d % 40):.0f}" y="{h * (0.30 + 0.07 * ((i + indice) % 3)):.0f}" '
        f'width="{w * 0.17:.0f}" height="{h * 0.26:.0f}" rx="10" fill="#27374d" stroke="#3d5675" stroke-width="3"/>'
        f'<rect x="{w * (0.08 + 0.27 * i) + (d % 40) + 14:.0f}" y="{h * (0.30 + 0.07 * ((i + indice) % 3)) + 14:.0f}" '
        f'width="{w * 0.17 - 28:.0f}" height="{h * 0.05:.0f}" rx="4" fill="#facc15" opacity=".85"/>'
        for i in range(3)
    )
    pessoas = "".join(
        f'<g transform="translate({w * (0.18 + 0.22 * i) + d:.0f} {h * (0.64 + 0.04 * (i % 2)):.0f})">'
        f'<circle cx="0" cy="-70" r="22" fill="#cbd5e1"/><rect x="-22" y="-44" width="44" height="86" rx="16" fill="#64748b"/>'
        f'<rect x="-26" y="-98" width="52" height="16" rx="8" fill="#facc15"/></g>'
        for i in range(2 + indice % 2)
    )
    grade = "".join(
        f'<line x1="{x}" y1="0" x2="{x}" y2="{h}" stroke="#ffffff" stroke-opacity=".05"/>'
        for x in range(0, w, w // 16)
    ) + "".join(
        f'<line x1="0" y1="{y}" x2="{w}" y2="{y}" stroke="#ffffff" stroke-opacity=".05"/>'
        for y in range(0, h, h // 9)
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
        f'<defs><linearGradient id="chao" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="#1b2433"/><stop offset="1" stop-color="#0f1620"/></linearGradient></defs>'
        f'<rect width="{w}" height="{h}" fill="url(#chao)"/>{grade}'
        f'<rect x="0" y="{h * 0.62:.0f}" width="{w}" height="{h * 0.38:.0f}" fill="#ffffff" opacity=".03"/>'
        f'{maquinas}{pessoas}'
        f'<rect x="{m}" y="{m}" width="{min(w - 2 * m, fs * 22):.0f}" height="{fs * 3:.0f}" rx="{fs / 2:.0f}" fill="#000" opacity=".55"/>'
        f'<text x="{m + fs * .8:.0f}" y="{m + fs * 1.3:.0f}" font-family="system-ui, sans-serif" font-size="{fs:.0f}" fill="#f8fafc">{camera.nome} · {camera.largura}×{camera.altura}</text>'
        f'<text x="{m + fs * .8:.0f}" y="{m + fs * 2.4:.0f}" font-family="system-ui, sans-serif" font-size="{fs * .75:.0f}" fill="#facc15">{rotulo}</text>'
        f'</svg>'
    )
    return svg.encode("utf-8")


class P6ClientMock(P6Client):
    """Cameras e quadros fixos, gerados em memoria. Nao chama nada de verdade."""

    def listar_cameras(self) -> list[CameraP6]:
        return [c.model_copy() for c in _CAMERAS_MOCK]

    def obter_frame(self, camera_id: str) -> FrameP6:
        for indice, camera in enumerate(_CAMERAS_MOCK):
            if camera.id == camera_id:
                return FrameP6(
                    camera_id=camera.id,
                    content_type="image/svg+xml",
                    conteudo=_quadro_svg(camera, indice),
                    largura=camera.largura,
                    altura=camera.altura,
                )
        raise LookupError(f"Camera '{camera_id}' nao existe no P6.")


_client_singleton = P6ClientMock()


def get_p6_client() -> P6Client:
    """Com o P6 pelo Kafka (A5_BUS=kafka ou A5_P6_CLIENT=kafka), as cameras sao as fontes reais anunciadas pelo P6;
    senao, o mock."""
    from src.a5.integrations._unicos import unico
    from src.a5.integrations.bus import get_bus, usa_kafka

    if usa_kafka("p6"):
        from src.a5.integrations.kafka_clients import P6ClientKafka

        return unico("p6", lambda: P6ClientKafka(get_bus()))
    return _client_singleton
