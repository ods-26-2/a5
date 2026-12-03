# Pendências do A5 com os outros squads

A5 · EPI Segurança · Squad VER-3 · **02/12/2026, tarde** · homologação no Kafka da nuvem (`34.66.235.91:9093`)

Substitui a versão de 02/12 de manhã. Cada bloco é uma mensagem pronta para copiar e colar no canal do squad, em ordem
de prioridade. O A5 está no ar em http://136.111.254.249:8095 (e https://136-111-254-249.sslip.io), versão `main`
`0b5c017`. Os números abaixo foram lidos no broker em 02/12, por volta das 16:40 UTC.

## O que mudou desde a manhã

- **S2:** entrou no broker da nuvem por volta de 14:46 UTC e **respondeu OK às regras do A5** (`rules-a5-2`, 14:55:27
  UTC). Ainda não gerou nenhum `ods.s2.event`: o `ods.s2.entity` só traz `entities: []`.
- **S3 (resposta de 02/12):** o alerta real traz `context` (zona, EPI, pessoa, duração) e o `clip_id` quando o S4
  manda o clipe com o `event_id` do evento do S2; se o clipe chegar depois, o S3 republica o alerta. O S3 não lê o
  registro: usa uma cópia do `routing-a5-1` (avisar se o ROUTING mudar). As caixas não vêm do S2.
- **S3:** teste conjunto feito. Os alertas de teste chegaram, e Reconhecer e Silenciar pela tela do A5 voltaram OK.
- **S4:** o vídeo do clipe abre na tela do A5 pelo `clip_id` (rota `/api/v1/clips/{id}/media`), testado com um clipe
  real.
- **S1:** o ZONES do A5 agora leva `classes: ["pessoa"]` (`zones-a5-cam0-4`), como o S1 pediu.
- **I9:** resolvido e confirmado por escrito (16:56 UTC): o oficial é o da nuvem (`ods-i9`), com `ppe-a5-9` em todas as
  saídas desde 10:28 UTC; o grupo `I9-inf` está vazio (registro antigo da placa).
- **SIS-1 (P3) e P6:** mensagens enviadas em 02/12; falta a resposta.
- **S1 (03/12):** instância `s1-a5` configurada para `zones-a5-cam0`, com o registro do A5 autorizado; baixou a
  `zones-a5-cam0-4` sozinho às 14:10:56 UTC. Na primeira versão as zonas valem já nos primeiros quadros (sem
  `ods.session.started`); versões novas valem na sessão seguinte. Aceita várias zonas por câmera.
- **Continua bloqueando o alerta real:** o `source_id` fixo do P3. Sem ele, nenhuma pessoa cai na zona do A5 e o S2 não
  tem o que avisar.

| Para | Assunto | Prioridade |
|---|---|---|
| SIS-1 (P3) | `source_id` fixo, resolução, vídeo de ≥ 15 s e horário do teste | Máxima |
| S2 | Regras OK; falta `ods.s2.event`; como o S2 sabe a zona da pessoa | Máxima |
| S1 | Resolvido o caminho automático (03/12): S1 acompanha `zones-a5-cam0` pelo registro HTTP. Falta só trocar para a câmera do P3 | Média |
| S3 | Respondido (02/12): `clip_id` e `context` confirmados; falta encerrar os alertas de teste e acompanhar o primeiro real | Média |
| S4 | **`event_id` no clipe** (sem ele o alerta não traz `clip_id`); nome da resposta; endereço fixo | Alta |
| P6 / TRA-2 | `ods.session.started`, `epi.mp4` no banco de cenários, matriz de aprovação | Média |
| I9 (VER-3) | Resolvido: confirmação por escrito recebida em 02/12, 16:56 UTC | — |
| I3 | Calibração da câmera nova | Baixa |
| TRA-1 / B2 | Retenção do broker | Baixa |
| Eduardo (MOD-2) | Ajustes no kit B6 | Baixa |

### Situação da cadeia do A5 (02/12, 16:40 UTC)

| Etapa | Situação |
|---|---|
| A5 publica PPE_CATALOG, ZONES, RULES e ROUTING | ok: `ppe-a5-9`, `zones-a5-cam0-4`, `rules-a5-2`, `routing-a5-1`, reanunciados a cada 10 min |
| I1 / I2 na Jetson (P3) | Roda sob demanda, com `source_id` que muda a cada disparo e ~3 s de vídeo |
| I9 na nuvem | ok: usa `ppe-a5-9` (29 652 mensagens retidas em `ods.i9.ppe_compliance`) |
| S1 recebe as zonas | Grupo `S1-zonas-a5` lê; `ods.s1.zone_occupancy` vazio |
| S2 aplica as regras | ok: `status: OK`, `applied_rule_ids` `a5-zona-cam0-capacete` e `a5-zona-cam0-colete` |
| S2 gera o evento | Não gerou: `ods.s2.event` com 0 mensagens |
| S3 cria o alerta e o A5 mostra | ok com alertas de teste; falta um alerta real |
| S4 grava e o A5 toca o vídeo | ok com um clipe real pelo `clip_id`; falta um clipe de um alerta real |

---

## 1. SIS-1 (P3) · Disparo do I1 para o teste do A5

**Para:** SIS-1 (P3) · **Prioridade:** Máxima · *E-mail completo enviado em 02/12; este é o lembrete.*

> Olá, SIS-1! Aqui é o Lucas, do A5 (VER-3). Retomando o e-mail de hoje: o S2 já está no broker da nuvem e aceitou as
> regras do A5. Agora, o que falta para o primeiro alerta real do A5 depende do disparo do I1:
>
> 1. **`source_id` fixo** no `./inf.sh i1 VER3` (sugestão: **`cam-epi`**). Com o nome definido, cadastramos a câmera
>    e a zona no A5, entregamos o ZONES ao S1 e reenviamos as regras ao S2.
> 2. **Resolução:** confirmar se o vídeo é **1920x1080** (as zonas vão em pixels).
> 3. **Duração:** pelo menos ~15 s com alguém sem capacete ou colete (as regras pedem 10 s seguidos). Algo como
>    `./inf.sh i1 VER3 1500`.
> 4. **Horário do teste** e, ao final, os logs dos contêineres do I1 e do I2.
>
> Correção para o `situacao_componentes.md`: o commit do A5 agora é `main` `0b5c017`. O bloqueio do S2 descrito no
> relatório caiu: o S2 respondeu OK às regras do A5 em 02/12, 14:55 UTC.
>
> Obrigado!

## 2. S2 · Regras e eventos

**Para:** S2 · **Prioridade:** Máxima

> Olá, S2! Aqui é o A5 (VER-3, EPI · Segurança). Obrigado por subirem no broker da nuvem! O A5 recebeu a resposta de
> vocês às 14:55:27 UTC: `status: OK` ao comando `rules-a5-2` (`message_id` `7c899ed7-b991-4291-b58d-5bd95198dfa1`),
> com `applied_rule_ids` `a5-zona-cam0-capacete` e `a5-zona-cam0-colete`. A parte das regras está fechada.
>
> Agora queremos garantir que o evento sai quando a cadeia rodar. Hoje `ods.s2.event` está vazio e o `ods.s2.entity`
> só traz `entities: []`, o que é esperado enquanto o I1 não roda. Temos três perguntas:
>
> 1. **Zona da pessoa.** Para saber se a pessoa está na `zona-cam0`, vocês usam o `ods.s1.zone_occupancy` do S1, o
>    artefato ZONES do A5 ou só o `zone_id` da regra? Hoje o `ods.s1.zone_occupancy` não tem nenhuma mensagem no broker.
>    Se vocês dependem dele, o evento não sai.
> 2. **Tempo.** O `min_duration_ms` (10 000) é medido pelo `captured_at` dos quadros do I9?
> 3. **Respostas repetidas.** A mesma resposta (`message_id` `2a225b87-55fb-42cc-a1e7-7fb53e309b9a`) aparece várias
>    vezes em `ods.s2.rules.reply`, que já tem 997 mensagens. Para o A5 não há problema, porque tratamos pelo
>    `correlation_id`. Mas pode ser um laço de reprocessamento do lado de vocês.
>
> **Próximo passo.** Quando o P3 fixar o `source_id` da câmera do teste (sugestão `cam-epi`), o A5 cria a zona nessa
> câmera e manda a `rules-a5-3` pelo mesmo caminho, com um `message_id` novo. Avisamos antes. Depois disso, podemos
> acompanhar um teste juntos?

## 3. S1 · Zonas e ocupação

**Para:** S1 · **Prioridade:** Alta

> Olá, S1! Aqui é o A5 (VER-3). Seguem os pontos sobre as zonas:
>
> - **Classes.** O ZONES do A5 já leva `classes: ["pessoa"]` em cada zona (`zones-a5-cam0-4`, no ar desde 02/12).
> - **Entrega.** Até vocês aceitarem `uri` com `http(s)` e o prefixo `zones-a5-`, mandamos o ZONES à mão:
>   `zones-a5-cam0-4.json`, sha256 `80c3ec1255ecdc404f2561132826af7b9f60f748c609570e1ea4e9dfc514d9b9`. O mesmo arquivo
>   está em `http://136.111.254.249:8095/registro/zones-a5-cam0/4`. Há previsão para aceitarem `http(s)`?
> - **Ocupação.** Hoje o `ods.s1.zone_occupancy` não tem nenhuma mensagem no broker. Vocês publicam ocupação para as
>   zonas do A5 quando o I2 manda trilhas? O S2 pode precisar dela para saber em que zona a pessoa está.
> - **Câmera nova.** Como combinado, as zonas vão pela câmera que o I2 publica. Pedimos ao P3 um `source_id` fixo
>   (sugestão `cam-epi`, 1920x1080). Quando sair, mandamos o `zones-a5-cam-epi-1` com o hash.

## 4. S3 · Central de alertas

**Para:** S3 · **Prioridade:** Alta

> Olá, S3! Aqui é o A5 (VER-3). Obrigado pelo teste de hoje! Os alertas de teste das 14:27 UTC chegaram na Supervisão
> do A5, e o Reconhecer e o Silenciar enviados pela tela (14:40–14:41 UTC) voltaram `OK` em
> `ods.s3.alert_action.reply`.
>
> Para o teste com alerta real, faltam três confirmações:
>
> - **`clip_id`.** O alerta que nasce de um `ods.s2.event` vai trazer o `clip_id` do S4? É por ele que a tela do A5
>   abre o vídeo. Os alertas de teste vieram sem, o que é esperado.
> - **`context`.** O alerta real vai trazer `zone_id`, `equipment_item`, `entity_id`, `duration_ms` e as caixas da
>   pessoa? Sem isso, a tela mostra o título do alerta no lugar de "Sem capacete · Área da cam0".
> - **ROUTING.** Vocês estão lendo o `routing-a5-1` do registro? A rota de `PPE_NON_COMPLIANT` é HIGH, para
>   `role:supervisor` e `role:operador`, pelos canais SOUND, SCREEN e PUSH.
>
> Quando o P3 liberar o disparo com `source_id` fixo, avisamos para acompanharem o primeiro alerta real, até o
> Encerrar.

## 5. S4 · Gravação de evidências

*Novo (02/12, resposta do S3): os clipes do S4 chegam com `event_id: null` (conferido no broker). O S3 só liga o clipe
ao alerta pelo `event_id` do evento do S2. Sem isso, o alerta real chega sem vídeo.*

**Para:** S4 · **Prioridade:** Média

> Olá, S4! Aqui é o A5 (VER-3). Obrigado pelo endereço! A tela do A5 já abre o vídeo pelo `clip_id`, pela rota
> `http://34.46.113.131:18084/api/v1/clips/{clip_id}/media`. Testamos com o clipe `c685a178-2d0c-47cf-9e18-2485522c6f7e`
> e funcionou, inclusive pulando para qualquer trecho do vídeo.
>
> - **Gravação no evento.** Quando sair um `ods.s2.event` das regras do A5 (`PPE_NON_COMPLIANT`), vocês gravam o clipe
>   sozinhos e passam o `clip_id` ao S3?
> - **Nome da resposta.** Vocês ainda respondem em `ods.s4.clip.query.reply`, e o contrato diz `ods.s4.clip.reply`. Se
>   forem mudar, avisem o dia: é só uma configuração do nosso lado.
> - **Endereço.** O `34.46.113.131:18084` é fixo até a demonstração? Se a VM reiniciar com outro IP, precisamos saber.

## 6. P6 / TRA-2 · Sessões, cenários e aprovação

**Para:** P6 (TRA-2) · **Prioridade:** Média · *Mensagem completa enviada em 02/12; este é o lembrete.*

> Olá, P6! Aqui é o Lucas, do A5 (VER-3). Retomando a mensagem de hoje:
>
> 1. **Sessão.** No teste com o vídeo do VER3, vai sair um `ods.session.started` com `sources: ["cam-epi"]` (ou o
>    nome que o P3 definir)? Hoje o tópico não tem nenhuma mensagem retida.
> 2. **Banco de cenários.** O `epi.mp4` entra no banco, com `recording_id` e os trechos com pessoa sem capacete ou
>    colete? Precisamos disso para o gabarito do A5.
> 3. **Matriz de aprovação.** Como está a linha do A5 na matriz da TRA-2? Falta alguma evidência nossa?
>
> Obrigado!

## 7. I9 · Detecção de EPI (VER-3)

**Para:** I9 · **Prioridade:** — · *Resolvido: o I9 confirmou por escrito em 02/12, 16:56 UTC. Mensagem mantida como registro.*

> Obrigado pelas respostas e pela calibração! Ficou assim: o I9 oficial é o da nuvem, com `ppe-a5-9`, e as regras do
> A5 usam a confiança que vocês calibraram (0,30/0,40, `rules-a5-2`). O S2 já aceitou essas regras.
>
> Um pedido para o item "um vizinho usou" do roteiro: vocês podem confirmar por escrito, com a data, que o I9 publica
> com o catálogo `ppe-a5-9` do A5? Uma linha no canal basta.
>
> Detalhe: o grupo de consumo `I9-inf` ainda aparece no broker. Se o I9 da placa está desligado, é só registro antigo.

## 8. I3 · Calibração

**Para:** I3 · **Prioridade:** Baixa

> Olá, I3! Aqui é o A5 (VER-3). A câmera do teste do A5 vai passar a ser a do vídeo do VER3 (`source_id` a combinar com
> o P3, sugestão `cam-epi`). Há previsão de calibrá-la? Sem calibração, as zonas seguem em pixels, o que basta para a
> demonstração.

## 9. Infra do Kafka (TRA-1 / B2)

**Para:** TRA-1 / B2 · **Prioridade:** Baixa

> Olá! Aqui é o A5 (VER-3). O broker da nuvem guarda as mensagens por cerca de um dia. Os anúncios em
> `ods.artifact.published` somem, e o A5 passou a reanunciar a cada 10 min. O `ods.session.started` também está vazio
> hoje. Seria possível deixar `ods.artifact.published` com retenção maior, ou compactado por `artifact_id`? Os
> artefatos de todos os squads dependem desse tópico.

## 10. MOD-2 · Kit de interface B6

**Para:** Eduardo (MOD-2) · **Prioridade:** Baixa

> Olá, Eduardo! Aqui é o A5 (VER-3). Integramos os quatro módulos do B6 (OverlayPlayer, ZoneEditor, AlertConsole e
> AppShell), copiados sem alterações do `ods-26-2/b6` (commit `e91dfe4`). Encontramos três detalhes:
>
> - No `b6_app_shell.ts`, a variável `statusText` é declarada e não é usada (linha 287). Com `noUnusedLocals` no
>   TypeScript, o build quebra.
> - O OverlayPlayer e o AlertConsole definem a mesma classe `.ods-btn` com estilos diferentes. Com o player aberto na
>   mesma página, os botões do console perdem o estilo. Daria para prefixar por módulo (`.ods-player-btn`,
>   `.ods-alert-btn`)?
> - O AppShell encolhe o menu e o cabeçalho quando o conteúdo é largo (falta `flex-shrink: 0`).
>
> Contornamos tudo do nosso lado, mas o ideal é corrigir no kit.
