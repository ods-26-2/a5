"""
Clientes reais (pelo barramento) de S1, S2, I9, S3 e S4. Usados com A5_BUS=kafka; sem isso valem os mocks.

Quem manda o que (6c e contrato do S3 de 30/10):
  A5 -> todos   ods.artifact.published (ZONES, RULES, PPE_CATALOG, ROUTING), descritor como payload
  A5 -> S2      ods.s2.rules.command            <- ods.s2.rules.reply
  A5 -> S3      ods.s3.alert_action.command     <- ods.s3.alert_action.reply
  A5 -> S3      ods.s3.alerts.query             <- ods.s3.alerts.reply (paginado por next_from_at)
  S3 -> A5      ods.s3.alert                    (criacao e cada mudanca de estado; atualiza por alert_id)
  P6 -> A5      ods.session.started (sources) e ods.p4.frame (resolucao): cameras reais para o cadastro de zonas
  A5 -> S4      ods.s4.clip.query               <- ods.s4.clip.query.reply (A5_S4_CLIP_REPLY_SCHEMA);  S4 -> A5  ods.s4.clip

O conteudo dos artefatos nao viaja no anuncio: o consumidor le pela `uri` do descritor. Como nao existe o registro
de B5, o A5 serve o conteudo em GET /registro/<artifact_id>/<n> (defina A5_REGISTRY_BASE_URL com o endereco publico).
"""
import logging
import threading
import time
from datetime import datetime

from pydantic import ValidationError

from src.a5.config import settings
from src.a5.integrations.bus import Barramento, BarramentoKafka, ErroDoBarramento, topico_de, validar_envelope
from src.a5.integrations.contracts.artefatos import (
    ConteudoPpeCatalog,
    ConteudoRegras,
    ConteudoZones,
    DescritorArtefato,
    ReplyRegras,
)
from src.a5.integrations.contracts.envelope import comando, consulta, evento_servico
from src.a5.integrations.contracts.ods import AcaoAlertaS3, AlertaS3Payload, ClipeS4, ErroReply, ReplyAcaoS3
from src.a5.integrations.i3_client import CalibracaoI3, I3Client
from src.a5.integrations.i9_client import I9Client
from src.a5.integrations.p6_client import CameraP6, FrameP6, P6Client, _quadro_svg
from src.a5.integrations.s1_client import S1Client
from src.a5.integrations.s2_client import S2Client
from src.a5.integrations.s3_client import S3Client
from src.a5.integrations.s4_client import S4Client

log = logging.getLogger("a5.kafka")


def anunciar(bus: Barramento, descritor: DescritorArtefato) -> None:
    """ods.artifact.published: o dono anuncia a versao; quem usa recarrega pela uri."""
    env = evento_servico("ods.artifact.published", descritor.model_dump(mode="json"))
    env.artifact_version = descritor.artifact_version  # envelope tambem leva a versao (perfil de evento)
    bus.publicar(env)


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z") if dt else None


class S1ClientKafka(S1Client):
    def __init__(self, bus: Barramento):
        self._bus = bus

    def publicar_zonas(self, descritor: DescritorArtefato, conteudo: ConteudoZones) -> bool:
        anunciar(self._bus, descritor)
        return True


class I9ClientKafka(I9Client):
    def __init__(self, bus: Barramento):
        self._bus = bus

    def publicar_catalogo(self, descritor: DescritorArtefato, conteudo: ConteudoPpeCatalog) -> bool:
        anunciar(self._bus, descritor)
        return True


class S2ClientKafka(S2Client):
    def __init__(self, bus: Barramento):
        self._bus = bus

    def anunciar_regras(self, descritor: DescritorArtefato) -> None:
        anunciar(self._bus, descritor)  # o S2 carrega pela uri na partida; o comando troca em funcionamento

    def enviar_regras(self, conteudo: ConteudoRegras, message_id: str | None = None) -> ReplyRegras:
        env = comando("ods.s2.rules.command", "S2", conteudo.model_dump(mode="json"))
        if message_id:
            env.message_id = message_id  # reenvio da mesma versao: mesmo comando para o S2
        reply = self._bus.requisitar(env, "ods.s2.rules.reply")["payload"]
        erro = reply.get("error") or {}
        return ReplyRegras(
            status=reply.get("status", "ERROR"), applied_rule_ids=list(reply.get("applied_rule_ids", [])),
            error_code=erro.get("code") if isinstance(erro, dict) else None,
        )


class S3ClientKafka(S3Client):
    """Alertas e historico vem do S3; o A5 so manda acoes, consultas e o ROUTING."""

    def __init__(self, bus: Barramento):
        self._bus = bus
        self._alertas: dict[str, AlertaS3Payload] = {}
        self._sequencia: dict[str, int] = {}
        self._trava = threading.Lock()
        self._hidratado = False
        bus.assinar("ods.s3.alert", self._ao_receber_alerta)

    # ---- S3 -> A5: ods.s3.alert ----
    def _ao_receber_alerta(self, env: dict) -> None:
        """Atualiza pelo alert_id (ACK, MUTE, CLOSE e clip_id chegam como nova publicacao do mesmo alerta)."""
        try:
            alerta = AlertaS3Payload(**env["payload"])
        except ValidationError as exc:
            log.warning("ods.s3.alert descartado: payload fora do contrato (%s)", exc.errors()[0]["loc"])
            return
        seq = env.get("sequence")
        with self._trava:
            if seq is not None and seq < self._sequencia.get(alerta.alert_id, -1):
                return  # chegou fora de ordem: ja temos algo mais novo
            if seq is not None:
                self._sequencia[alerta.alert_id] = seq
            self._alertas[alerta.alert_id] = alerta

    def listar_alertas(self) -> list[AlertaS3Payload]:
        if not self._hidratado:
            for estado in ("CREATED", "ACKNOWLEDGED", "MUTED"):  # os que ainda nao foram encerrados
                for a in self.consultar_alertas(estado=estado, limite=500):
                    with self._trava:
                        self._alertas.setdefault(a.alert_id, a)
            self._hidratado = True
        with self._trava:
            return [a.model_copy(deep=True) for a in self._alertas.values()]

    # ---- A5 -> S3: ods.s3.alerts.query ----
    def consultar_pagina(self, de=None, ate=None, estado=None, severidade=None, limite=100):
        filtros = {"from_at": _iso(de), "to_at": _iso(ate), "state": estado, "severity": severidade,
                   "limit": max(1, min(limite, 500))}
        reply = self._bus.requisitar(
            consulta("ods.s3.alerts.query", "S3", {k: v for k, v in filtros.items() if v is not None}),
            "ods.s3.alerts.reply",
        )["payload"]
        if reply.get("status") != "OK":
            erro = reply.get("error") or {}
            raise ErroDoBarramento(f"S3 recusou a consulta: {erro.get('code', 'ERROR')}")
        alertas = [AlertaS3Payload(**a) for a in reply.get("alerts", [])]
        proximo = reply.get("next_from_at")
        return alertas, (datetime.fromisoformat(proximo.replace("Z", "+00:00")) if proximo else None)

    # ---- A5 -> S3: ods.s3.alert_action.command ----
    def enviar_acao(self, acao: AcaoAlertaS3) -> ReplyAcaoS3:
        payload = acao.model_dump(mode="json", exclude_none=True)
        if acao.mute_until is not None:
            payload["mute_until"] = _iso(acao.mute_until)
        reply = self._bus.requisitar(
            comando("ods.s3.alert_action.command", "S3", payload), "ods.s3.alert_action.reply",
            chave=acao.alert_id,  # o S3 usa alert_id como chave de particao
        )["payload"]
        erro = reply.get("error")
        return ReplyAcaoS3(
            status=reply.get("status", "ERROR"), alert_id=reply.get("alert_id"), state=reply.get("state"),
            error=ErroReply(code=erro.get("code", "ERROR"), message=erro.get("message", "")) if isinstance(erro, dict) else None,
        )

    # ---- A5 -> S3: artefato ROUTING ----
    def publicar_routing(self, descritor: dict, conteudo: dict) -> bool:
        anunciar(self._bus, DescritorArtefato(**descritor))
        return True


class S4ClientKafka(S4Client):
    """Descritores de clipe: do cache de `ods.s4.clip` ou, se ainda nao chegou, por `ods.s4.clip.query`."""

    def __init__(self, bus: Barramento):
        self._bus = bus
        self._clipes: dict[str, ClipeS4] = {}
        self._por_evento: dict[str, ClipeS4] = {}
        self._sem_clipe: dict[str, float] = {}  # event_id -> quando consultou e o S4 nao tinha (evita consultar a cada busca)
        self._trava = threading.Lock()
        bus.assinar("ods.s4.clip", self._ao_receber_clipe)

    ESPERA_SEM_CLIPE_S = 60.0

    def _guardar(self, clipe: ClipeS4) -> None:
        self._clipes[clipe.clip_id] = clipe
        atual = self._por_evento.get(clipe.event_id) if clipe.event_id else None
        # Por evento, o video (CLIP) vale mais que a foto (SNAPSHOT); entre iguais, fica o primeiro.
        if clipe.event_id and (atual is None or (atual.media_type == "SNAPSHOT" and clipe.media_type == "CLIP")):
            self._por_evento[clipe.event_id] = clipe
            self._sem_clipe.pop(clipe.event_id, None)

    def _ao_receber_clipe(self, env: dict) -> None:
        try:
            clipe = ClipeS4(**env["payload"])
        except ValidationError as exc:
            log.warning("ods.s4.clip descartado: payload fora do contrato (%s)", exc.errors()[0]["loc"])
            return
        with self._trava:
            self._guardar(clipe)

    def obter_clipe(self, clip_id: str) -> ClipeS4 | None:
        with self._trava:
            if clip_id in self._clipes:
                return self._clipes[clip_id]
        try:
            reply = self._bus.requisitar(
                consulta("ods.s4.clip.query", "S4", {"clip_id": clip_id}), settings.s4_clip_reply_schema,
            )["payload"]
        except ErroDoBarramento as exc:  # sem evidencia nao derruba a tela de historico
            log.warning("clipe %s indisponivel: %s", clip_id, exc)
            return None
        clipes = reply.get("clips", []) if reply.get("status") == "OK" else []
        if not clipes:
            return None  # nao existe ou ja expirou
        clipe = ClipeS4(**clipes[0])
        with self._trava:
            self._guardar(clipe)
        return clipe

    def clipe_do_evento(self, event_id: str) -> ClipeS4 | None:
        """Do cache de ods.s4.clip; senao, ods.s4.clip.query por event_id (o S4 devolve todos os clipes do evento)."""
        agora = time.monotonic()
        with self._trava:
            if event_id in self._por_evento:
                return self._por_evento[event_id]
            if agora - self._sem_clipe.get(event_id, -1e9) < self.ESPERA_SEM_CLIPE_S:
                return None
            self._sem_clipe[event_id] = agora
        try:
            reply = self._bus.requisitar(
                consulta("ods.s4.clip.query", "S4", {"event_id": event_id}), settings.s4_clip_reply_schema,
            )["payload"]
        except ErroDoBarramento as exc:
            log.warning("clipe do evento %s indisponivel: %s", event_id, exc)
            return None
        for item in reply.get("clips", []) if reply.get("status") == "OK" else []:
            try:
                clipe = ClipeS4(**item)
            except ValidationError:
                continue
            with self._trava:
                self._guardar(clipe)
        with self._trava:
            return self._por_evento.get(event_id)

    def url_de_reproducao(self, media_uri: str, clip_id: str | None = None) -> str:
        """Endereco HTTP do clipe, por A5_S4_PLAYBACK_BASE. O S4 serve a midia por clip_id
        (`GET /api/v1/clips/{clip_id}/media`, 02/12/2026); o s4://... e so uma referencia interna. Com `{clip_id}` na
        base, o endereco e montado pelo clip_id (ex.: `/s4-midia/{clip_id}/media`, repassado pelo nginx do front, para
        o navegador nao bloquear video HTTP numa pagina HTTPS). Sem `{clip_id}`, a base troca o prefixo s4://.
        Sem base, devolve a propria referencia: o front mostra que o clipe existe, sem video."""
        base = settings.s4_playback_base
        if base and "{clip_id}" in base:
            return base.replace("{clip_id}", clip_id) if clip_id else media_uri
        if base:
            return media_uri.replace("s4://", base.rstrip("/") + "/", 1)
        return media_uri


def ler_cauda(bus: Barramento, schema: str, n: int) -> list[dict]:
    """Ultimas `n` mensagens de um topico, validadas, sem grupo de consumo (nao mexe nos offsets do A5). Serve para
    recuperar o que foi publicado antes do A5 subir (cameras do P6, calibracoes do I3). Fora do Kafka: []."""
    if not isinstance(bus, BarramentoKafka):
        return []
    try:
        from confluent_kafka import Consumer, TopicPartition
    except ImportError:
        return []
    topico = topico_de(schema)
    c = Consumer({"bootstrap.servers": settings.kafka_bootstrap, "group.id": f"{settings.kafka_group_id}-leitura",
                  "enable.auto.commit": False})
    lidas: list[dict] = []
    try:
        md = c.list_topics(topico, timeout=5)
        if topico not in md.topics or md.topics[topico].error is not None:
            return []
        for part in md.topics[topico].partitions:
            lo, hi = c.get_watermark_offsets(TopicPartition(topico, part), timeout=5)
            inicio = max(lo, hi - n)
            if hi <= inicio:
                continue
            c.assign([TopicPartition(topico, part, inicio)])
            for _ in range(hi - inicio):
                msg = c.poll(3.0)
                if msg is None:
                    break
                if msg.error():
                    continue
                env, _motivo = validar_envelope(msg.value(), {schema})
                if env is not None:
                    lidas.append(env)
    except Exception as exc:  # broker fora: segue com o que ja sabe
        log.warning("nao foi possivel ler %s: %s", topico, exc)
    finally:
        c.close()
    return lidas


class P6ClientKafka(P6Client):
    """Cameras reais do P6 pelo Kafka (o 6c nao tem uma consulta de "lista de cameras").

    - fontes: `sources` de `ods.session.started` (o P6 publica a cada sessao LIVE/REPLAY);
    - resolucao: `image_width`/`image_height` de `ods.p4.frame` da fonte. O fluxo de quadros NAO e consumido
      continuamente (pesado para a VM): so a cauda do topico e lida quando aparece fonte nova;
    - mais as cameras fixas de A5_P6_CAMERAS ("id:Nome:LxA;...") e, se A5_P6_INCLUIR_MOCK=true, as de demonstracao.

    Quadro parado: o 6c nao define (o video vai por canal proprio), entao a imagem de fundo e uma referencia
    desenhada no tamanho real da camera. Ver docs/contratos.md."""

    RESOLUCAO_PADRAO = (1280, 720)
    CAUDA_SESSOES = 50
    CAUDA_QUADROS = 300

    def __init__(self, bus: Barramento):
        self._bus = bus
        self._trava = threading.Lock()
        self._cameras: dict[str, CameraP6] = {}
        self._sem_resolucao: set[str] = set()
        self._historico_lido = False
        self._carregar_guardadas()
        for item in filter(None, (p.strip() for p in settings.p6_cameras.split(";"))):
            try:
                cid, nome, tam = (item.split(":") + ["", ""])[:3]
                largura, altura = (int(v) for v in tam.lower().split("x")) if tam else self.RESOLUCAO_PADRAO
                self._cameras[cid] = CameraP6(id=cid, nome=nome or cid, largura=largura, altura=altura, fonte="config")
            except ValueError:
                log.error("A5_P6_CAMERAS: item invalido %r (use id:Nome:LxA)", item)
        bus.assinar("ods.session.started", self._ao_iniciar_sessao)

    # ---- persistencia (o broker apaga mensagens antigas) ----
    def _carregar_guardadas(self) -> None:
        from src.a5.db.session import sessao
        from src.a5.db.tables import CameraP6Row

        try:
            with sessao() as s:
                for r in s.query(CameraP6Row).all():
                    self._cameras[r.id] = CameraP6(id=r.id, nome=r.nome, largura=r.largura, altura=r.altura, fonte="p6-kafka")
                    if not r.resolucao_conhecida:
                        self._sem_resolucao.add(r.id)
        except Exception as exc:  # banco ainda sem a tabela (init_db nao rodou): segue so com o Kafka
            log.warning("P6: nao foi possivel ler as cameras guardadas: %s", exc)

    def _guardar(self, cam: CameraP6) -> None:
        from datetime import timezone

        from src.a5.db.session import sessao
        from src.a5.db.tables import CameraP6Row

        try:
            with sessao() as s:
                s.merge(CameraP6Row(id=cam.id, nome=cam.nome, largura=cam.largura, altura=cam.altura,
                                    resolucao_conhecida=cam.id not in self._sem_resolucao,
                                    visto_em=datetime.now(timezone.utc)))
        except Exception as exc:
            log.warning("P6: nao foi possivel guardar a camera %s: %s", cam.id, exc)

    # ---- fontes ----
    def _registrar_fontes(self, fontes) -> None:
        novas: list[CameraP6] = []
        with self._trava:
            for cid in fontes or []:
                if isinstance(cid, str) and cid and cid not in self._cameras:
                    largura, altura = self.RESOLUCAO_PADRAO
                    self._cameras[cid] = CameraP6(id=cid, nome=f"Câmera {cid}", largura=largura, altura=altura, fonte="p6-kafka")
                    self._sem_resolucao.add(cid)
                    novas.append(self._cameras[cid])
        for cam in novas:
            self._guardar(cam)

    def _ao_iniciar_sessao(self, env: dict) -> None:
        self._registrar_fontes(env["payload"].get("sources"))

    def _aplicar_quadros(self, envelopes: list[dict]) -> None:
        atualizadas: list[CameraP6] = []
        with self._trava:
            for env in envelopes:
                cid, p = env.get("source_id"), env["payload"]
                if cid in self._cameras and cid in self._sem_resolucao and p.get("image_width") and p.get("image_height"):
                    cam = self._cameras[cid]
                    self._cameras[cid] = cam.model_copy(update={"largura": int(p["image_width"]), "altura": int(p["image_height"])})
                    self._sem_resolucao.discard(cid)
                    atualizadas.append(self._cameras[cid])
        for cam in atualizadas:
            self._guardar(cam)

    def _ler_cauda(self, schema: str, n: int) -> list[dict]:
        return ler_cauda(self._bus, schema, n)

    def _atualizar(self) -> None:
        if not self._historico_lido:
            self._historico_lido = True
            for env in self._ler_cauda("ods.session.started", self.CAUDA_SESSOES):
                self._ao_iniciar_sessao(env)
        if self._sem_resolucao:
            self._aplicar_quadros(self._ler_cauda("ods.p4.frame", self.CAUDA_QUADROS))

    # ---- P6Client ----
    def listar_cameras(self) -> list[CameraP6]:
        self._atualizar()
        from src.a5.integrations.p6_client import _CAMERAS_MOCK

        with self._trava:
            reais = [c.model_copy() for c in self._cameras.values()]
        if settings.p6_incluir_mock:
            reais += [c.model_copy() for c in _CAMERAS_MOCK if c.id not in self._cameras]
        return reais

    def obter_frame(self, camera_id: str) -> FrameP6:
        cameras = self.listar_cameras()
        for indice, camera in enumerate(cameras):
            if camera.id == camera_id:
                rotulo = ("QUADRO SIMULADO (P6 mock)" if camera.fonte == "p6-mock"
                          else "Imagem de referência (a câmera não envia foto parada)")
                return FrameP6(camera_id=camera.id, content_type="image/svg+xml", conteudo=_quadro_svg(camera, indice, rotulo),
                               largura=camera.largura, altura=camera.altura)
        raise LookupError(f"Camera '{camera_id}' nao existe no P6.")


class I3ClientKafka(I3Client):
    """Calibracoes reais do I3 (`ods.i3.calibration`): homografia pixel -> metros por camera (`source_id`).

    Guarda a ultima de cada camera (a de `valid_from` mais recente). As que sairam antes do A5 subir vem da cauda
    do topico; as novas chegam pela assinatura. Camera sem calibracao: None (as zonas dela vao ao S1 em PIXELS)."""

    CAUDA = 200

    def __init__(self, bus: Barramento):
        self._bus = bus
        self._trava = threading.Lock()
        self._por_camera: dict[str, CalibracaoI3] = {}
        self._historico_lido = False
        bus.assinar("ods.i3.calibration", self._ao_receber)

    def _ao_receber(self, env: dict) -> None:
        p = env["payload"]
        try:
            cal = CalibracaoI3(
                source_id=env.get("source_id") or p["source_id"],
                artifact_version=env.get("artifact_version") or p.get("artifact_version") or "",
                valid_from=p.get("valid_from") or env.get("published_at"),
                image_width=p["image_width"], image_height=p["image_height"],
                homography_px_to_m=p["homography_px_to_m"], space_id=p["reference_frame"]["space_id"],
            )
        except (KeyError, TypeError, ValidationError) as exc:
            log.warning("ods.i3.calibration descartado: fora do esperado (%s)", exc)
            return
        with self._trava:
            atual = self._por_camera.get(cal.source_id)
            if atual is None or cal.valid_from >= atual.valid_from:
                self._por_camera[cal.source_id] = cal

    def obter_calibracao(self, camera_id: str) -> CalibracaoI3 | None:
        if not self._historico_lido:
            self._historico_lido = True
            for env in ler_cauda(self._bus, "ods.i3.calibration", self.CAUDA):
                self._ao_receber(env)
        with self._trava:
            return self._por_camera.get(camera_id)
