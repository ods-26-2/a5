# A5 · EPI — Segurança

Backend do componente **A5** (Camada 4 · Aplicação), Squad **VER-3**, ODS 2026/2 · v6.

Este repositório implementa **apenas o A5**. Os componentes P6, S1, S2, I9, S3 e S4 são
consumidos por contrato e, enquanto os outros squads não publicam suas APIs reais,
são **mockados** em `src/a5/integrations/`.

## Estrutura

- `src/a5/modules/` — os 4 módulos da modularização oficial do A5:
  `catalogo_epi`, `politica_violacao`, `gestao_alertas`, `front_supervisao`.
  Cada um tem `models.py` (dados), `repository.py` (persistência no banco, ver `src/a5/db/`) e `service.py` (regra de negócio — é o que tem RF/RNF no docstring).
- `src/a5/api/` — os endpoints HTTP (FastAPI) que o front consome. Fala só com
  os `service`s dos módulos, nunca com `integrations/` diretamente (RF8).
- `src/a5/integrations/` — clientes para P6, S1, S2, I9, S3 e S4. **Todos mockados agora.**
  Cada cliente tem uma interface (classe abstrata) e uma implementação mock; quando
  o componente real existir, basta criar uma nova implementação da mesma interface
  e trocar no `config.py` — o resto do código não muda.
- `src/a5/mocks/fixtures/` — dados de exemplo que os mocks devolvem.
- `src/a5/modules/publicacao/` — monta e envia o que o A5 publica (ZONES, RULES, PPE_CATALOG, ROUTING).
- `src/a5/db/` — banco (SQLAlchemy; SQLite por padrão, `A5_DATABASE_URL` para outro).
- `src/a5/auth/` — perfis e permissões (RF9).
- `tests/` — testes unitários por módulo e um teste de integração do fluxo
  ponta-a-ponta (RF1-RF8) usando os mocks.

## Rodando localmente

Precisa de Python 3.10+. Escolha o bloco do seu sistema.

**Linux / macOS**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m uvicorn src.a5.main:app --reload
```

**Windows (PowerShell)**
```powershell
py -3 -m venv .venv                     # se "py" não existir: python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn src.a5.main:app --reload
```

**Windows (cmd)**
```bat
py -3 -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
copy .env.example .env
python -m uvicorn src.a5.main:app --reload
```

Depois acesse `http://localhost:8000/docs` para a documentação interativa (Swagger). Se o PowerShell recusar o `Activate.ps1`, rode antes `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` (vale só para a janela aberta).

**Em laboratório compartilhado (sem root, sem venv funcionando)** — pule o `venv` e instale direto para o seu usuário (`python3` no Linux/macOS, `python` no Windows):

```bash
pip install --user -r requirements.txt
python3 -m uvicorn src.a5.main:app --reload
```

**Em laboratório com conda travado** (o `pip --user` é recusado mesmo fora de venv) — instale numa pasta própria e use `run.py`, que não depende de `PYTHONPATH`. Por padrão ele procura a pasta `a5-libs` dentro da sua pasta de usuário (`~/a5-libs` no Linux/macOS, `C:\Users\<você>\a5-libs` no Windows):

```bash
# Linux / macOS
mkdir -p ~/a5-libs
pip install --target=$HOME/a5-libs -r requirements.txt
python3 run.py
```
```powershell
# Windows (PowerShell)
mkdir $HOME\a5-libs
pip install --target=$HOME\a5-libs -r requirements.txt
python run.py
```

Veja a seção 7.1 do `GUIA_DE_USO.md` para o diagnóstico completo desses cenários.

## Banco de dados: SQLite (padrão) ou Supabase

Sem configurar nada o A5 usa SQLite (`a5.db`). Para usar o **Supabase** (Postgres), o código não muda, só a URL:

1. No Supabase: *Project Settings → Database → Connection string* e copie a URL (aba **Session pooler**, porta 5432, funciona em IPv4).
2. Crie o arquivo `a5-epi-seguranca/.env` (ele não vai para o repositório) com a sua senha:

   ```
   A5_DATABASE_URL=postgresql://postgres.<ref>:<SENHA>@aws-0-<regiao>.pooler.supabase.com:5432/postgres
   ```

3. Instale as dependências de novo (`pip install -r requirements.txt`, inclui `psycopg`) e suba o backend. As tabelas e o catálogo inicial de EPIs são criados na primeira conexão.

Observações:
- A URL pode vir como `postgres://` ou `postgresql://`; o A5 troca para o driver `psycopg` sozinho.
- Porta 6543 (*Transaction pooler*) também funciona; o A5 desliga os prepared statements nesse caso.
- Os testes (`pytest`) sempre usam SQLite em memória, nunca o seu Supabase.
- Não há migrações (Alembic): o A5 só cria tabelas que faltam. Se o modelo mudar, recrie as tabelas no Supabase (ou use um projeto novo).
- Outro squad que só quer testar não precisa de Supabase: sem `.env` vale o SQLite.

## Rodando os testes

```bash
pytest
```

No laboratório sem venv, use `python3 run_tests.py` (Windows: `python run_tests.py`). Os testes usam um banco SQLite em memória; o `a5.db` de desenvolvimento não é tocado.

## O que está mockado e onde trocar depois

| Componente externo | Cliente mock | Contrato real (quando existir) |
|---|---|---|
| P6 (câmeras e quadro) | `integrations/p6_client.py` | A definir com TRA-2 (6c não tem quadro parado) |
| S1 (recebe ZONES) | `integrations/s1_client.py` | `ods.artifact.published` via B3 |
| S2 (recebe `ods.s2.rules.command`) | `integrations/s2_client.py` | comando via B3 |
| I9 (recebe PPE_CATALOG) | `integrations/i9_client.py` | `ods.artifact.published` via B3 |
| S3 (`ods.s3.alert`, `alerts.query`, `alert_action.command`, ROUTING) | `integrations/s3_client.py` | Pub/Sub + comando/consulta via B3 |
| S4 (`ods.s4.clip`) | `integrations/s4_client.py` | Assinatura via B3, mídia por referência |

Veja `docs/contratos.md` para o formato de payload assumido em cada mock — é o que
o time vai precisar validar com os squads correspondentes assim que os contratos
de B1 estiverem fechados.

## Rastreabilidade RF → módulo

| RF | Módulo |
|---|---|
| RF1, RF9 (parte) | `catalogo_epi` |
| RF2, RF12 | `politica_violacao` |
| RF3, RF4, RF5, RF6, RF10, RF11 | `gestao_alertas` |
| RF7, RF8 | `front_supervisao` |
| RF9 (perfis) | `auth` |
| RF13 | `integrations/health.py` |
