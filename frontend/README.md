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

## Kit B6 (MOD-2)

O front usa os quatro módulos do kit, copiados sem alterações em `vendor/b6/` (versões em `vendor/b6/LEIA-ME.md`):

| Módulo | Onde |
|---|---|
| B6.1 OverlayPlayer | Supervisão: gravação do alerta com a caixa da pessoa |
| B6.2 ZoneEditor | Zonas: desenho da área sobre a imagem da câmera |
| B6.3 AlertConsole | Supervisão: lista de alertas, filtros, Reconhecer/Silenciar/Encerrar e "Reconhecer Todos" |
| B6.4 AppShell | Casca de todas as telas: cabeçalho e menu lateral |

- Toda adaptação está em `src/adapters/b6.ts` (ocorrência → cartão do console, já com HTML escapado, porque o console
  usa `innerHTML`; rotas → menu; ocorrência → timeline do player; saída do editor → polígono).
- O visual segue o do A5 por cima das classes `ods-*`, em `src/styles.css`. Estão escondidos o painel da Jetson do
  AppShell (o A5 roda na nuvem e não recebe telemetria da placa) e o botão de tema (as telas do A5 só têm tema
  escuro).
- Ajustes por causa do kit (detalhes no `LEIA-ME.md`): `noUnusedLocals` desligado no `tsconfig.json` (variável sem
  uso no AppShell) e os botões do console restaurados no CSS (o player e o console usam a mesma classe `.ods-btn`).

## Textos da tela

Os nomes que aparecem para o usuário saem de `src/rotulos.ts`: nome do equipamento em vez do código, nome da zona,
perfis com inicial maiúscula, gravidade e situação em português. Siglas dos componentes (S1, S2, I9…) e códigos de
contrato não aparecem nas telas. A exceção é o bloco recolhido "Detalhes técnicos" em Políticas, visível só para quem
configura, que mostra o que foi enviado a cada sistema.

## Gravação (evidência)

Com o S4 real, o clipe chega como `s4://...`, sem endereço para tocar: a Supervisão avisa que há gravação e o Histórico
mostra "gravada". Com `A5_S4_PLAYBACK_BASE` no backend, o vídeo toca. Em desenvolvimento, o S4 mock devolve
`https://s4.mock.local/...` e o front mostra um vídeo de demonstração (`VITE_DEMO_VIDEO` para trocar).

## Para não commitar esta pasta junto com o backend

Linux / macOS:
```bash
echo "frontend/" >> .git/info/exclude   # só na sua cópia local; ninguém mais é afetado
```
Windows (PowerShell): `Add-Content .git\info\exclude "frontend/"`
