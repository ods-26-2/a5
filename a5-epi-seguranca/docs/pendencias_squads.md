# Pendências do A5 com os outros squads

A5 · EPI Segurança · Squad VER-3 · **02/12/2026** · homologação no Kafka da nuvem (`34.66.235.91:9093`)

Substitui a versão de 28/11. Cada bloco é uma mensagem pronta para copiar e colar no canal do squad, em ordem de
prioridade. O A5 está no ar em https://136-111-254-249.sslip.io. Os números abaixo foram lidos no broker em 02/12, por
volta das 10h.

## O que mudou desde 28/11

- **S2:** continua sem nenhuma mensagem no broker da nuvem. A mensagem passou a incluir as regras novas (`rules-a5-2`).
- **Novo, SIS-1 (P3):** a cadeia I1 → I9 roda com um `source_id` que muda a cada disparo e com só ~3 s de vídeo. Isso
  impede o alerta do A5, mesmo com o S2 no ar.
- **I9:** as regras foram recalibradas pelo I9 (confiança 0,30/0,40); o código está pronto, falta o deploy na VM. Os
  dois I9 foram explicados: o da nuvem (`ods-i9`) é o oficial e o da Jetson (`I9-inf`) será desligado. Pelo roteiro de
  02/12, porém, a camada 2 roda na Jetson (ver a seção 3).
- **TRA-1:** a retenção de ~1 dia apagou os anúncios do A5. O A5 passou a reanunciar a cada 10 min.
- **Mantidos:** S3, S4, S1, I3, P6/SIS-2 e MOD-2, com datas e dados atualizados.

| Para | Assunto | Prioridade |
|---|---|---|
| S2 | Nada do S2 no Kafka da nuvem; regras novas `rules-a5-2` | Máxima |
| SIS-1 (P3) | `source_id` fixo e vídeo mais longo no disparo do I1 VER3 para o A5; correções no relatório | Máxima |
| I9 (VER-3) | Deploy da `rules-a5-2`; qual I9 fica (roteiro: camada 2 na Jetson) | Alta |
| S3 | Campo `context` no alerta, leitura do ROUTING, teste conjunto | Alta |
| S4 | Nome da resposta, endereço HTTP dos clipes, snapshot | Alta |
| S1 | Zonas do A5 e a câmera da cadeia I1 → I9 | Média |
| P6 e SIS-2 | Vídeo da `cam0` e imagem parada | Média |
| I3 | Calibração da câmera usada pelo A5 | Baixa |
| TRA-1 / B2 | Retenção do broker | Baixa |
| Eduardo (MOD-2) | Ajustes no kit B6 | Baixa |

---

## 1. S2 · Regras de violação

**Para:** S2 · **Prioridade:** Máxima

> Olá, S2! Aqui é o A5 (VER-3, EPI · Segurança).
>
> Soubemos que vocês já estão publicando no Kafka. Conferimos hoje (02/12, ~10h) o broker da nuvem
> **`34.66.235.91:9093`** e ainda não há nada de vocês nele:
>
> - `ods.s2.rules.reply`, `ods.s2.event` e `ods.s2.entity` estão com offsets **0..0**. Nenhuma mensagem foi publicada
>   nesses tópicos, nem apagada depois;
> - não há nenhum grupo de consumo do S2 no broker. Os comandos do A5 em `ods.s2.rules.command` não estão sendo lidos.
>
> Vocês podem confirmar em qual broker (`bootstrap.servers`) e em quais nomes de tópico estão publicando? Se for outro
> broker (o da Jetson ou um local), para a homologação precisa ser o da nuvem.
>
> **Regras novas.** O A5 passou a enviar a versão **`rules-a5-2`**, com a confiança calibrada pelo I9 (0,30/0,40). A
> `rules-a5-1` (0,70/0,85) está descartada. Comando em `ods.s2.rules.command` (envelope `message_type: command`,
> `producer: A5`, `target: S2`, `schema: ods.s2.rules.command`):
>
> ```json
> {
>   "artifact_version": "rules-a5-2",
>   "rules": [
>     {"rule_id": "a5-zona-cam0-capacete", "event_type": "PPE_NON_COMPLIANT", "zone_id": "zona-cam0",
>      "equipment_item": "capacete", "min_confidence": 0.30, "uncertain_below": 0.40,
>      "min_duration_ms": 10000, "debounce_ms": 2000},
>     {"rule_id": "a5-zona-cam0-colete", "event_type": "PPE_NON_COMPLIANT", "zone_id": "zona-cam0",
>      "equipment_item": "colete", "min_confidence": 0.30, "uncertain_below": 0.40,
>      "min_duration_ms": 10000, "debounce_ms": 2000}
>   ]
> }
> ```
>
> - **Artefato RULES:** o mesmo JSON fica no registro, em `http://136.111.254.249:8095/registro/rules-a5/2`, e é
>   anunciado em `ods.artifact.published` (`artifact_id: rules-a5`, `kind: RULES`, `owner: A5`, `hash_sha256` dos bytes
>   servidos). Assim vocês podem carregar as regras na partida, sem esperar o comando.
> - **Resposta esperada:** `ods.s2.rules.reply` com `correlation_id` igual ao `message_id` do comando, `status: OK` e
>   `applied_rule_ids`.
> - **Reenvio:** o A5 manda o comando na partida e quando as regras mudam. Sem resposta, repete com espera crescente
>   (até a cada 15 min), **sempre com o mesmo `message_id` para a mesma versão**. Pode tratar como o mesmo comando.
>
> Duas dúvidas: (1) para saber se a pessoa está na `zona-cam0`, vocês usam o `ods.s1.zone_occupancy` do S1, o artefato
> ZONES (`zones-a5-cam0`) ou só o `zone_id` da regra? (2) O `min_duration_ms` é medido pelo `captured_at` dos quadros?
>
> Quando estiverem no broker da nuvem, avisem que acompanhamos um teste juntos.

## 2. SIS-1 (P3) · Disparo do I1 para o teste do A5

**Para:** SIS-1 (P3) · **Prioridade:** Máxima

> Olá, SIS-1! Aqui é o A5 (VER-3). Obrigado pelo relatório e por dispararem o I1 VER3/VER6. Olhando as mensagens de
> 02/12 no Kafka da nuvem, encontramos três coisas que impedem o alerta do A5, mesmo com o S2 no ar:
>
> 1. **`source_id` muda a cada disparo.** O I1 e o I9 publicam com `inf-VER6-004530`, `inf-VER6-011553`… Um novo
>    `source_id` a cada execução não casa com nenhuma zona do A5 (a `zona-cam0` está na `cam0`). Dá para o
>    `./inf.sh i1 VER3` aceitar um `source_id` fixo? Sugestão: **`cam-epi`**. Cadastramos a zona nessa câmera.
> 2. **Resolução.** O vídeo do VER3/VER6 tem 1920 px de largura, e a `cam0` do P6 tem 640x480. Com um `source_id`
>    próprio, cadastramos a câmera no A5 com a resolução certa. Ela é **1920x1080**?
> 3. **Duração.** 150 quadros cobrem só ~3 s (`captured_at` de 03:45:34 a 03:45:37). A regra exige 10 s seguidos sem o
>    EPI, então nenhuma violação passa. Para o teste do A5, precisamos de pelo menos ~15 s de vídeo com alguém sem
>    capacete ou colete. Com a taxa de hoje (~50 quadros/s), algo como `./inf.sh i1 VER3 1500`.
>
> **Correções no `situacao_componentes.md`:**
>
> - **A5:** o commit é `main` `e07b4ef` (02/12), não o `fe2b9a1`. O A5 não lê `ods.s2.*`; ele lê `ods.s3.alert`,
>   `ods.s4.clip`, `ods.session.started`/`ods.p4.frame` (câmeras) e `ods.i3.calibration`.
> - **§4 e §6, A5:** além do disparo do I1, o S2 nunca publicou no broker da nuvem (offsets 0..0 em
>   `ods.s2.rules.reply`, `ods.s2.event` e `ods.s2.entity`; sem grupo de consumo). Sem o S2 não há `ods.s2.event`,
>   nem alerta do S3. Vale registrar como bloqueio da cadeia do A5 (e do A3).
> - **I9:** cada quadro sai duas vezes em `ods.i9.ppe_compliance`: o I9 da nuvem (`ods-i9`, `ppe-a5-9`) e o da placa
>   (`I9-inf`, `local-default-1.0`, sem o catálogo do A5). Combinem com a VER-3 qual dos dois fica: pelo roteiro de
>   02/12, a camada 2 roda na Jetson. Se ficar o da placa, ele precisa carregar o catálogo do A5 (o A5 reanuncia a cada
>   10 min).
>
> Podemos combinar um horário para o teste do A5 (o S2 precisa estar no ar)?

## 3. I9 · Detecção de EPI (VER-3)

**Para:** I9 · **Prioridade:** Alta

> Obrigado pelas respostas!
>
> **Deploy.** Vocês têm razão: o backend da nuvem ainda está na versão antiga. Por isso os comandos seguem como
> `rules-a5-1` e o registro responde 404 para `rules-a5/2`. O código está pronto e testado. Assim que for implantado
> na VM, sai:
>
> - regras em **`rules-a5-2`** com `min_confidence` 0,30, `uncertain_below` 0,40, `min_duration_ms` 10 000 e
>   `debounce_ms` 2000;
> - artefato RULES em `http://136.111.254.249:8095/registro/rules-a5/2`, anunciado em `ods.artifact.published` sem
>   esperar o S2;
> - comando na partida e quando as regras mudam, repetido só sem resposta e com o mesmo `message_id`;
> - reanúncio de todos os artefatos (catálogo incluído) a cada 10 min.
>
> Avisamos aqui quando estiver no ar.
>
> **`required` por zona.** Entendido: o I9 publica todos os EPIs exigidos em alguma zona, e o S2 filtra pela zona da
> pessoa, que vem do S1. Então o S1 precisa casar a pessoa com a `zona-cam0`, o que depende do mesmo `source_id`
> entre a cadeia I1 → I9 e o ZONES do A5. Hoje é `inf-VER3-<hora>`, e já pedimos ao P3 um `source_id` fixo.
>
> **Qual I9 fica.** O roteiro do professor de 02/12 diz que a camada 2 roda na Jetson, e "Roda no lugar certo" é um
> dos oito itens para o componente contar como entregue ("Localhost e notebook não contam"). Se o oficial for o da
> nuvem, o I9 pode não passar nesse item. Não seria melhor manter o da placa (`I9-inf`) e desligar o da nuvem? O da
> placa ficou com `local-default-1.0` porque subiu depois que o anúncio do catálogo foi apagado. Com o reanúncio a
> cada 10 min, ou com o I9 carregando o catálogo do registro na partida, isso deixa de acontecer.

## 4. S3 · Central de alertas

**Para:** S3 · **Prioridade:** Alta

> Olá, S3! Aqui é o A5 (VER-3). As ações e as consultas de alertas funcionaram pelo Kafka. Seguem os pontos em aberto:
>
> - **Campo `context` no alerta.** Para a Supervisão mostrar a zona, o EPI e a caixa da pessoa no vídeo, precisamos que
>   o `ods.s3.alert` repasse o que vem do S2: `zone_id`, `equipment_item`, `entity_id`, `duration_ms` e as caixas
>   normalizadas [0,1]. Vocês conseguem incluir?
> - **ROUTING.** O `routing-a5` é anunciado em `ods.artifact.published` (agora repetido a cada 10 min), com `uri` em
>   `http://136.111.254.249:8095/registro/routing-a5/<n>`. Vocês estão lendo por aí? A rota de `PPE_NON_COMPLIANT` é
>   HIGH, para `role:supervisor` e `role:operador`, pelos canais SOUND, SCREEN e PUSH.
> - **Teste conjunto.** Assim que o S2 estiver no broker, testamos a cadeia inteira. Antes disso, vocês podem publicar
>   um alerta de teste sem encerrar em seguida? Assim testamos Reconhecer, Silenciar e Encerrar pela tela do A5.
>
> Uma observação: há mensagens em `ods.s3.alert.command`/`ods.s3.alert.reply` (02/12). O A5 usa
> `ods.s3.alert_action.command`/`.reply`, como no contrato. Vocês atendem os dois?

## 5. S4 · Gravação de evidências

**Para:** S4 · **Prioridade:** Alta

> Olá, S4! Aqui é o A5 (VER-3). A consulta de clipe funcionou (`ods.s4.clip.query` com um `clip_id` real). Seguem
> três pontos:
>
> - **Nome da resposta.** Vocês respondem em `ods.s4.clip.query.reply`; o contrato do b1 (e o ods-validator) diz
>   `ods.s4.clip.reply`. O A5 aceita o nome de vocês. Vão manter assim ou alinhar ao contrato?
> - **Reprodução.** O clipe vem como `s4://clips/<id>.mp4`. Existe um endereço HTTP para abrir o arquivo no navegador
>   (por exemplo `http://<host>/clips/<id>.mp4`)? Sem ele, a tela do A5 só consegue dizer que a gravação existe.
> - **Foto da câmera.** Para desenhar as zonas sobre a imagem real, queremos pedir um SNAPSHOT por
>   `ods.s4.capture.command` (`source_id`, `media_type: SNAPSHOT`, `at`). Vocês já atendem? A imagem ficaria
>   disponível por HTTP?

## 6. S1 · Zonas e ocupação

**Para:** S1 · **Prioridade:** Média

> Olá, S1! Aqui é o A5 (VER-3). Vimos o grupo `S1-zonas-a5` no broker. Obrigado por lerem as zonas do A5!
>
> - O `zones-a5-cam0` vai em PIXELS (640x480) com a `zona-cam0` (imagem inteira), porque a câmera ainda não tem
>   calibração do I3. Vocês conseguem trabalhar em pixels por enquanto?
> - A cadeia I1 → I9 da placa roda com outro `source_id` (`inf-VER3-<hora>`, 1920 px), e pedimos ao P3 um `source_id`
>   fixo (`cam-epi`). Quando mudar, publicamos um `zones-a5-cam-epi`. Vocês publicam o `ods.s1.zone_occupancy` para
>   qualquer `source_id` que tenha ZONES?

## 7. P6 / SIS-2 · Câmeras e vídeo

**Para:** P6 e SIS-2 · **Prioridade:** Média

> Olá! Aqui é o A5 (VER-3). Hoje o teste do A5 usa o vídeo do VER3 que o P3 toca na Jetson, então a `cam0` do replay
> ficou em segundo plano. Duas perguntas continuam:
>
> - **Vídeo.** O `epi.mp4` (VER3) mostra pessoas **com e sem** capacete e colete por pelo menos 10 s seguidos? Sem
>   isso, a regra não dispara. Se faltar, podemos mandar um vídeo.
> - **Imagem parada.** Existe alguma forma de obter um quadro parado de uma câmera? Hoje o A5 desenha as zonas sobre
>   uma imagem de referência, porque o contrato não prevê isso.

## 8. I3 · Calibração

**Para:** I3 · **Prioridade:** Baixa

> Olá, I3! Aqui é o A5 (VER-3). Lemos as calibrações em `ods.i3.calibration`. Obrigado! A câmera do teste do A5 vai
> passar a ser a do vídeo do VER3 (`source_id` a combinar com o P3, sugestão `cam-epi`). Há previsão de calibrá-la?
> Sem calibração, as zonas seguem em pixels, o que basta para a demonstração.

## 9. Infra do Kafka (TRA-1 / B2)

**Para:** TRA-1 / B2 · **Prioridade:** Baixa

> Olá! Aqui é o A5 (VER-3). Confirmamos em 02/12 que o broker da nuvem guarda as mensagens por cerca de um dia. Os
> anúncios de `ods.artifact.published` do A5 sumiram, e um I9 que subiu depois ficou sem o catálogo. O A5 passou a
> reanunciar a cada 10 min. Seria possível deixar `ods.artifact.published` com retenção maior, ou compactado por
> `artifact_id`? Os artefatos de todos os squads dependem desse tópico.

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
