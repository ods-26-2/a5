# A5 · checklist do teste das aplicações (roteiro do Prof. Álvaro, 02/12/2026)

Situação conferida em 02/12/2026 no código, na VM (`136.111.254.249:8095`) e no Kafka da nuvem (`34.66.235.91:9093`).
Legenda: **ok** = atendido e com prova; **parcial** = existe, falta prova ou um pedaço; **falta** = não atendido.

## Requisitos principais do A5

| Requisito | Situação | Prova / o que falta |
|---|---|---|
| Publica o catálogo de EPI (PPE_CATALOG) | **ok** | `ppe-a5-9` no registro; o I9 da nuvem publica com `catalog_version: ppe-a5-9` em todas as saídas desde 02/12 10:28 UTC (confirmado pelo I9) |
| Publica as zonas (ZONES) | **ok** | `zones-a5-cam0-4`. **Caminho automático confirmado em 03/12:** o S1 (`34.39.167.179`) baixou `/registro/zones-a5-cam0/4` às 14:10:56 UTC, 1 s depois do reanúncio (`Python-urllib`, HTTP 200), e confere o SHA-256. Falta a zona na câmera do P3 (`zones-a5-<source_id>-1`) |
| Publica as regras de violação (RULES) | **ok** | `rules-a5-2` anunciada; o S2 respondeu **OK** ao comando `7c899ed7-b991-4291-b58d-5bd95198dfa1` em 02/12 14:55:27 UTC, com `applied_rule_ids` `a5-zona-cam0-capacete` e `a5-zona-cam0-colete` |
| Avisa pela S3, com som e tela | **parcial** | ROUTING `routing-a5-1` publicado; som e notificação na Supervisão (HTTPS). Nenhum alerta real ainda: o S2 está no broker desde 02/12 ~14:46 UTC, mas `ods.s2.event` está vazio (`ods.s2.entity` só com `entities: []`) |
| Um profissional pode desligar o alarme | **parcial** | CLOSE pelo `ods.s3.alert_action.command`; `closed_by/at` vêm do S3 para o Histórico. **Permissão em duas barreiras:** no A5, o operador não vê o botão e o backend responde 403; no S3, teste combinado em 02/12 18:01:26 UTC: CLOSE com `actor: user:operador` (`message_id` `ec5cd4c9-e726-457f-9b6f-a7576e097f04`) voltou `ERROR` `UNAUTHORIZED_ACTOR` ("user:operador não tem permissão para CLOSE.") e o alerta `98fe6913…` não mudou. Falta o supervisor encerrar os alertas de teste e repetir com alerta real |
| Front de supervisão com a imagem da ocorrência (S4) e a descrição | **parcial** | Vídeo do S4 pelo `clip_id` (proxy `/s4-midia/`) testado com o clipe `c685a178-…` (206 video/mp4). Falta ver com um alerta real (os alertas de teste do S3 não têm `clip_id`) |

## No teste, verificar

| Item | Situação | O que fazer |
|---|---|---|
| Cada violação do gabarito virou alerta; alertas falsos | **falta** | Depende de o S2 gerar `ods.s2.event`, `source_id` fixo do P3, ≥ 15 s de vídeo sem EPI e do **gabarito** (não existe) |
| Tempo da violação no vídeo até o alerta na tela | **falta** | Medir `created_at` do alerta − `captured_at` do quadro do I9; o log do A5 agora registra a chegada de cada `ods.s3.alert` em UTC |
| Desligamento manual funciona e fica registrado | **parcial** | Funciona com alerta de teste; registrar com alerta real (Histórico + CSV) |

## Antes do teste

| Item | Situação | Observação |
|---|---|---|
| Log com horário UTC, `message_id`, `correlation_id` e erro, na saída padrão | **ok** (no ar desde 02/12 13:49 UTC) | Formato `2026-12-02T13:33:25.507Z INFO a5.bus: publicada schema=... message_id=... correlation_id=...`; uma linha por mensagem publicada, recebida e por reply |
| Envelope completo | **ok** | O A5 só publica eventos de serviço (anúncio), comandos e consultas: não tem `captured_at`, `session_id` nem `sequence` (não captura vídeo). O anúncio leva `artifact_version` no envelope (depois do deploy) |
| Versão anotada | **ok** | Commit `9616837` (no ar na VM). Artefatos: `ppe-a5-9`, `zones-a5-cam0-3`, `routing-a5-1`, `rules-a5-2` |
| Tópicos que publica e lê, com o nome da Especificação 1.0 | **ok** | [`kafka.md`](kafka.md). Divergência conhecida: o S4 responde em `ods.s4.clip.query.reply`, o b1 diz `ods.s4.clip.reply` |
| Gabarito do vídeo | **falta** | Anotar à mão, no vídeo do VER3 (`epi.mp4`): de que segundo a que segundo cada pessoa está sem capacete/colete, e quantos alertas devem sair |

## Quando o A5 conta como entregue (8 itens)

| Item | Situação | Prova |
|---|---|---|
| Roda no lugar certo (nuvem) | **ok** | VM do GCP, https://136-111-254-249.sslip.io |
| Sobe do zero com um comando | **ok** | `docker compose up -d --build` no README; repo `ods-26-2/a5` |
| Usa o barramento oficial | **ok** | Kafka da nuvem, tópico = schema |
| Mensagem válida (exemplo real passa no validador) | **ok** | `ods.s2.rules.command` `68039643-6c9b-4b7a-a17b-81183e5f646b` (02/12 13:26Z) copiado do broker: 0 erros no `ods-validator` |
| Um vizinho usou | **ok** | **I9 (VER-3), por escrito em 02/12/2026, 16:56 UTC:** "o I9 oficial roda na nuvem (VM ods-i9-b3, grupo ods-i9) e publica ods.i9.ppe_compliance com o catálogo ppe-a5-9 do A5 em todas as saídas desde 10:28 UTC. O grupo I9-inf está vazio: é registro antigo do I9 da placa, que está desligado." S2 respondeu OK à `rules-a5-2` (14:46 UTC na primeira resposta; recebida pelo A5 às 14:55:27). S1 lê com o grupo `S1-zonas-a5`; S3 respondeu ações e consultas |
| A TRA-2 aprovou | **?** | Conferir a linha do A5 na matriz de aprovação |
| Rodou dentro de uma aplicação (linha do registro preenchida) | **falta** | Teste ponta a ponta: S2 já aceita as regras; falta `source_id` fixo do P3 e o S2 gerar evento |
| Prova com link e número medido | **parcial** | Logs e este checklist; faltam latência ponta a ponta e acertos contra o gabarito |
