# A5 · checklist do teste das aplicações (roteiro do Prof. Álvaro, 02/12/2026)

Situação conferida em 02/12/2026 no código, na VM (`136.111.254.249:8095`) e no Kafka da nuvem (`34.66.235.91:9093`).
Legenda: **ok** = atendido e com prova; **parcial** = existe, falta prova ou um pedaço; **falta** = não atendido.

## Requisitos principais do A5

| Requisito | Situação | Prova / o que falta |
|---|---|---|
| Publica o catálogo de EPI (PPE_CATALOG) | **ok** | `ppe-a5-9` no registro; o I9 publica com `catalog_version: ppe-a5-9` |
| Publica as zonas (ZONES) | **ok** | `zones-a5-cam0-3`; grupo `S1-zonas-a5` lê. A zona está na `cam0`, e a cadeia I1 → I9 roda em `inf-VER3-<hora>` (ver pendências do P3) |
| Publica as regras de violação (RULES) | **parcial** | `rules-a5-2` sai depois do deploy (código pronto, 145 testes). O S2 nunca respondeu: `rules-a5` ainda não está no registro da VM |
| Avisa pela S3, com som e tela | **parcial** | ROUTING `routing-a5-1` publicado; som e notificação na Supervisão (HTTPS). Nenhum alerta real: sem `ods.s2.event`, o S3 não cria alerta |
| Um profissional pode desligar o alarme | **parcial** | CLOSE pelo `ods.s3.alert_action.command` (testado com alertas de teste do S3); `closed_by/at` vêm do S3 para o Histórico. Falta repetir com alerta real |
| Front de supervisão com a imagem da ocorrência (S4) e a descrição | **parcial** | Descrição e consulta de clipe ok. O S4 não divulga endereço HTTP: a tela diz que a gravação existe, sem vídeo |

## No teste, verificar

| Item | Situação | O que fazer |
|---|---|---|
| Cada violação do gabarito virou alerta; alertas falsos | **falta** | Depende de S2 no broker, `source_id` fixo do P3, ≥ 15 s de vídeo sem EPI e do **gabarito** (não existe) |
| Tempo da violação no vídeo até o alerta na tela | **falta** | Medir `created_at` do alerta − `captured_at` do quadro do I9; o log do A5 agora registra a chegada de cada `ods.s3.alert` em UTC |
| Desligamento manual funciona e fica registrado | **parcial** | Funciona com alerta de teste; registrar com alerta real (Histórico + CSV) |

## Antes do teste

| Item | Situação | Observação |
|---|---|---|
| Log com horário UTC, `message_id`, `correlation_id` e erro, na saída padrão | **ok (depois do deploy)** | Formato `2026-12-02T13:33:25.507Z INFO a5.bus: publicada schema=... message_id=... correlation_id=...`; uma linha por mensagem publicada, recebida e por reply |
| Envelope completo | **ok** | O A5 só publica eventos de serviço (anúncio), comandos e consultas: não tem `captured_at`, `session_id` nem `sequence` (não captura vídeo). O anúncio leva `artifact_version` no envelope (depois do deploy) |
| Versão anotada | **parcial** | Commit: fazer commit/push das mudanças de 02/12 e anotar o hash. Artefatos hoje: `ppe-a5-9`, `zones-a5-cam0-3`, `routing-a5-1`, `rules-a5-2` (depois do deploy) |
| Tópicos que publica e lê, com o nome da Especificação 1.0 | **ok** | [`kafka.md`](kafka.md). Divergência conhecida: o S4 responde em `ods.s4.clip.query.reply`, o b1 diz `ods.s4.clip.reply` |
| Gabarito do vídeo | **falta** | Anotar à mão, no vídeo do VER3 (`epi.mp4`): de que segundo a que segundo cada pessoa está sem capacete/colete, e quantos alertas devem sair |

## Quando o A5 conta como entregue (8 itens)

| Item | Situação | Prova |
|---|---|---|
| Roda no lugar certo (nuvem) | **ok** | VM do GCP, https://136-111-254-249.sslip.io |
| Sobe do zero com um comando | **ok** | `docker compose up -d --build` no README; repo `ods-26-2/a5` |
| Usa o barramento oficial | **ok** | Kafka da nuvem, tópico = schema |
| Mensagem válida (exemplo real passa no validador) | **ok** | `ods.s2.rules.command` `68039643-6c9b-4b7a-a17b-81183e5f646b` (02/12 13:26Z) copiado do broker: 0 erros no `ods-validator` |
| Um vizinho usou | **ok** | I9 (VER-3) publica com `ppe-a5-9` e confirmou por mensagem em 02/12; S1 tem o grupo `S1-zonas-a5`; S3 respondeu ações e consultas. Pedir confirmação por escrito, com data |
| A TRA-2 aprovou | **?** | Conferir a linha do A5 na matriz de aprovação |
| Rodou dentro de uma aplicação (linha do registro preenchida) | **falta** | Teste ponta a ponta bloqueado pelo S2 |
| Prova com link e número medido | **parcial** | Logs e este checklist; faltam latência ponta a ponta e acertos contra o gabarito |
