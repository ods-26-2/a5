"""O banco guarda de verdade: o que um processo grava, outro processo (apos reiniciar) le."""
import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]

ESCREVER = """
from fastapi.testclient import TestClient
from src.a5.main import app
c = TestClient(app)
tok = c.post('/auth/login', json={'id': 'administrador', 'senha': 'admin123'}).json()['token']
h = {'Authorization': 'Bearer ' + tok}
assert c.post('/zonas', headers=h, json={'id': 'z-banco', 'nome': 'Banco', 'camera_id': 'cam-doca',
    'poligono': [{'x': .1, 'y': .1}, {'x': .8, 'y': .1}, {'x': .5, 'y': .9}]}).status_code == 201
assert c.post('/politica/zonas/z-banco', headers=h, json={'zona': {'id': 'z-banco'},
    'equipamentos_obrigatorios': ['capacete', 'luvas'], 'tempo_tolerancia_segundos': 4}).status_code == 200
assert c.put('/monitoramento/zonas/z-banco/turnos', headers=h, json=[{'inicio': '08:00', 'fim': '17:00'}]).status_code == 200
assert c.post('/catalogo/epis', headers=h, json={'id': 'protetor_x', 'nome': 'Protetor X', 'aliases': ['x']}).status_code == 201
"""

LER = """
from fastapi.testclient import TestClient
from src.a5.main import app
c = TestClient(app)
tok = c.post('/auth/login', json={'id': 'administrador', 'senha': 'admin123'}).json()['token']
h = {'Authorization': 'Bearer ' + tok}
zona = c.get('/zonas/z-banco', headers=h).json()
assert zona['nome'] == 'Banco' and len(zona['poligono']) == 3, zona
pol = c.get('/politica/zonas/z-banco', headers=h).json()
assert pol['versao'] == 1 and pol['tempo_tolerancia_segundos'] == 4, pol
assert [t['inicio'] for t in c.get('/monitoramento/zonas/z-banco/turnos', headers=h).json()] == ['08:00']
assert 'protetor_x' in [e['id'] for e in c.get('/catalogo/epis', headers=h).json()]
assert c.get('/zonas', headers=h).json()[0]['camera_id'] == 'cam-doca'
# a senha e as sessoes tambem ficam no banco: o token do processo anterior nao vale (outro login), mas o usuario sim
arts = {a['kind'] for a in c.get('/integracoes/artefatos', headers=h).json()}
assert arts == {'ZONES', 'RULES', 'PPE_CATALOG', 'ROUTING'}, arts
# nada mudou: reiniciar nao reenvia o que ja foi entregue
assert c.post('/integracoes/sincronizar', headers=h).json() == {'enviados': [], 'erros': {}, 'pendentes': []}
"""


def _rodar(codigo: str, url: str) -> None:
    env = {**os.environ, "A5_DATABASE_URL": url, "A5_ENV": "development"}
    r = subprocess.run([sys.executable, "-c", codigo], cwd=RAIZ, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_dados_sobrevivem_a_reiniciar(tmp_path):
    url = f"sqlite:///{tmp_path / 'a5-teste.db'}"
    _rodar(ESCREVER, url)
    _rodar(LER, url)
