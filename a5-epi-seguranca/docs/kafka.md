# A5 e o barramento (Kafka da nuvem)

Referências: *Guia de Uso do Kafka — Transporte de Eventos (B2)*, Especificação 6c, contrato do S3 de 30/10/2026,
*Guia de uso das bibliotecas ods-validator* (TRA-2) e o aviso de 23/11/2026 sobre o ambiente de homologação.

## Ambiente de homologação (aviso de 23/11)

As camadas 1 e 2 (Plataforma e Inferência) rodam na Jetson. Os demais componentes, A5 incluído, rodam na nuvem. As
camadas 2 a 4 usam o **Kafka da nuvem**:

```
A5_KAFKA_BOOTSTRAP=34.66.235.91:9093
```

O A5 roda na VM do GCP `136.111.254.249` (frontend e `/registro` na porta **8095**, liberada no firewall).

## Ligar

O `docker-compose.yml` da raiz já usa estes valores. Para rodar fora do Docker, coloque em `a5-epi-seguranca/.env`:

```
A5_BUS=kafka
A5_KAFKA_BOOTSTRAP=34.66.235.91:9093
A5_REGISTRY_BASE_URL=http://136.111.254.249:8095/registro
A5_KAFKA_GROUP_ID=A5-backend-<seu-nome>   # teste local: group.id próprio, para não dividir mensagens com o A5 da nuvem
```

Com `A5_BUS=kafka`, os clientes de **S1, S2, I9, S3 e S4** falam pelo barramento. **P6 (câmeras) e I3 (calibração)
continuam mock.** Para manter um componente em mock com o Kafka ligado, use `A5_<C>_CLIENT=mock`
(ex.: `A5_S2_CLIENT=mock`). Para ligar um componente só, use `A5_<C>_CLIENT=kafka`.

## O que existe no broker (conferido em 27/11/2026)

| Tópico | Situação |
|---|---|
| `ods.artifact.published` | só anúncios do I3 (`CALIBRATION`); **nenhum do A5** até então (causa da cobrança do I9) |
| `ods.s3.alert`, `ods.s3.alert_action.reply`, `ods.s3.alerts.reply` | **S3 no ar**: responde ação e consulta; o A5 consultou e recebeu os alertas de teste |
| `ods.i9.ppe_compliance` | I9 publicando com `catalog_version: null` (sem o PPE_CATALOG do A5) |
| `ods.s4.clip` | S4 publicando clipes |
| `ods.s2.rules.command` / `.reply` | tópicos existem, **sem mensagens**: o S2 ainda não responde |
| `ods.s4.clip.query` / `ods.s4.clip.query.reply` | **S4 responde** (criados em 27/11). A reply usa `ods.s4.clip.query.reply`, não o `ods.s4.clip.reply` do b1; o A5 segue o S4 (`A5_S4_CLIP_REPLY_SCHEMA`) |

## O que o A5 publica e consome

| Mensagem | Sentido | Observação |
|---|---|---|
| `ods.artifact.published` | A5 → todos | anuncia ZONES (por câmera), PPE_CATALOG, ROUTING e RULES; o payload é o descritor |
| `ods.s2.rules.command` | A5 → S2 | reply `ods.s2.rules.reply`; a RULES só é anunciada depois do `OK` |
| `ods.s3.alert_action.command` | A5 → S3 | reply `ods.s3.alert_action.reply`; chave de partição = `alert_id` |
| `ods.s3.alerts.query` | A5 → S3 | reply `ods.s3.alerts.reply`, paginada por `next_from_at` |
| `ods.s3.alert` | S3 → A5 | atualiza o alerta pelo `alert_id`; ignora `sequence` menor |
| `ods.s4.clip` / `ods.s4.clip.query` | S4 ↔ A5 | cache do descritor; consulta por `clip_id` se ainda não chegou; reply em `ods.s4.clip.query.reply` |

O nome do tópico é o próprio schema (6c: "um tópico por schema"), o mesmo usado por todos no broker.

### Artefatos e destinatários

| Artefato | `artifact_id` | Quem usa |
|---|---|---|
| ZONES | `zones-a5-<camera>` | S1 |
| PPE_CATALOG | `ppe-a5` | I9 (itens com `class_aliases` e EPIs exigidos por zona) |
| ROUTING | `routing-a5` | S3 |
| RULES | `rules-a5` | S2 (também por `ods.s2.rules.command`) |

## Registro de artefatos (`uri` do descritor)

O conteúdo não viaja no anúncio: o consumidor baixa o artefato pela `uri`. Como não existe o registro de B5, o A5 serve
o conteúdo em `GET /registro/<artifact_id>/<n>` (sem login, só a versão vigente; versão antiga responde 410).

- `A5_REGISTRY_BASE_URL` precisa ser um endereço **HTTP alcançável pelos outros squads**. Na VM:
  `http://136.111.254.249:8095/registro` (o nginx do frontend repassa para o backend). Sem essa variável a `uri` fica
  `registry://a5/...`, que nenhum consumidor consegue ler.
- O corpo é o JSON canônico do conteúdo (UTF-8, chaves ordenadas, sem espaços). O `hash_sha256` do descritor é o
  SHA-256 **desses bytes**, para o consumidor conferir o que baixou. O cabeçalho `X-Artifact-Hash` repete o hash.

Exemplo (I9):

```bash
curl http://136.111.254.249:8095/registro/ppe-a5/1
```

## Quando o A5 publica

- **A cada mudança** em zona, política, catálogo ou severidade, só o que mudou ganha versão nova.
- **Na partida (com Kafka):** a publicação roda em segundo plano, então a API sobe na hora. O A5 publica o que mudou e
  **reanuncia a versão vigente de todos os artefatos** (mesma versão, `uri` com o `A5_REGISTRY_BASE_URL` atual). Assim o
  I9, ou quem subiu depois, recebe o anúncio de novo. `A5_REANUNCIAR_NA_PARTIDA=false` desliga.
- **A cada `A5_RESINCRONIZAR_S` (padrão 60 s):** o A5 tenta de novo o que falhou, por exemplo a RULES enquanto o S2
  não responde. O que já foi entregue não é reenviado.
- **Na hora (manual):** `POST /integracoes/reanunciar` (supervisor ou administrador) repete os anúncios.
  `POST /integracoes/sincronizar` reenvia o que mudou.

A RULES é a última da fila: enquanto o S2 não responde, cada tentativa espera até cerca de 20 s (10 s mais um reenvio)
e não atrasa ZONES, PPE_CATALOG nem ROUTING. Salvar uma política também espera essa reply. Se isso atrapalhar a
demonstração, use `A5_S2_CLIENT=mock` até o S2 subir.

## Validação de contrato (ods-validator, TRA-2)

Toda mensagem que o A5 publica passa pelo `ods-validator` (`requirements.txt`, versão 0.1.1, schemas `v0.1.1` do
`ods-26-2/b1`) **antes** de ir ao Kafka. Se estiver fora do contrato, a mensagem não é enviada, o erro vai para o log e
a API responde 503 com o motivo. Schema que a biblioteca não conhece passa sem validar. `A5_VALIDAR_CONTRATOS=false`
desliga a validação (não recomendado).

O teste `test_mensagens_que_o_a5_publica_passam_no_ods_validator` confere o anúncio, o comando de regras, a ação e a
consulta ao S3 e a consulta ao S4 contra os schemas. Rode `pytest` a cada build, como pede o guia. Pela linha de
comando:

```bash
ods-validate mensagem.json
```

Observações do contrato que afetam o A5:

- `alert_id` (ação no S3) e `clip_id` (consulta ao S4) precisam ser UUID.
- `actor` precisa seguir o padrão `user:<id>`.
- Em `MUTE`, o campo `mute_until` é obrigatório.

## Como segue o guia do Kafka

- O endereço do broker, o `group.id` (`A5-backend`) e os nomes de tópico são configuráveis; nada fica fixo no código.
- Todo envelope recebido passa pelos três níveis do guia (JSON válido; campos obrigatórios, schema e versão `1.x`;
  payload objeto). Se falhar, é descartado e o motivo vai para o log.
- `message_id` repetido é descartado (a entrega é pelo menos uma vez).
- Pedido sem reply no prazo (`A5_KAFKA_REPLY_TIMEOUT_S`, 10 s) é reenviado **uma vez com o mesmo `message_id`**; depois
  a API responde 504. Com o broker fora, responde 503.
- O `poll` é de 1 s, com espera de 1 s após erro de leitura. Tópico inexistente gera aviso uma vez só, sem laço apertado.
- Nada de mídia no payload: o clipe é só referência (`media_uri`).

## Pendências com outros squads

1. **S2:** ainda não responde `ods.s2.rules.command`. Sem o `OK`, a RULES não é anunciada (o A5 tenta a cada 60 s).
2. **S4:** a reply da consulta sai em `ods.s4.clip.query.reply`, mas o contrato (b1/ods-validator) diz `ods.s4.clip.reply`.
   O A5 aceita o nome que o S4 usa hoje. Se o S4 alinhar ao contrato, configure `A5_S4_CLIP_REPLY_SCHEMA=ods.s4.clip.reply`.
3. **I9:** confirmar que lê a `uri` HTTP e o formato do PPE_CATALOG (`items[].equipment_item`, `name`, `class_aliases`;
   `required[].zone_id`, `items`).
4. **S3:** o campo `context` (zona, EPI, caixas) do alerta ainda não está no contrato.
