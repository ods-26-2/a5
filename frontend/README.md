# Frontend do A5 (supervisão de EPI)

Vite + TypeScript, sem framework. Fala **só** com o backend A5 (RF8), pelo prefixo
`/api` (proxy do Vite → `http://127.0.0.1:8000`, então não precisa de CORS).

## Rodar

Os comandos são os mesmos em Linux, macOS e Windows (PowerShell ou cmd). Precisa de Node 18+.

```bash
# terminal 1 — backend (na pasta a5-epi-seguranca, com o ambiente virtual ativo)
python -m uvicorn src.a5.main:app --reload

# terminal 2 — frontend (nesta pasta)
npm install
npm run dev          # http://localhost:5173
```

Como ativar o ambiente virtual do backend: `source .venv/bin/activate` (Linux/macOS) ou `.venv\Scripts\Activate.ps1` (PowerShell); veja o [README da raiz](../README.md).

**Outro endereço de backend:** crie o arquivo `frontend/.env.local` com

```
A5_API_TARGET=http://host:8000
```

(funciona em qualquer sistema; não precisa definir variável de ambiente no terminal). Uma variável de ambiente `A5_API_TARGET` já definida no sistema também vale e tem prioridade.

Outros comandos: `npm test` (vitest, inclui os do B6; o arquivo `b6_zone_editor.test.ts` do B6 é cópia do teste do player e fica excluído em `vite.config.ts`), `npm run typecheck`, `npm run build`.

## Telas

Entra-se com login; o menu mostra só o que o papel pode usar (o backend é quem autoriza).

| Rota | Quem vê | O que faz |
|---|---|---|
| `#/supervisao` | todos | Ocorrências por severidade, evidência no **OverlayPlayer (B6.1)** com caixas, há quanto tempo dura a violação, política da zona, ACK / mute / desligamento com motivo. Atualiza a cada 10 s. |
| `#/zonas` | todos (edita: supervisor, admin) | Cadastro de zonas: nome, descrição, câmera, área no **ZoneEditor (B6.2)** sobre o quadro da câmera (botão **Fechar área**; a área salva volta no editor para ajuste) e turnos de monitoramento. Desativar, reativar ou apagar zona (apagar só sem política e sem alerta no histórico do S3). |
| `#/politicas` | todos (edita: supervisor, admin) | Uma política por zona: EPIs obrigatórios com tolerância própria (a confiança não é definida no A5), histórico de versões ("Usar como base") e o que foi enviado a S1, S2 e I9. |
| `#/epis` | todos (edita: admin) | Catálogo de EPIs: criar, renomear, aliases, ativar/desativar. |
| `#/historico` | supervisor, auditor, admin | Alertas vindos do S3 em qualquer estado, com quem reconheceu/encerrou, filtros, evidência, relatório da zona e exportação CSV. |
| `#/usuarios` | admin | Cadastro de usuários, papel, desativar, redefinir senha. |

A sessão (token) fica no navegador; se expirar, volta para o login.

## B6 sem interferência

- `vendor/b6/` é cópia **intocada** do kit (inclui os testes e os demos HTML dele). Para atualizar, troque as pastas.
- Toda adaptação está em `src/adapters/b6.ts`: ocorrência → timeline do player, saída do editor → polígono da política, e um workaround para o clique direito do ZoneEditor (ver comentário no arquivo).

## Evidência simulada

O S4 mock devolve `https://s4.mock.local/...` (não existe). Enquanto for mock, o front mostra um vídeo de
demonstração (`VITE_DEMO_VIDEO` para trocar) e avisa na tela. Com um S4 real, a URL é usada como vem.

## Para não commitar esta pasta junto com o backend

Linux / macOS:
```bash
echo "frontend/" >> .git/info/exclude   # só na sua cópia local; ninguém mais é afetado
```
Windows (PowerShell): `Add-Content .git\info\exclude "frontend/"`
