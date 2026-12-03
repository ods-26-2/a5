# Contratos do A5 (arquitetura 6c)

Os formatos abaixo seguem o documento `ods-6cfinal` (secoes 3, 6, 7 e 8). Onde o 6c nao
define algo, o A5 usa um MOCK e a lacuna esta marcada. Modelos em
`src/a5/integrations/contracts/` (`envelope.py`, `ods.py`).

**Envelope** (secao 3): `message_type`, `message_id`, `schema`, `schema_version`, `producer`,
`published_at` + `target`, `correlation_id`, `captured_at`, `source_id`, `session_id`,
`sequence`, `artifact_version` conforme o perfil. Comando: `target` explicito, reply
obrigatoria, idempotente por `message_id`. Reply: `status` OK/ERROR e `error{code,message}`.

## Mapa das relacoes do A5 (6c de 21/10/2026 + complemento de 31/10/2026)

O A5 envia **direto a cada destino** o artefato que e dele (nao passa mais pelo I1). Recebe so do S3
(alertas e historico), do S4 (clipes) e do P6 (cameras e quadro). **I1, I9 e S2 nao enviam nada ao A5.**

| Relacao | Mensagem / artefato | Estado no A5 |
|---|---|---|
| A5 -> S1 | artefato ZONES (um por camera), `ods.artifact.published`. **METERS** com `space_id` quando o I3 tem a homografia da camera; senao PIXELS | mock (`s1_client.py`) |
| I3 -> A5 | CALIBRATION (`homography_px_to_m` 3x3, `space_id`) usada so para converter o poligono da zona | mock (`i3_client.py`, fixture `i3_calibracoes.json`) |
| A5 -> S2 | `ods.s2.rules.command` + artefato RULES: regras **temporais** (tolerancia e debounce por EPI/zona) | mock (`s2_client.py`) |
| S2 -> S3 | `ods.s2.event` consolidado (CONFIRMED/UNCERTAIN). Nao passa pelo A5; ha `POST /integracoes/simular/evento-s2` (so dev) | mock (`s3_client.receber_evento`) |
| A5 -> I9 | artefato PPE_CATALOG (itens e exigencia por zona), `ods.artifact.published` | mock (`i9_client.py`) |
| A5 -> S3 | artefato ROUTING: **A5 define a severidade** de cada (tipo de evento, status) | mock (`s3_client.publicar_routing`) |
| S3 (interno) | **calculo da severidade**: aplica o ROUTING publicado ao evento do S2 e emite `ods.s3.alert` | mock simples (aplica a rota) |
| A5 -> S3 | `ods.s3.alert_action.command` (ACKNOWLEDGE/MUTE/CLOSE) | mock com maquina de estados |
| S3 -> A5 | `ods.s3.alert` | mock (fixture 6c + extensao `context`, ver abaixo) |
| A5 -> S3 | `ods.s3.alerts.query` -> reply com `alerts` | mock: **e daqui que vem o historico** |
| S4 -> A5 | `ods.s4.clip` | mock; `media_uri` s4:// convertida em URL de demo |
| P6 -> A5 | cameras e quadro | mock (6c nao tem quadro parado) |

O A5 **nao tem mais** cliente de I1, nem recebe nada de I9/S2. O historico de alertas **nao e guardado no A5**:
vem do S3. Tudo que o A5 e dono (usuarios, EPIs, zonas, politicas, turnos, o que ja foi enviado) fica no banco.

## Barramento

Ver [`kafka.md`](kafka.md): clientes reais pelo Kafka do B2 (`A5_BUS=kafka`), divergencias entre o guia e o 6c e o que falta verificar.

## P6 -> A5 (cameras e quadro) — MOCK

O A5 precisa do P6 para (1) listar as cameras e (2) obter um quadro de cada uma, que serve
de fundo ao desenhar a zona. O 6c so tem `ods.p6.recordings.query` (fontes em `sources`) e
streaming; **nao existe chamada que devolva um quadro parado**. Por isso `P6ClientMock`
(`integrations/p6_client.py`) devolve 10 cameras fixas e um quadro SVG simulado. Pergunta
aberta ao TRA-2.

API do A5 sobre ele: `GET /cameras?somente_livres=true` e `GET /cameras/{id}/frame`.

## Zonas e banco de dados (cadastro do A5)

A zona e cadastrada no A5 (`/zonas`): `id`, `nome`, `descricao`, `camera_id` (obrigatoria,
imutavel; **uma camera pode ter varias zonas** desde 03/12, todas no mesmo ZONES da camera, que o S1
aceita), `poligono` normalizado [0,1] relativo ao quadro da camera (**vazio = quadro inteiro**) e turnos.
`GET /cameras` traz as zonas ativas de cada camera (`zonas_ids`). A politica exige a zona
ja cadastrada e guarda um retrato dela (com camera e resolucao) em cada versao. Alterar
poligono/nome da zona gera nova versao da politica e republica ZONES (S1), RULES (S2) e PPE_CATALOG (I9).
Tudo isso fica no banco (`A5_DATABASE_URL`, padrao SQLite `a5.db`): usuarios, sessoes, EPIs, entradas de catalogo, zonas,
politicas (todas as versoes), turnos e o ultimo artefato enviado a cada destino.

## A5 -> S1, S2, I9, S3 (artefatos publicados)

Quem monta e envia: `modules/publicacao/service.py` (`PublicacaoService.sincronizar()`). Roda ao salvar politica,
criar/alterar/desativar zona, criar/alterar EPI e na partida do backend. **So envia o que mudou** desde o ultimo
envio bem-sucedido (guardado na tabela `artefatos_publicados`), entao reiniciar nao reenvia nada e uma falha e
tentada de novo na proxima chamada (ou em `POST /integracoes/sincronizar`). O que cada destino recebeu, com
descritor e conteudo, esta em `GET /integracoes/artefatos` (e na tela de Politicas).

Cada artefato leva o descritor de `ods.artifact.published`: `artifact_id`, `artifact_version` (`<id>-<n>`),
`kind`, `owner` = A5, `uri` (`registry://a5/<id>/<n>`, **fabricada: nao existe registro**), `hash_sha256`,
`valid_from`, `schema_version`.

**ZONES -> S1** (um artefato por camera, `artifact_id` = `zones-a5-<camera>`, `coordinates` PIXELS, `source_ids` com
exatamente uma camera): `zones[]` com `zone_id`, `name`, `polygon` em pixels do quadro bruto (zona sem area desenhada
vai como os 4 cantos do quadro), `enter_hysteresis_ms`, `exit_hysteresis_ms` (assumidos 500 e 1500, em
`A5_ZONA_HISTERESE_*`). Camera que ficou sem zona ativa recebe `zones: []`.

**RULES -> S2** (`ods.s2.rules.command`, `artifact_id` = `rules-a5`): o comando **substitui o conjunto inteiro**, entao
vao sempre as regras de todas as zonas ativas. Uma regra por EPI exigido:
`{"rule_id": "a5-<zona>-<epi>", "event_type": "PPE_NON_COMPLIANT", "zone_id", "equipment_item", "min_duration_ms"
(= tolerancia da politica), "debounce_ms"}` (debounce assumido 2000, `A5_DEBOUNCE_MS`).

**PPE_CATALOG -> I9** (`artifact_id` = `ppe-a5`): `items[]` = todos os EPIs ativos do catalogo
(`equipment_item`, `name`, `class_aliases`) e `required[]` = por zona, os EPIs exigidos.

**ROUTING -> S3** (`artifact_id` = `routing-a5`): ver abaixo.

### Onde o A5 se afasta do 6c (a combinar)

| Campo | 6c | O que o A5 faz |
|---|---|---|
| `rules[].min_confidence`, `uncertain_below` | obrigatorios | **envia o padrao do A5**: 0,30 e 0,40, calibrados pelo I9 em 02/12 (a confianca do ABSENT nunca passa de 0,62; os 0,70/0,85 do exemplo do 6c nunca disparariam). `A5_REGRA_MIN_CONFIDENCE`/`A5_REGRA_UNCERTAIN_BELOW`; a politica continua definindo so a tolerancia |
| `rules[].class` | opcional | nao envia (saiu a classe de pessoa) |
| `PPE_CATALOG.items[].body_part` | aparece no exemplo (orienta a regra relacional do I9) | **nao envia**, por decisao do VER-3 (saiu a parte do corpo); confirmar com o I9 que dispensa |
| `PPE_CATALOG.items[].class_aliases` | nao existe | **extra**: nomes de classe que o detector pode emitir; pedir ao I9 se quer |
| ZONES `enter/exit_hysteresis_ms` | obrigatorios | valores padrao do A5 (500/1500), a confirmar |
| `uri` do registro | registro de artefatos | o A5 serve em `/registro/<id>/<n>` (`A5_REGISTRY_BASE_URL`) |
| RULES | artefato + comando | o artefato e anunciado ao nascer (o S2 carrega na partida); o comando vai na partida do A5 e a cada versao, repetido so sem reply e com o mesmo `message_id` |

## S3 -> A5 (`ods.s3.alert`)

`alert_id`, `event_id` (opcional), `title`, `message`, `severity` HIGH/MEDIUM/LOW, `recipients`
(`user:`/`group:`/`role:`), `channels` (SOUND/SCREEN/PUSH), `clip_id`, `state`
CREATED/ACKNOWLEDGED/MUTED/CLOSED, `created_at`, `acknowledged_by/at`, `muted_until`,
`closed_by/at`. **Nao traz** zona, pessoa, EPI, caixas nem duracao, e agora nao ha S2/I9 para completar. Esses dados sobem pela cadeia (I1 -> I9 -> S2) e o **S3 apenas os repassa** no alerta; o A5 nao os calcula. O 6c ainda nao define o campo: o A5 assume `context` (`zone_id`, `entity_id`, `equipment_item`, `duration_ms`, `boxes` normalizadas [0,1]) e mocka no fixture (`ContextoAlerta`).
Mapeamento de tela: HIGH=alta, MEDIUM=media, LOW=baixa (nao existe "critica").

## A5 -> S3 (`ods.s3.alert_action.command`)

`alert_id`, `action` (ACKNOWLEDGE | MUTE | CLOSE), `actor` (`user:<id>`), `mute_until` (obrigatorio
em MUTE; padrao `A5_SILENCIO_PADRAO_MINUTOS`=15), `reason`. Reply `{status, alert_id, state}` ou
erro `ALERT_NOT_FOUND` / `INVALID_TRANSITION` (a API do A5 responde 404 / 409).
- Reconhecer = ACKNOWLEDGE; Silenciar = MUTE; **Desligar alarme = CLOSE** (o 6c nao tem outro
  comando). O A5 nao registra a acao: o S3 grava `acknowledged_by/at` e `closed_by/at` e o historico le de la.
  O 6c nao devolve quem silenciou nem o motivo do CLOSE (so `muted_until`): pedir ao S3 se for necessario.

## A5 -> S3 (`ods.s3.alerts.query`) — historico de alertas

Query `{from_at, to_at, state, severity, limit<=500}`; reply `{status, alerts[<payload de ods.s3.alert>], next_from_at}`.
O A5 usa periodo, estado e severidade no S3 e filtra **zona** e **usuario** localmente (zona vem do `context` do alerta;
usuario = quem reconheceu ou encerrou). Relatorio por zona e CSV saem desse mesmo resultado. Mock:
`S3ClientMock.consultar_alertas` sobre o fixture (7 alertas, em todos os estados). Paginacao (`next_from_at`) ainda nao usada.

## S3 <-> A5 (contrato do S3 de 30/10/2026, commit f8ee037)

Documento `CONTRATOS_S3_PARA_APLICACOES.pdf` do S3. O que mudou no A5 por causa dele:

| Assunto | Contrato do S3 | No A5 |
|---|---|---|
| ROUTING | **uma rota por `event_type`**; arquivo JSON por build, versao em `artifact_version` | uma rota so (`min_status` CONFIRMED, ou UNCERTAIN se "incluir duvida"); `GET /integracoes/s3/routing` baixa o arquivo, versao no cabecalho `X-Artifact-Version` |
| Permissoes | A5 entrega arquivo `members` + `actions` (ACKNOWLEDGE/MUTE/CLOSE); sem arquivo qualquer `user:` age | `GET /integracoes/s3/permissoes` gera o arquivo dos usuarios ativos por papel |
| ACK | so em CREATED | mock do S3 alinhado (antes aceitava em MUTED) |
| Erros | ALERT_NOT_FOUND, INVALID_TRANSITION, UNAUTHORIZED_ACTOR, INVALID_PAYLOAD, INVALID_MESSAGE | API: 404 / 409 / 403 / 422 |
| Historico | `from_at` inclusivo, `to_at` exclusivo, ordem created_at+alert_id, `limit` 1..500, `next_from_at` | mock e cliente seguem a paginacao; a tela ordena do mais novo ao mais antigo |
| Campos do alerta | sem zona, pessoa, EPI, duracao nem caixas | **A5 le zona, EPI e duracao do texto da mensagem** (que ele proprio define no ROUTING); pessoa e caixas ficam vazias. Provisorio |
| Som e push | S3 so publica `channels`; **o backend do A5 toca o som e manda o push**, para em ACK/MUTE/CLOSE e volta quando `muted_until` passa | tela Supervisao: botao "Ativar som e notificacoes" (bipe + Notification do navegador), so para destinatarios; volta ao fim do silencio |
| MUTE vencido | alerta continua MUTED (S3 sem temporizador) | a tela usa `silenciado_ate` para voltar a avisar |
| Desligar | e CLOSE | ja era |
| Idempotencia | mesmo `message_id` = mesma resposta | comandos do A5 ja levam `message_id` UUID |

### Severidade (ROUTING)

O A5 **define** severidade, destinatarios e canais (tela *Severidade*, `GET/PUT /severidade`; cada salvamento republica
o ROUTING). O S3 **calcula** cada alerta aplicando a rota ao `ods.s2.event`. Como o S3 aceita uma rota por tipo de evento,
**nao ha severidade diferente para "duvida"**: ou a duvida nao gera alerta, ou gera com a mesma severidade.
Padrao em `modules/politica_violacao/routing.py` (HIGH, supervisor e operador, som/tela/push, so confirmado).

## A5 -> S1 (ZONES e homografia)

O poligono e desenhado normalizado [0,1]; o A5 converte para pixels do quadro da calibracao e, com a
`homography_px_to_m` do I3, para metros. ZONES sai com `coordinates: METERS` e `space_id` da calibracao.
Camera sem calibracao (ou `A5_ZONAS_COORDENADAS=PIXELS`) vai em PIXELS, como antes. Um artefato por camera
(`source_ids` com uma camera so), com dedupe por hash.
O registro de artefatos nao existe: `uri` e fabricada.

## S4 -> A5 (`ods.s4.clip`)

`clip_id`, `event_id`, `media_type` CLIP/SNAPSHOT, `media_uri`, `start_at`, `end_at`,
`points_of_interest[{at,label}]`, `hash_sha256`, `expires_at`. O S4 grava sozinho todo
`ods.s2.event` CONFIRMED/UNCERTAIN em STARTED; o alerta aponta o clipe por `clip_id`. O S4 so
entrega a midia; as caixas sao desenhadas pelo player do B6.

## Pontos a validar com outros squads

- **Contrato do S3 de 30/10:** (a) o alerta nao traz zona/EPI/duracao: o S3 pode repassar os campos do evento, ou o A5 consome `ods.s2.event`?; (b) como o arquivo ROUTING informa a versao (o exemplo so tem `routes`); (c) `recipients` com `role:operador`/`role:administrador` precisam bater com o arquivo de permissoes; (d) pessoa e caixas (RF do overlay) ficam sem fonte; (e) o `clip_id` chega depois, por republicacao.
- **Complemento 31/10 (severidade e homografia):** (a) o 6c nao lista o A5 como consumidor de CALIBRATION: confirmar com I3/B5, ou mandar PIXELS e deixar o S1 projetar (`A5_ZONAS_COORDENADAS=PIXELS`);
  (b) ZONES por camera ou por `space_id`?; (c) o ROUTING casa so por `event_type`+`min_status`, entao a severidade nao varia por EPI/zona (precisaria de `equipment_item`);
  (d) a regra real de calculo do S3 e desconhecida (o mock so aplica a rota); (e) `ods.s2.event` e S2->S3, o A5 so simula em dev.

- **TRA-2 (P6):** existe forma de obter um quadro parado por camera? Quem fornece a lista de cameras?
- **VER-6 (S1, S2):** S2 aceita regra sem `min_confidence`/`uncertain_below` (usa padrao dele)? S1 precisa de histerese
  por zona ou aceita o padrao? S1 aceita `zones: []` para aposentar uma camera?
- **VER-3 (I9):** quer `class_aliases` no catalogo? Dispensa `body_part`?
- **S3 (historico):** o alerta pode devolver quem silenciou e o motivo do CLOSE? Qual a paginacao de `alerts.query`?
- **Geometria da zona:** o A5 cadastra a zona; confirmar com os squads quem e dono do poligono.
- **S3 (repasse no alerta):** definir nome e formato do campo com zona, pessoa, EPI, duracao e caixas que o S3 repassa (hoje: `context` assumido).
- **Caixas e instante do clipe:** de onde vem o bbox e como ele se liga ao instante do clipe do S4.
- **`media_uri` do S4:** como o front reproduz (hoje: URL de demonstracao).
