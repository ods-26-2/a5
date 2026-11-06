# A5 e o barramento (Kafka do B2)

Referência: *Guia de Uso do Kafka — Transporte de Eventos (B2)*, Especificação 6c e contrato do S3 de 30/10/2026.

## Ligar

Por padrão o A5 roda com mocks (sem broker). Para usar o Kafka do projeto, no `a5-epi-seguranca/.env`:

```
A5_BUS=kafka
A5_KAFKA_BOOTSTRAP=172.18.4.56:9092       # Kafka da Jetson; acessível apenas pela rede interna do Dcomp
A5_REGISTRY_BASE_URL=http://<host-do-a5>:8000/registro
```

Com Docker, o `docker-compose.yml` da raiz já define essas variáveis (Kafka em `172.18.4.56:9092` e registro em `http://172.18.4.56:8095/registro`).

Com `A5_BUS=kafka` os clientes de **S1, S2, I9, S3 e S4** passam a falar pelo barramento. **P6 (câmeras) e I3 (calibração)
continuam mock**. Dá para ligar um componente só: `A5_S3_CLIENT=kafka`. Instale `pip install -r requirements.txt` (inclui
`confluent-kafka`, a biblioteca recomendada para Python no guia). Sem `A5_BUS=kafka` a biblioteca nem é carregada.

## O que o A5 publica e consome

| Mensagem | Sentido | Tópico | Observação |
|---|---|---|---|
| `ods.artifact.published` | A5 → todos | `ods.artifact.published` | anuncia ZONES (por câmera), RULES, PPE_CATALOG e ROUTING; payload = descritor |
| `ods.s2.rules.command` | A5 → S2 | idem | reply `ods.s2.rules.reply`; a versão só é anunciada depois do `OK` |
| `ods.s3.alert_action.command` | A5 → S3 | idem | reply `ods.s3.alert_action.reply`; chave de partição = `alert_id` |
| `ods.s3.alerts.query` | A5 → S3 | idem | reply `ods.s3.alerts.reply`, paginada por `next_from_at` |
| `ods.s3.alert` | S3 → A5 | idem | atualiza o alerta pelo `alert_id`; ignora `sequence` menor |
| `ods.s4.clip` / `ods.s4.clip.query` | S4 ↔ A5 | idem | cache do descritor; consulta por `clip_id` se ainda não chegou |

Tópico = schema (6c: "um tópico por schema").

## Como segue o guia

- Endereço do broker, `group.id` (`A5-backend`) e nomes de tópico são configuráveis, nada fixo no código.
- Todo envelope recebido passa pelos três níveis do guia (JSON válido; campos obrigatórios, schema e versão `1.x`; payload objeto). Se falhar, é descartado e o motivo vai para o log.
- `message_id` repetido é descartado (a entrega é pelo menos uma vez).
- Pedido sem reply no prazo (`A5_KAFKA_REPLY_TIMEOUT_S`, 10 s) é reenviado **uma vez com o mesmo `message_id`** (o S3 responde igual, sem repetir o efeito); depois a API responde 504. Broker fora: 503.
- `poll` de 1 s e espera de 1 s após erro de leitura; nada de laço apertado (crédito do Google Cloud).
- Nada de mídia no payload: o clipe é só referência (`media_uri`).

## Divergências entre o guia do Kafka e o 6c (perguntar ao TRA-1)

1. **Nome dos tópicos.** O guia sugere `ods.alerta.emitido`, `ods.regra.evento_consolidado`, `ods.epi.conformidade_avaliada`…; o 6c e o S3 usam
   `ods.s3.alert`, `ods.s2.event`, `ods.i9.ppe_compliance`. O A5 segue o 6c. Se o TRA-1 adotar os nomes do guia, basta
   `A5_KAFKA_TOPIC_MAP={"ods.s3.alert":"ods.alerta.emitido", ...}` (todos os componentes precisam concordar).
2. **Campo de tempo.** O guia lista `occurred_at` como obrigatório; o 6c usa `published_at` (e `captured_at`). O A5 envia `published_at`;
   `A5_KAFKA_ENVELOPE_OCCURRED_AT=true` envia também `occurred_at` com o mesmo valor. O A5 aceita receber qualquer um dos dois.
3. **Comandos e consultas** (`ods.s3.alert_action.command`, `.reply`…) e o **artefato** não aparecem na lista de tópicos do guia.

## Registro de artefatos

O 6c manda o consumidor recarregar o artefato pela `uri` do descritor (registro de B5, que não existe). Enquanto isso o A5
serve o conteúdo em `GET /registro/<artifact_id>/<n>` (sem login, só a versão vigente). Defina `A5_REGISTRY_BASE_URL` com o
endereço que os outros squads alcançam; sem isso a `uri` continua `registry://a5/...`.

## O que NÃO foi verificado

O ambiente de desenvolvimento não alcança `172.18.4.56:9092` (rede interna do Dcomp). A integração foi testada com um Kafka falso em memória
(produtor, consumidor, request/reply, descarte de lixo, reenvio) e a subida com a biblioteca real foi conferida contra um
endereço inalcançável (o A5 sobe e o `/health` mostra `barramento: erro`). **Falta rodar contra o broker real** e
combinar com o S3/S2 os nomes de tópico, o formato de reply e o registro.
