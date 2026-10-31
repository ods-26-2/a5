"""Um so cliente real por componente (cada um assina topicos no barramento ao ser criado)."""
_instancias: dict = {}


def unico(nome: str, criar):
    if nome not in _instancias:
        _instancias[nome] = criar()
    return _instancias[nome]
