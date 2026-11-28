# A5 · EPI — Segurança

Squad VER-3 · ODS 2026/2 · v6

Detecta e trata violações de uso de EPI. O **backend** (FastAPI) e o **frontend** (Vite + TypeScript) ficam em pastas separadas. Com `A5_BUS=kafka` (padrão no Docker) **nada é mock**: S1, S2, I9, S3, S4, P6 (câmeras) e I3 (calibração) vêm do **Kafka da nuvem** (`34.66.235.91:9093`). Os mocks existem só para desenvolvimento local e testes (`A5_BUS=mock`). O A5 envia direto a S1 (zonas), S2 (regras), I9 (catálogo) e S3 (rotas e ações); recebe só de S3 (alertas e histórico), S4 (clipes) e P6 (câmeras). Os dados do A5 ficam em banco (SQLite por padrão).

```
a5-epi-seguranca/   backend (API, módulos, mocks, testes)
frontend/           telas (supervisão, zonas, políticas, EPIs, histórico, usuários); usa o kit B6 em vendor/b6/
```

## Rodar

Precisa de **Python 3.10+** e **Node 18+** (no Windows, marque "Add Python to PATH" ao instalar o Python). Use dois terminais: um para o backend e outro para o frontend.

### Backend (terminal 1)

**Linux / macOS**
```bash
cd a5-epi-seguranca
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
pytest                                  # roda os testes
uvicorn src.a5.main:app --reload        # http://localhost:8000/docs
```

**Windows (PowerShell)**
```powershell
cd a5-epi-seguranca
py -3 -m venv .venv                     # se "py" não existir, use: python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
pytest                                  # roda os testes
uvicorn src.a5.main:app --reload        # http://localhost:8000/docs
```

**Windows (Prompt de Comando, cmd)**
```bat
cd a5-epi-seguranca
py -3 -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
copy .env.example .env
pytest
uvicorn src.a5.main:app --reload
```

Se o PowerShell recusar o `Activate.ps1` ("a execução de scripts foi desabilitada"), libere só para esta janela com `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` e ative de novo (ou use o `cmd`). Na primeira execução o Windows pode perguntar sobre o firewall: permita o acesso em rede privada.

### Frontend (terminal 2, com o backend no ar)

Os comandos são os mesmos em Linux, macOS e Windows:
```bash
cd frontend
npm install
npm test                                # testes
npm run dev                             # http://localhost:5173
```

Para apontar o frontend para um backend em outro endereço, crie o arquivo `frontend/.env.local` (funciona em qualquer sistema, sem mexer em variável de ambiente):
```
A5_API_TARGET=http://meu-host:8000
```

### Docker (nuvem / homologação)

No ambiente de homologação (aviso de 23/11), a Jetson roda só as camadas 1 e 2. O A5 roda na nuvem, na VM do GCP `136.111.254.249`, e usa o Kafka da nuvem. O `docker-compose.yml` da raiz empacota **backend + frontend**. O Kafka **não** sobe no compose.

```bash
docker compose up -d --build
# frontend:  http://136.111.254.249:8095
# API/docs:  http://136.111.254.249:8095/docs
# registro:  http://136.111.254.249:8095/registro/<artifact_id>/<n>   (lido por I9, S1, S2, S3)
```

**HTTPS:** o serviço `https` (Caddy) publica o site com cadeado em **https://136-111-254-249.sslip.io** (domínio gratuito que aponta para o IP da VM; certificado Let's Encrypt renovado sozinho). Ele precisa das portas 80 e 443 liberadas no firewall do GCP. As notificações do navegador só funcionam por esse endereço. O endereço HTTP `:8095` continua valendo, inclusive o `/registro` lido pelos outros squads. Para outro host, use `A5_DOMINIO=<ip-com-traços>.sslip.io` ou um domínio próprio.

Padrões do compose: `A5_BUS=kafka`, `A5_KAFKA_BOOTSTRAP=34.66.235.91:9093`, `A5_REGISTRY_BASE_URL=http://136.111.254.249:8095/registro` e SQLite no volume `a5-data`. A porta **8095** precisa estar liberada no firewall do GCP (regra `allow-a5-frontend`), senão os outros squads não baixam os artefatos. A porta do frontend pode ser trocada por `A5_FRONTEND_PORT`.

Depois de subir, confira com `docker compose logs backend | grep -i "reanuncio\|publicacao"` e em `GET /integracoes/artefatos`. Salvar uma política não espera o S2: a RULES fica pendente e sai em segundo plano, com intervalos crescentes enquanto o S2 não responder.

Para sobrescrever, crie um `.env` na raiz (ele é ignorado pelo git):

```
A5_FRONTEND_PORT=8095
A5_BACKEND_PORT=8000
A5_ADMIN_SENHA=troque-esta-senha
# A5_ENV=production
# A5_EXIGIR_LOGIN=true
```

O `.env` de `a5-epi-seguranca/` continua valendo para rodar sem Docker; dentro do container valem as variáveis do compose. O banco fica no volume nomeado `a5-data` (`docker compose down -v` apaga). A Jetson é ARM64: rode o build nela mesma; para gerar a imagem em uma máquina x86 use `docker buildx build --platform linux/arm64`.

**Login (desenvolvimento):** `supervisor` / `supervisor123` (também `operador`, `auditor`; `administrador` / `admin123`). Detalhes do frontend em [`frontend/README.md`](frontend/README.md).

### Problemas comuns

| Sintoma | Causa e solução |
|---|---|
| `python3` ou `py` não é reconhecido | Windows: use `python` ou reinstale marcando "Add Python to PATH". Linux/macOS: instale o `python3` e o `python3-venv`. |
| `ModuleNotFoundError: fastapi` | O ambiente virtual não está ativo. Ative (`source .venv/bin/activate` no Linux/macOS, `.venv\Scripts\Activate.ps1` no PowerShell) e rode o `pip install` de novo. |
| `Address already in use` / porta 8000 ocupada | Outro programa usa a porta. Rode `uvicorn src.a5.main:app --reload --port 8001` e use `A5_API_TARGET=http://127.0.0.1:8001` no `frontend/.env.local`. |
| Laboratório sem permissão para criar venv | Veja o fim de [`a5-epi-seguranca/README.md`](a5-epi-seguranca/README.md): instalação em pasta própria e `python run.py`. |

## Como as peças se encaixam

- **Zona** (`/zonas`): id, nome, **uma câmera** (lista vinda do P6; ao criar a zona a câmera sai da lista), área desenhada sobre o quadro da câmera (ou quadro inteiro) e turnos.
- **EPI** (`/catalogo/epis`): catálogo global com aliases (nomes que o detector emite, ex.: `HELMET` = `capacete`).
- **Política** (`/politica/zonas/{zona}`): **uma por zona**, com todos os EPIs obrigatórios (tolerância por EPI, ou o padrão da política; a confiança da detecção não é definida aqui). Cada `POST` cria a próxima versão; só a última vale. Mudar o polígono da zona gera nova versão automaticamente.
- **Usuários** (`/usuarios`, `/auth/login`): papéis operador, supervisor, auditor e administrador; o backend usa o papel do token.

```json
POST /politica/zonas/zona-producao-1
{
  "zona": { "id": "zona-producao-1" },
  "equipamentos_obrigatorios": [
    "capacete",
    "colete",
    { "epi_id": "luvas", "tempo_tolerancia_segundos": 5 }
  ],
  "tempo_tolerancia_segundos": 10
}
```

- **Severidade** (`GET /severidade`, `PUT /severidade`, tela *Severidade*): o A5 **define** a severidade, os destinatários e os canais (uma rota por tipo de evento, como exige o S3; a dúvida é opcional) e publica o ROUTING ao S3. Os arquivos que o S3 pede ao A5 saem em `GET /integracoes/s3/routing` e `GET /integracoes/s3/permissoes`; o S3 **calcula** aplicando a rota ao evento consolidado do S2. Em desenvolvimento (`A5_BUS=mock`), `POST /integracoes/simular/evento-s2` faz o S3 mock gerar um alerta.
- **Barramento:** `A5_BUS=kafka` liga os clientes reais de S1, S2, I9, S3, S4, P6 e I3 pelo Kafka da nuvem (fora do Docker, o padrão são os mocks). As câmeras vêm de `ods.session.started`/`ods.p4.frame` (hoje a `cam0`, 640x480) e as calibrações de `ods.i3.calibration`. Toda mensagem publicada passa antes pelo `ods-validator` do TRA-2. Na partida, o A5 reanuncia a versão vigente de cada artefato; `POST /integracoes/reanunciar` repete os anúncios na hora. Detalhes, estado do broker e pendências: [`docs/kafka.md`](a5-epi-seguranca/docs/kafka.md).
- **Kit B6 (MOD-2):** o frontend usa o OverlayPlayer (B6.1, supervisão) e o ZoneEditor (B6.2, zonas), copiados em `frontend/vendor/b6/` como manda o guia de integração. AlertConsole (B6.3) e AppShell (B6.4) ainda não são usados.
- **Zonas em metros:** com a homografia do I3 (`ods.i3.calibration`; em desenvolvimento, o mock `mocks/fixtures/i3_calibracoes.json`) o ZONES vai ao S1 em `METERS` com `space_id`; câmera sem calibração (hoje a `cam0`) vai em `PIXELS`. Variável: `A5_ZONAS_COORDENADAS` (`METERS`/`PIXELS`).
- Cada versão publica o que mudou: **ZONES → S1**, **RULES → S2** e **PPE_CATALOG → I9** (veja o que foi enviado na tela de Políticas ou em `GET /integracoes/artefatos`). Formatos e pontos a combinar: [`docs/contratos.md`](a5-epi-seguranca/docs/contratos.md).
- O catálogo da zona espelha a política; com política definida, editá-lo direto responde 409.
- `A5_EXIGIR_LOGIN=true` no `.env` obriga token em todas as rotas; por padrão, chamadas sem token ainda funcionam.

## Fluxo rápido de teste

1. Entre como `administrador` → **EPIs** (cadastre um novo, se quiser) e **Usuários**.
2. Entre como `supervisor` → **Zonas** → "+ Nova zona" (para ver os alertas de demonstração, crie `zona-producao-1` na câmera `cam-linha-1` e `zona-solda-2` na `cam-solda`), escolha a câmera, desenhe a área sobre o quadro (ou "Quadro inteiro") e adicione turnos.
3. **Políticas** → escolha a zona, marque os EPIs e salve.
4. **Supervisão** → abra uma ocorrência: vídeo com overlay, política da zona, Reconhecer / Silenciar / Desligar.
5. **Histórico** → alertas vindos do S3 (todos os estados), com filtros e CSV.

## Observações

- Os dados do A5 ficam no **banco**: por padrão o arquivo `a5.db` (SQLite) na pasta do backend; para outro banco use `A5_DATABASE_URL`. Para zerar, apague o arquivo. O histórico de alertas **não** é guardado no A5: vem do S3 pelo Kafka.
- Evidência: o S4 manda o clipe como referência `s4://...`. Sem `A5_S4_PLAYBACK_BASE` (endereço HTTP do S4, ainda não divulgado), a tela mostra que o clipe existe, sem vídeo. Só o S4 mock do desenvolvimento usa vídeo de demonstração.
- Guia completo do backend, mocks e rastreabilidade RF → código: [`docs/GUIA_DE_USO.md`](a5-epi-seguranca/docs/GUIA_DE_USO.md).
- Roteiro do teste de ponta a ponta na homologação: [`docs/homologacao.md`](a5-epi-seguranca/docs/homologacao.md).
