# Pendências do A5 com os outros squads

A5 · EPI Segurança · Squad VER-3 · atualizado em **03/12/2026, 14:20 UTC**

O A5 está no ar em http://136.111.254.249:8095, versão `main` `37dcd49`. Artefatos vigentes: `ppe-a5-9`,
`zones-a5-cam0-4`, `rules-a5-2` e `routing-a5-3` (severidade Alta). Dados lidos no broker da nuvem
(`34.66.235.91:9093`) em 03/12.

## Resumo

O que falta para o primeiro alerta real do A5:

1. **P3:** confirmar o nome da câmera do nosso vídeo (provavelmente `VER3`) e rodá-lo.
2. **A5:** cadastrar a câmera e a zona nesse nome; o S1 e o S2 recebem sozinhos.
3. **S2:** gerar o `ods.s2.event`. Até agora não gerou nenhum, nem para o A3.
4. **S4:** preencher o `event_id` no clipe, para o alerta trazer o vídeo.

Todo o resto da integração já foi testado.

## Situação da cadeia

| Etapa | Situação |
|---|---|
| A5 publica os artefatos (catálogo, zonas, regras, roteamento) | ok, reanunciados a cada 10 min |
| P3 roda o vídeo na Jetson (I1, I2) | Já usa nome fixo (`VER6` em 03/12, ~60 s por disparo); falta rodar o nosso vídeo |
| I9 avalia o EPI | ok: usa o `ppe-a5-9` (confirmado por escrito) |
| S1 recebe as zonas | ok: baixa sozinho do registro do A5 (03/12, 14:10 UTC) |
| S1 diz a zona da pessoa | ok para o A3 (`ods.s1.zone_occupancy` com `VER6`); falta a câmera do A5 |
| S2 aceita as regras | ok: OK à `rules-a5-2` |
| S2 gera o evento | Nenhum `ods.s2.event` no broker até agora |
| S3 cria o alerta | ok: ciclo Reconhecer, Silenciar e Encerrar testado com alertas de teste |
| S4 grava o clipe e o A5 mostra o vídeo | Vídeo pelo `clip_id` ok; falta o `event_id` no clipe |

## O que mudou desde 02/12

- **S1:** passou a baixar o ZONES sozinho pelo registro do A5. Não é mais preciso mandar arquivo e hash à mão. Aceita
  várias zonas por câmera, e o A5 passou a permitir isso (03/12).
- **S3:** ciclo completo testado. O operador é barrado no A5 e no S3 (`UNAUTHORIZED_ACTOR`); o supervisor encerrou os
  dois alertas de teste em 03/12, às 13:50 UTC.
- **A5:**
    - o motivo do encerramento ficou obrigatório e aparece no Histórico e no CSV;
    - o artefato é registrado antes de ser anunciado, e as versões antigas continuam disponíveis;
    - as zonas ficam em pixels.
- **P3:** os disparos de 03/12 usam `source_id` fixo com o nome da equipe (`VER6`) e duram cerca de 30 a 60 s.
- **I9:** resolvido; confirmação por escrito em 02/12, às 16:56 UTC.

## Por squad

### SIS-1 (P3) · Prioridade máxima

- **Situação:** pelos disparos de hoje, o orquestrador já usa o nome da equipe como `source_id` (`VER6`) e roda por
  tempo suficiente.
- **Falta:**
    - confirmar que o vídeo do A5 (`epi.mp4`) sai como **`VER3`**, em 1920x1080;
    - combinar o horário do teste;
    - mandar o `epi.mp4` para fazermos o gabarito (e ao I3, se der).

> Olá, SIS-1! Vimos que os disparos de hoje já saem com `source_id` fixo (`VER6`) e duram cerca de 1 min. Ótimo! Para
> o A5: o `epi.mp4` vai sair como **`VER3`**? Ele é 1920x1080? Com o nome confirmado, cadastramos a câmera e a zona
> no mesmo dia, o S1 baixa sozinho e vocês podem rodar. Podemos combinar um horário? E vocês conseguem nos mandar o
> `epi.mp4` (um link basta), para montarmos o gabarito do teste?

### S2 · Prioridade máxima

- **Situação:** aceitou a `rules-a5-2`.
- **Falta:** nenhum `ods.s2.event` foi publicado, nem com o vídeo do VER6 de hoje (13:16 UTC), que teve ocupação do S1
  nas zonas do A3.

> Olá, S2! O `ods.s2.event` segue vazio no broker, mesmo com o disparo do VER6 de hoje (13:16 UTC), em que o S1
> publicou ocupação nas zonas do A3. Vocês estão lendo o `ods.s1.zone_occupancy` e o `ods.i9.ppe_compliance` desse
> período? Há algum log de por que nenhuma regra disparou? Assim que o P3 rodar o vídeo do A5 (provavelmente `VER3`),
> mandamos a `rules-a5-3` com a zona nessa câmera.

### S4 · Prioridade alta

- **Situação:** o vídeo abre no A5 pelo `clip_id`.
- **Falta:**
    - **`event_id` no clipe**: os clipes chegam com `event_id: null`, e sem ele o S3 não liga o clipe ao alerta;
    - o nome da resposta da consulta (`ods.s4.clip.query.reply`);
    - se o endereço `34.46.113.131:18084` é fixo.
- **Mensagem:** já enviada em 02/12. Cobrar a resposta.

### S1 · Prioridade média

- **Situação:** resolvido. Acompanha o `zones-a5-cam0` e baixa sozinho.
- **Falta:** quando o P3 confirmar o nome, avisar para trocar para `zones-a5-VER3`. Ordem: publicamos, eles confirmam
  o download, e o P3 inicia o vídeo.

### S3 · Prioridade baixa

- **Situação:** resolvido. O alerta real traz zona, EPI, pessoa e duração, e o `clip_id` depende do S4.
- **Falta:** confirmar o `closed_by: user:supervisor` dos dois alertas de teste e acompanhar o primeiro alerta real.

### P6 / TRA-2 · Prioridade média

- **Falta:**
    - colocar o `epi.mp4` no banco de cenários;
    - a linha do A5 na matriz de aprovação.
- **Mensagem:** enviada em 02/12. O `ods.session.started` deixou de ser necessário para a primeira versão das zonas
  (o S1 confirmou).

### I3 · Prioridade baixa

- **Situação:** sem medidas do chão, a calibração não sai. As zonas seguem em pixels, o que basta para a
  demonstração.
- **Mensagem:** enviada em 02/12.

### TRA-1 / B2 · Prioridade baixa

- **Falta:** retenção maior (ou compactação) em `ods.artifact.published`. O A5 contorna com o reanúncio a cada 10 min.

### MOD-2 · Prioridade baixa

- **Falta:** três ajustes no kit B6 (variável sem uso no AppShell, classe `.ods-btn` repetida, `flex-shrink`). O A5
  já contorna.

### I9 · Resolvido

## Próximos passos do A5

1. Quando o P3 confirmar o nome:
    - cadastrar a câmera (`VER3`, 1920x1080) e desenhar a zona com a política;
    - publicar a `zones-a5-VER3-1` e a `rules-a5-3`;
    - avisar o S1.
2. Montar o gabarito do `epi.mp4`: de que segundo a que segundo cada pessoa está sem capacete ou colete.
3. No teste: medir o tempo da violação até o alerta, encerrar com o supervisor e guardar os logs.
