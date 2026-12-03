# Pendências do A5 com os outros squads

A5 · EPI Segurança · Squad VER-3 · atualizado em **03/12/2026, 18:00 UTC**

O A5 está no ar em http://136.111.254.249:8095. Artefatos vigentes: `ppe-a5-11`, `zones-a5-cam-epi-1`,
`zones-a5-cam0-6`, `rules-a5-4` (aplicada pelo S2) e `routing-a5-3` (severidade Alta). Dados lidos no broker da
nuvem (`34.66.235.91:9093`) em 03/12.

## Resumo

A câmera do teste é a **`cam-epi`**: o nome que o P6 já usa no cenário `rec-epi-01` e que o S1 já espera. A zona
(quadro inteiro, 1920x1080) e as regras de capacete e colete já estão publicadas, e o S2 já as aplicou.

O que falta para o primeiro alerta real do A5:

1. **P3 / P4:** rodar o vídeo de 64 s na Jetson com `source_id` `cam-epi`. O P3 diz que o nome vem do P4; se o
   vídeo for lido direto pelo I1, basta o P3 rodar `./inf.sh i1 VER3 1500 cam-epi`.
2. **S1:** passar a acompanhar `zones-a5-cam-epi`.
3. **S2:** gerar o `ods.s2.event`. Até agora não gerou nenhum, nem para o A3.
4. **S3:** confirmar que pede o clipe ao S4 com o `event_id` do evento do S2.

## Situação da cadeia

| Etapa | Situação |
|---|---|
| A5 publica os artefatos (catálogo, zonas, regras, roteamento) | ok, com a zona da `cam-epi`; reanunciados a cada 10 min |
| P3/P4 rodam o vídeo na Jetson (I1, I2) | Falta rodar o vídeo de 64 s como `cam-epi` (P3 aponta o P4 como dono do nome) |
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
- **P6:** resolvido. O vídeo de 64 s é o oficial do `rec-epi-01` (`cam-epi`), com o gabarito na label.
- **TRA-2:** o A5 não entra na matriz de aprovação.
- **TRA-1 / B2:** retenção do broker em 7 dias e sem limite de espaço; sem limpeza até sexta.  O B2 resolveu os
  créditos, e o IP do broker não muda. Mesmo assim, no A5 ele fica em `A5_KAFKA_BOOTSTRAP`, no `.env` da VM.
- **P3:** respondeu que o `source_id` é gerado na origem pelo P4, e que o P3 só mantém os contêineres de pé.

## Por squad

### SIS-1 (P3) e P4 · Prioridade máxima

- **Situação:** o P3 diz que o `source_id` vem do P4 e que ele só mantém os contêineres de pé. Pelo código da Jetson,
  há dois caminhos:
    - **o I1 lê o `.mp4` direto** (pedido `START` com `source`): o nome é o do pedido, ou seja, o terceiro parâmetro de
      `./inf.sh i1 VER3 1500 cam-epi`. Depende só do P3;
    - **o vídeo passa pelo P4** (modo arquivo, `"source": "video"`): o P4 põe o nome no cabeçalho do quadro, e o I1
      publica com ele. Hoje sai `file_<nome do arquivo>` (por exemplo `file_VER3`).
- **Falta:**
    - definir o caminho e fazer o vídeo de 64 s sair como **`cam-epi`**, em 1920x1080;
    - se for pelo P4: saber se o modo arquivo toca no ritmo real (24 fps) e se repete o vídeo;
    - combinar o horário e guardar os logs do P4, do I1 e do I2.
- **Mensagem:** enviada ao P4 em 03/12, com cópia ao P3.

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

### P6 · Resolvido

O vídeo de 64 s é o arquivo oficial do `rec-epi-01` (`cam-epi`, `duration_ms` 64000), com o gabarito na label. O
replay do P6 não passa pelo I1/I2: publica só `ods.session.started`, `ods.p4.frame` e `ods.p6.replay.state`. Para não
haver duas fontes `cam-epi`, o P6 não dispara o replay enquanto o P3 estiver rodando.

### S4 · Resolvido

O `event_id` sai no clipe quando vem no pedido. A consulta responde em `ods.s4.clip.query.reply`. O IP pode mudar se
a VM deles reiniciar: nesse caso, trocar `A5_S4_MIDIA_URL` no `.env` da VM.

### I3 · Prioridade baixa

Sem medidas do chão, a câmera não é calibrada. As zonas seguem em pixels, o que basta para a demonstração.

### TRA-1 / B2 · Resolvido

Retenção em 7 dias, sem limite de espaço, e nenhuma limpeza até sexta. O IP do broker não muda (o B2 resolveu os
créditos). Se um dia mudar, trocar
`A5_KAFKA_BOOTSTRAP` no `.env` da VM e rodar `docker compose up -d backend`.

### MOD-2 · Prioridade baixa

Três ajustes no kit B6 (variável sem uso no AppShell, classe `.ods-btn` repetida, `flex-shrink`). O A5 já contorna.

### I9 e TRA-2 · Resolvidos

O I9 confirmou por escrito. O A5 não entra na matriz da TRA-2.

## Próximos passos do A5

1. Quando o S1 confirmar o download da `zones-a5-cam-epi-1`, avisar o P3/P4 para rodar o vídeo.
2. No teste:
    - medir o tempo da violação até o alerta;
    - conferir se a confiança do I9 para "capacete ausente" fica acima de 0,40 (abaixo disso o S2 marca o resultado
      como incerto, e o roteamento só alerta os confirmados);
    - encerrar o alerta com o supervisor e guardar os logs.
3. Trocar as zonas de teste da `cam0` (`prod-1`) pelas definitivas.
