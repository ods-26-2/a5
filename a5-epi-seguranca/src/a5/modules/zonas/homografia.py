"""Projecao do poligono da zona (pixels do quadro) para metros no plano do chao, pela homografia do I3."""


def projetar(h: list[list[float]], x_px: float, y_px: float) -> tuple[float, float]:
    """[X, Y, W] = H . [x, y, 1]; metros = (X/W, Y/W). W <= 0 = ponto atras do plano (acima do horizonte)."""
    X = h[0][0] * x_px + h[0][1] * y_px + h[0][2]
    Y = h[1][0] * x_px + h[1][1] * y_px + h[1][2]
    W = h[2][0] * x_px + h[2][1] * y_px + h[2][2]
    if W <= 1e-9:
        raise ValueError("ponto fora do plano do chao (acima do horizonte da camera)")
    return X / W, Y / W


def area(poligono: list[tuple[float, float]]) -> float:
    """Area (formula do cadarco), com sinal."""
    s = 0.0
    for (x1, y1), (x2, y2) in zip(poligono, poligono[1:] + poligono[:1]):
        s += x1 * y2 - x2 * y1
    return s / 2


def poligono_em_metros(h: list[list[float]], pontos_px: list[tuple[float, float]]) -> list[list[float]]:
    """Projeta cada vertice; arredonda ao milimetro. Levanta ValueError se algum ponto nao projeta
    ou se a area projetada e nula."""
    metros = [projetar(h, x, y) for x, y in pontos_px]
    if abs(area(metros)) < 1e-6:
        raise ValueError("a area projetada no chao e nula")
    return [[round(x, 3), round(y, 3)] for x, y in metros]
