# Roteiro de homologação do A5 (ponta a ponta)

Ambiente: A5 na VM do GCP (http://136.111.254.249:8095), Kafka da nuvem (34.66.235.91:9093), câmera `cam0` em
replay pelo P6/SIS-2. Pela orientação de 23/11, o componente só está pronto quando passa por este roteiro no ambiente
de homologação, não só nos testes locais.

## Antes de começar

| Verificação | Como conferir | Esperado |
|---|---|---|
| A5 no ar | Indicador no topo da tela | "Sistema ok" |
| Catálogo no I9 | `ods.i9.ppe_compliance` → `catalog_version` | `ppe-a5-<n>` (não `local-default-1.0`) |
| Zonas no S1 | `GET /integracoes/artefatos` | `zones-a5-cam0` publicado |
| Regras no S2 | log do backend: `docker compose logs backend \| grep rules` | `rules-a5-<n>` enviado, sem "sem resposta" |
| Vídeo do replay | perguntar ao SIS-2 | pessoas **com e sem** capacete/colete na `cam0` |
| S2 no broker | `ods.s2.rules.reply` tem mensagens | `OK` com `correlation_id` = `message_id` do comando (em 02/12: **vazio**, o S2 nunca publicou) |
| Câmera da cadeia I1 → I9 | `source_id` de `ods.i9.ppe_compliance` | o mesmo `source_id` da câmera da zona. Em 02/12 o P3 dispara o I1 com `inf-VER3-<hora>` (novo a cada vez, 1920 px): a zona precisa estar nessa câmera, ou o P3 fixa o `source_id` |

Se o S2 ainda não responde, o roteiro para no passo 3. O A5 tenta mandar as regras sozinho; não é preciso fazer nada.

## Roteiro

1. **Configuração (supervisor).**
   - Em Zonas, a zona `zona-cam0` cobre a imagem inteira da `cam0`.
   - Em Políticas, a política exige Capacete e Colete refletivo.
   - Esperado: o anúncio sai em `ods.artifact.published` em segundos (ZONES, PPE_CATALOG, ROUTING e RULES `rules-a5-2`). O comando ao S2 vai em seguida e o log mostra `rules-a5-2 aplicada pelo S2`.
2. **Detecção (I9).** Com o replay rodando, o I9 publica `ods.i9.ppe_compliance` com o `catalog_version` do A5.
3. **Regra (S2).** Uma pessoa sem EPI por mais tempo que a tolerância (10 s) gera `ods.s2.event` com
   `PPE_NON_COMPLIANT`.
4. **Alerta (S3 → A5).** Em até ~10 s, o alerta aparece na Supervisão, no Console de Alertas, com a gravidade da tela
   Alertas (padrão: Alta).
   - Com "Ativar som e notificações" ligado, um supervisor ouve o bipe e recebe a notificação.
5. **Evidência (S4).** "Ver no Vídeo" abre o painel. Sem endereço de reprodução do S4, aparece "Há uma gravação deste
   alerta…". Com `A5_S4_PLAYBACK_BASE`, o vídeo toca com a caixa da pessoa.
6. **Ações (A5 → S3).** Teste cada ação e confira o estado devolvido pelo S3:

   | Ação | Estado esperado |
   |---|---|
   | Reconhecer | "Reconhecido" (no console e no Histórico, com quem reconheceu) |
   | Silenciar | "Silenciado" por 15 min; o som para |
   | Encerrar (com motivo) | o alerta sai do console e aparece "Encerrado" no Histórico |
   | Reconhecer Todos | todos os novos passam a "Reconhecido" |

7. **Histórico e relatório.** O alerta aparece no Histórico com quem agiu. A exportação em CSV traz a linha.
8. **Perfis.** Um operador reconhece e silencia, mas não encerra (o botão avisa). Um auditor só consulta o Histórico.

## Registro

Para cada passo, anote data e hora, o resultado (ok / falhou) e, se falhou, o tópico e o `message_id` da mensagem
(o log do backend mostra). Isso é o que a equipe TRA-2 usa nos testes de integração.
