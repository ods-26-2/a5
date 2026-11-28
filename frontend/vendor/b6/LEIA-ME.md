# vendor/b6 — kit B6 (MOD-2), cópia sem alterações

Estes arquivos vêm do repositório `b6-main` e **não devem ser editados aqui**.
Para atualizar, substitua as pastas `b6-overlay-player/`, `b6-zone-editor/`, `b6-alert-console/`
e `b6-app-shell/` pela versão nova. Toda adaptação ao A5 fica em `src/adapters/b6.ts` (e o visual,
em `src/styles.css`, por cima das classes `ods-*`).

`b6-alert-console/` (B6.3) e `b6-app-shell/` (B6.4) vieram do repositório `ods-26-2/b6`, branch
`main`, commit `e91dfe4` (28/11/2026).

Versão atual: a de 14/10/2026, em que o editor de zonas passou a ignorar o clique
direito ao adicionar pontos, a arrastar pontos e a zona inteira, a inserir vértice
na aresta e a apagar ponto ou zona com o botão direito. A solução provisória que o
A5 tinha para o clique direito foi removida.

Os demos originais continuam funcionando com `npm run dev`:
- http://localhost:5173/vendor/b6/b6-overlay-player/index.html
- http://localhost:5173/vendor/b6/b6-zone-editor/index.html

## Ajuste no A5 por causa do kit

`b6-app-shell/b6_app_shell.ts` declara `statusText` sem usar (linha 287). Como o vendor não é
editado, o `tsconfig.json` do A5 desliga `noUnusedLocals` (o `noUnusedParameters` segue ligado).
Falta avisar o MOD-2; quando corrigirem, dá para religar.

`b6-overlay-player` e `b6-alert-console` definem a mesma classe `.ods-btn` com estilos diferentes;
quando o player abre, o CSS dele vence e os botões do console perdem o estilo. O A5 restaura os do
console em `src/styles.css` (`#alert-console-host .ods-btn`). Vale avisar o MOD-2 (prefixar as classes
por módulo).
