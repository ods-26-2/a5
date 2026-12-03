# Pendências do A5 com os outros squads

A5 · EPI Segurança · Squad VER-3 · atualizado em **03/12/2026, 17:15 UTC**

O A5 está no ar em http://136.111.254.249:8095. Artefatos vigentes: `ppe-a5-11`, `zones-a5-cam-epi-1`,
`zones-a5-cam0-6`, `rules-a5-4` (aplicada pelo S2) e `routing-a5-3` (severidade Alta). Dados lidos no broker da
nuvem (`34.66.235.91:9093`) em 03/12.

## Resumo

A câmera do teste é a **`cam-epi`**: o nome que o P6 já usa no cenário `rec-epi-01` e que o S1 já espera. A zona
(quadro inteiro, 1920x1080) e as regras de capacete e colete já estão publicadas, e o S2 já as aplicou.

O que falta para o primeiro alerta real do A5:

1. **P3:** rodar o vídeo de 64 s com `source_id` `cam-epi` (`./inf.sh i1 VER3 1500 cam-epi`).
2. **S1:** passar a acompanhar `zones-a5-cam-epi`.
3. **S2:** gerar o `ods.s2.event`. Até agora não gerou nenhum, nem para o A3.
4. **S3:** confirmar que pede o clipe ao S4 com o `event_id` do evento do S2.

## Situação da cadeia

| Etapa | Situação |
|---|---|
| A5 publica os artefatos (catálogo, zonas, regras, roteamento) | ok, com a zona da `cam-epi`; reanunciados a cada 10 min |
| P3 roda o vídeo na Jetson (I1, I2) | Falta rodar o vídeo de 64 s como `cam-epi` |
| I9 avalia o EPI | ok: usa o catálogo do A5 (confirmado por escrito) |
| S1 recebe as zonas | ok: baixa sozinho do registro do A5; falta trocar para `zones-a5-cam-epi` |
| S1 diz a zona da pessoa | ok para o A3 (`VER6`); falta a `cam-epi` |
| S2 aceita as regras | ok: aplicou a `rules-a5-4`, com `a5-zona-cam-epi-capacete` e `a5-zona-cam-epi-colete` |
| S2 gera o evento | Nenhum `ods.s2.event` no broker até agora |
| S3 cria o alerta | ok: ciclo Reconhecer, Silenciar e Encerrar testado com alertas de teste |
| S4 grava o clipe e o A5 mostra o vídeo | ok: o S4 copia o `event_id` do pedido para o clipe; o vídeo toca no A5 pelo `clip_id` |

## O que mudou desde a manhã de 03/12

- **Vídeo do teste:** o `epi.mp4` tem só 8 s, e o I1 lê o arquivo uma vez, mais rápido que o tempo real (cerca de
  4 s por disparo). A regra pede 10 s seguidos, então o alerta nunca sairia. O A5 montou uma versão de **64 s**, com
  o mesmo conteúdo indo e voltando, sem cortes (1920x1080, 24 fps, 1536 quadros).
- **Gabarito:** uma pessoa, de colete laranja o tempo todo, com o capacete amarelo debaixo do braço, sem usá-lo, do
  início ao fim. Esperado: **1 alerta "Sem capacete"** (a partir dos 10 s) e **nenhum de colete**.
- **Câmera `cam-epi`:** cadastrada no A5 (1920x1080) com a zona `zona-cam-epi` (quadro inteiro) e a política de
  capacete e colete (10 s). Publicadas a `zones-a5-cam-epi-1` e a `rules-a5-4`; o S2 respondeu OK.
- **S4:** resolvido. O `event_id` nulo vinha de um pedido do A2 sem evento, como manda o contrato. O IP do S4 não é
  estático, então o A5 passou a ler o endereço de `A5_S4_MIDIA_URL` (troca sem recompilar).
- **P6:** cadastrou o cenário `rec-epi-01` (`cam-epi`, 1920x1080) e publica `ods.session.started` no replay.
- **TRA-2:** o A5 não entra na matriz de aprovação.

## Por squad

### SIS-1 (P3) · Prioridade máxima

- **Falta:**
    - colocar o vídeo de 64 s na pasta de vídeos como `VER3.mp4`;
    - rodar com `source_id` `cam-epi`: `./inf.sh i1 VER3 1500 cam-epi`;
    - confirmar que o mesmo nome sai em `ods.i1.detections`, no I2 e no `ods.i9.ppe_compliance`;
    - combinar o horário e mandar os logs do I1 e do I2 depois do disparo.
- **Mensagem:** e-mail consolidado enviado em 03/12 (corrigir o nome para `cam-epi`, se tiver saído como `VER3`).

### S1 · Prioridade máxima

- **Situação:** acompanha `zones-a5-cam0` e baixa sozinho do registro do A5.
- **Falta:** trocar para `zones-a5-cam-epi`. A `zones-a5-cam-epi-1` já está no registro.

> Olá, S1! Definimos o nome: **`cam-epi`**. A `zones-a5-cam-epi-1` já está publicada e no registro
> (`http://136.111.254.249:8095/registro/zones-a5-cam-epi/1`): uma zona, `zona-cam-epi`, com o quadro inteiro em
> 1920x1080, `coordinates: PIXELS`, `classes: ["pessoa"]`. Podem trocar o `s1-a5` para acompanhar `zones-a5-cam-epi`
> e nos confirmar o download pelo log? Depois disso avisamos o P3 para rodar o vídeo.

### S2 · Prioridade máxima

- **Situação:** aplicou a `rules-a5-4` (03/12, 17:06 UTC), já com as regras da `zona-cam-epi`.
- **Falta:** nenhum `ods.s2.event` foi publicado até agora, nem nos disparos do VER6, que tiveram ocupação do S1 nas
  zonas do A3.

> Olá, S2! Obrigado pelo OK à `rules-a5-4` (`a5-zona-cam-epi-capacete` e `a5-zona-cam-epi-colete`). O
> `ods.s2.event` segue vazio no broker, mesmo nos disparos do VER6 de hoje, em que o S1 publicou ocupação nas zonas
> do A3. Vocês estão lendo o `ods.s1.zone_occupancy` e o `ods.i9.ppe_compliance` desse período? Há algum log de por
> que nenhuma regra disparou? O teste do A5 vai rodar na `cam-epi`: uma pessoa sem capacete por mais de 10 s.

### S3 · Prioridade média

- **Situação:** o alerta real traz zona, EPI, pessoa e duração.
- **Falta:** confirmar que é o S3 que manda o `ods.s4.capture.command` com o `event_id` do evento do S2. Sem isso,
  o clipe não fica ligado ao alerta.

### P6 · Prioridade média

- **Situação:** o cenário `rec-epi-01` está no catálogo (`cam-epi`).
- **Falta:**
    - vincular o vídeo de 64 s como oficial (com o de 8 s, o `ods.session.started` a cada LOOP zera o S1 e o S2
      antes dos 10 s);
    - responder se o replay passa pelo I1/I2 ou publica só os quadros, para não haver duas fontes `cam-epi` ao
      mesmo tempo.
- **Mensagem:** enviada em 03/12, com o link do vídeo e o gabarito.

### S4 · Resolvido

O `event_id` sai no clipe quando vem no pedido. A consulta responde em `ods.s4.clip.query.reply`. O IP pode mudar se
a VM deles reiniciar: nesse caso, trocar `A5_S4_MIDIA_URL` no `.env` da VM.

### I3 · Prioridade baixa

Sem medidas do chão, a câmera não é calibrada. As zonas seguem em pixels, o que basta para a demonstração.

### TRA-1 / B2 · Prioridade baixa

Retenção maior (ou compactação) em `ods.artifact.published`. O A5 contorna com o reanúncio a cada 10 min.

### MOD-2 · Prioridade baixa

Três ajustes no kit B6 (variável sem uso no AppShell, classe `.ods-btn` repetida, `flex-shrink`). O A5 já contorna.

### I9 e TRA-2 · Resolvidos

O I9 confirmou por escrito. O A5 não entra na matriz da TRA-2.

## Próximos passos do A5

1. Quando o S1 confirmar o download da `zones-a5-cam-epi-1`, avisar o P3 para rodar o vídeo.
2. No teste:
    - medir o tempo da violação até o alerta;
    - conferir se a confiança do I9 para "capacete ausente" fica acima de 0,40 (abaixo disso o S2 marca o resultado
      como incerto, e o roteamento só alerta os confirmados);
    - encerrar o alerta com o supervisor e guardar os logs.
3. Trocar as zonas de teste da `cam0` (`prod-1`) pelas definitivas.
