"""
Barramento de mensagens (B3 / Kafka do B2). Transporte textual: o envelope 6c em JSON.

Regras seguidas (Guia de Uso do Kafka e 6c):
  - o endereco do broker vem da configuracao (A5_KAFKA_BOOTSTRAP), nunca fixo no codigo;
  - um topico por schema (6c). Se o TRA-1 adotar outros nomes, A5_KAFKA_TOPIC_MAP troca sem mexer no codigo;
  - group.id proprio do A5 (A5_KAFKA_GROUP_ID);
  - todo envelope recebido e validado em tres niveis (JSON valido; campos obrigatorios, schema e versao
    esperados; payload objeto). Se falhar, e descartado e o motivo vai para o log;
  - a mesma mensagem pode chegar duas vezes (message_id repetido e descartado);
  - comando e consulta esperam a reply (correlation_id = message_id do pedido); se nao vier, o MESMO envelope
    (mesmo message_id, entao o servidor responde igual sem repetir o efeito) e reenviado uma vez;
  - nada de poll em laco apertado: poll de 1 s e espera de 1 s depois de erro de leitura;
  - toda mensagem que o A5 publica e validada ANTES de ir ao Kafka pelo `ods-validator` (TRA-2, JSON Schemas do
    ods-26-2/b1). Fora do contrato: nao e enviada e vira ErroDoBarramento (A5_VALIDAR_CONTRATOS=false desliga).

Testado contra o Kafka da nuvem (34.66.235.91:9093) em 27/11/2026; os testes automaticos usam `BarramentoMemoria`
e um Kafka falso em memoria.
"""
import json
import logging
import re
import threading
import time
from abc import ABC, abstractmethod
from collections import OrderedDict
from typing import Callable

from src.a5.config import settings
from src.a5.integrations.contracts.envelope import EnvelopeODS

log = logging.getLogger("a5.bus")

# Campos de envelope exigidos pelos JSON Schemas do b1 (Especificacao 1.0). schema_version e published_at sao
# opcionais no contrato: o P6, por exemplo, publica ods.session.started sem eles.
CAMPOS_OBRIGATORIOS = ("message_type", "message_id", "schema", "producer", "payload")
VERSAO_SUPORTADA = "1."
_MICROS = re.compile(r"(T\d\d:\d\d:\d\d\.\d{3})\d{3}Z")

# Schemas de reply que o A5 espera (um topico por schema). A do S4 vem da configuracao (ver config.py).
_SCHEMAS_REPLY_FIXOS = (
    "ods.s2.rules.reply",
    "ods.s3.alert.reply",
    "ods.s3.alert_action.reply",
    "ods.s3.alerts.reply",
)


def schemas_reply() -> tuple[str, ...]:
    return _SCHEMAS_REPLY_FIXOS + (settings.s4_clip_reply_schema,)


class ErroDoBarramento(Exception):
    """Falha de transporte (broker fora, entrega recusada, resposta que nao veio)."""


class TempoEsgotado(ErroDoBarramento):
    """A reply nao chegou no prazo, mesmo depois de reenviar o pedido."""


def topico_de(schema: str) -> str:
    """Nome do topico de um schema: o proprio schema (6c), salvo A5_KAFKA_TOPIC_MAP."""
    if settings.kafka_topic_map:
        try:
            return json.loads(settings.kafka_topic_map).get(schema, schema)
        except (ValueError, AttributeError):
            log.error("A5_KAFKA_TOPIC_MAP invalido; usando o schema como topico")
    return schema


class _ValidadorContrato:
    """ods-validator carregado uma vez. Schema que a biblioteca nao conhece (ex.: ods.s4.clip.query, fora da
    Especificacao 1.0) passa sem validar e fica no log; sem a biblioteca instalada, a validacao e pulada."""

    def __init__(self) -> None:
        self._val = None
        self._carregado = False
        self._topicos: set[str] = set()

    def _carregar(self):
        if not self._carregado:
            self._carregado = True
            try:
                from ods_validator import Validator

                self._val = Validator()
                t = self._val.topics
                self._topicos = set(t() if callable(t) else t)
            except Exception as exc:  # biblioteca ausente ou schemas quebrados: nao derruba o A5
                log.warning("ods-validator indisponivel; mensagens saem sem validacao de contrato (%s)", exc)
        return self._val

    def erros(self, corpo: dict) -> list[str]:
        if not settings.validar_contratos:
            return []
        val = self._carregar()
        if val is None:
            return []
        if corpo.get("schema") not in self._topicos:
            log.debug("schema %s fora do ods-validator; enviado sem validar", corpo.get("schema"))
            return []
        return val.find_message_errors(corpo)


validador_contrato = _ValidadorContrato()


def conferir_contrato(bruto: bytes) -> None:
    """Barra no A5 a mensagem fora do contrato (guia do TRA-2: validar antes de publicar)."""
    corpo = json.loads(bruto)
    erros = validador_contrato.erros(corpo)
    if erros:
        log.error("mensagem fora do contrato, nao enviada: schema=%s message_id=%s erro=%s", corpo.get("schema"),
                  corpo.get("message_id"), "; ".join(erros))
        raise ErroDoBarramento(f"{corpo.get('schema')} fora do contrato: {'; '.join(erros)}")


def serializar(env: EnvelopeODS) -> bytes:
    """Envelope 6c em JSON/UTF-8, com datas em milissegundos (como nos exemplos do 6c)."""
    corpo = env.model_dump(mode="json", by_alias=True, exclude_none=True)
    if settings.kafka_envelope_occurred_at:
        corpo["occurred_at"] = corpo["published_at"]  # o guia do Kafka lista occurred_at como obrigatorio
    texto = json.dumps(corpo, ensure_ascii=False, separators=(",", ":"))
    return _MICROS.sub(r"\1Z", texto).encode("utf-8")


def validar_envelope(bruto: bytes | str, schemas_aceitos: set[str]) -> tuple[dict | None, str | None]:
    """Tres niveis do guia (4.3). Devolve (envelope, None) ou (None, motivo) para descartar."""
    try:
        env = json.loads(bruto.decode("utf-8") if isinstance(bruto, bytes) else bruto)
    except (ValueError, UnicodeDecodeError):
        return None, "JSON invalido"
    if not isinstance(env, dict):
        return None, "envelope nao e um objeto"
    for campo in CAMPOS_OBRIGATORIOS:
        if campo not in env:
            return None, f"campo obrigatorio ausente: {campo}"
    if env["message_type"] not in ("event", "command", "query", "reply"):
        return None, f"message_type invalido: {env['message_type']}"
    if env["schema"] not in schemas_aceitos:
        return None, f"schema inesperado: {env['schema']}"
    if "schema_version" in env and not str(env["schema_version"]).startswith(VERSAO_SUPORTADA):
        return None, f"versao nao suportada: {env['schema_version']}"
    if not isinstance(env["payload"], dict):
        return None, "payload nao e um objeto"
    if env["message_type"] == "reply" and not env.get("correlation_id"):
        return None, "reply sem correlation_id"
    return env, None


class Barramento(ABC):
    """Interface usada pelos clientes de S1, S2, I9, S3 e S4."""

    @abstractmethod
    def publicar(self, env: EnvelopeODS, chave: str | None = None) -> None:
        """Entrega o envelope ao topico do seu schema (ou levanta ErroDoBarramento)."""

    @abstractmethod
    def requisitar(self, env: EnvelopeODS, schema_reply: str, chave: str | None = None) -> dict:
        """Publica um comando/consulta e devolve o envelope da reply (ou levanta TempoEsgotado)."""

    @abstractmethod
    def assinar(self, schema: str, tratador: Callable[[dict], None]) -> None:
        """Recebe os eventos deste schema (ja validados e sem repeticao de message_id)."""

    def iniciar(self) -> None:  # pragma: no cover - sobrescrito
        pass

    def parar(self) -> None:  # pragma: no cover - sobrescrito
        pass

    @abstractmethod
    def saude(self) -> str:
        ...


class _BarramentoBase(Barramento):
    """Recebimento comum: validacao, repeticao de message_id, tratadores e replies pendentes."""

    VISTOS_MAX = 20_000

    def __init__(self) -> None:
        self._tratadores: dict[str, list[Callable[[dict], None]]] = {}
        self._pendentes: dict[str, dict] = {}
        self._vistos: OrderedDict[str, None] = OrderedDict()
        self._trava = threading.Lock()
        self.descartadas: list[str] = []  # motivos (para teste e diagnostico)

    def assinar(self, schema: str, tratador: Callable[[dict], None]) -> None:
        with self._trava:
            self._tratadores.setdefault(schema, []).append(tratador)
        self._ao_assinar(schema)

    def _ao_assinar(self, schema: str) -> None:
        pass

    def _schemas_aceitos(self) -> set[str]:
        return set(self._tratadores) | set(schemas_reply())

    def _recebido(self, bruto: bytes | str) -> None:
        env, motivo = validar_envelope(bruto, self._schemas_aceitos())
        if env is None:
            self.descartadas.append(motivo or "")
            log.warning("mensagem descartada: %s", motivo)
            return
        if env["message_type"] == "reply":
            with self._trava:
                espera = self._pendentes.get(env["correlation_id"])
            if espera is not None and espera["schema"] == env["schema"]:
                log.info("reply recebida schema=%s message_id=%s correlation_id=%s producer=%s status=%s",
                         env["schema"], env["message_id"], env["correlation_id"], env.get("producer"),
                         (env.get("payload") or {}).get("status"))
                espera["reply"] = env
                espera["evento"].set()
            return  # reply de outro pedido (topico compartilhado): nao e nossa
        with self._trava:
            if env["message_id"] in self._vistos:
                log.debug("message_id repetido descartado: %s", env["message_id"])
                return
            self._vistos[env["message_id"]] = None
            while len(self._vistos) > self.VISTOS_MAX:
                self._vistos.popitem(last=False)
            tratadores = list(self._tratadores.get(env["schema"], []))
        log.info("recebida schema=%s message_id=%s producer=%s source_id=%s captured_at=%s", env["schema"],
                 env["message_id"], env.get("producer"), env.get("source_id"), env.get("captured_at"))
        for t in tratadores:
            try:
                t(env)
            except Exception:  # um tratador com defeito nao derruba o consumidor
                log.exception("erro ao tratar schema=%s message_id=%s", env["schema"], env["message_id"])

    def requisitar(self, env: EnvelopeODS, schema_reply: str, chave: str | None = None) -> dict:
        espera = {"schema": schema_reply, "evento": threading.Event(), "reply": None}
        with self._trava:
            self._pendentes[env.message_id] = espera
        self._garantir_escuta(schema_reply)
        try:
            for tentativa in (1, 2):
                self.publicar(env, chave)  # reenvio: mesmo message_id (idempotente no servidor)
                if espera["evento"].wait(settings.kafka_reply_timeout_s):
                    return espera["reply"]
                log.warning("sem reply schema=%s message_id=%s tentativa=%d", env.schema_name, env.message_id, tentativa)
            raise TempoEsgotado(f"sem resposta de {schema_reply} em {settings.kafka_reply_timeout_s:g} s")
        finally:
            with self._trava:
                self._pendentes.pop(env.message_id, None)

    def _garantir_escuta(self, schema_reply: str) -> None:
        pass


class BarramentoMemoria(_BarramentoBase):
    """Sem broker: tudo em memoria. Serve ao desenvolvimento e aos testes.

    `publicar` guarda o envelope em `publicadas` e o entrega aos tratadores; `responder(schema, fn)` faz de conta
    que o servidor atende comandos/consultas; `injetar(...)` faz de conta que chegou um evento."""

    def __init__(self) -> None:
        super().__init__()
        self.publicadas: list[dict] = []
        self.chaves: list[str | None] = []
        self._respostas: dict[str, Callable[[dict], dict | None]] = {}
        self._schema_reply: dict[str, str] = {}
        self.entregas_falham = False
        self.perder_proximas = 0  # quantos pedidos ficam sem reply (simula perda)

    def responder(self, schema_pedido: str, schema_reply: str, fn: Callable[[dict], dict | None]) -> None:
        self._respostas[schema_pedido] = fn
        self._schema_reply[schema_pedido] = schema_reply

    def publicar(self, env: EnvelopeODS, chave: str | None = None) -> None:
        if self.entregas_falham:
            raise ErroDoBarramento("broker indisponivel (simulado)")
        bruto = serializar(env)
        conferir_contrato(bruto)
        corpo = json.loads(bruto)
        self.publicadas.append(corpo)
        self.chaves.append(chave)
        self._recebido(bruto)
        fn = self._respostas.get(env.schema_name)
        if fn is not None and env.message_type in ("command", "query"):
            if self.perder_proximas > 0:
                self.perder_proximas -= 1
                return
            payload = fn(corpo)
            if payload is not None:
                self.injetar(self._schema_reply[env.schema_name], payload, tipo="reply", correlation_id=env.message_id, produtor=env.target or "")

    def injetar(self, schema: str, payload: dict, tipo: str = "event", correlation_id: str | None = None,
                produtor: str = "S3", message_id: str | None = None, **extra) -> str:
        """Entrega ao A5 uma mensagem que 'veio do barramento'. Devolve o message_id."""
        import uuid
        from datetime import datetime, timezone

        env = {
            "message_type": tipo, "message_id": message_id or str(uuid.uuid4()), "schema": schema,
            "schema_version": "1.0", "producer": produtor,
            "published_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "payload": payload, **extra,
        }
        if correlation_id:
            env["correlation_id"] = correlation_id
        self._recebido(json.dumps(env))
        return env["message_id"]

    def saude(self) -> str:
        return "ok (memoria)"


class BarramentoKafka(_BarramentoBase):
    """Cliente confluent-kafka (biblioteca recomendada para Python no guia do B2)."""

    def __init__(self, bootstrap: str | None = None, group_id: str | None = None, fabrica=None) -> None:
        super().__init__()
        self._bootstrap = bootstrap or settings.kafka_bootstrap
        self._group_id = group_id or settings.kafka_group_id
        self._fabrica = fabrica  # (Producer, Consumer): injetada nos testes; senao confluent_kafka
        self._produtor = None
        self._thread: threading.Thread | None = None
        self._parar = threading.Event()
        self._pronto = threading.Event()
        self._topicos: set[str] = {topico_de(s) for s in schemas_reply()}  # replies: assinadas desde o inicio
        self._topicos_mudaram = threading.Event()
        self._topicos_mudaram.set()

    # ---- confluent-kafka (import so quando precisa: o modo mock nao exige a biblioteca) ----
    def _classes(self):
        if self._fabrica is not None:
            return self._fabrica
        from confluent_kafka import Consumer, Producer

        return Producer, Consumer

    def _obter_produtor(self):
        if self._produtor is None:
            Producer, _ = self._classes()
            self._produtor = Producer({"bootstrap.servers": self._bootstrap, "client.id": "a5-backend"})
        return self._produtor

    def publicar(self, env: EnvelopeODS, chave: str | None = None) -> None:
        erros: list[str] = []

        def ao_entregar(err, _msg):
            if err is not None:
                erros.append(str(err))

        bruto = serializar(env)
        conferir_contrato(bruto)
        try:
            p = self._obter_produtor()
            p.produce(topic=topico_de(env.schema_name), value=bruto, key=chave, callback=ao_entregar)
            faltando = p.flush(10)
        except Exception as exc:  # BufferError, KafkaException, falta da biblioteca...
            raise ErroDoBarramento(f"falha ao publicar {env.schema_name}: {exc}") from exc
        if erros or faltando:
            log.error("falha ao publicar schema=%s message_id=%s correlation_id=%s erro=%s", env.schema_name,
                      env.message_id, env.correlation_id, erros[0] if erros else "tempo esgotado")
            raise ErroDoBarramento(f"entrega recusada para {env.schema_name}: {erros[0] if erros else 'tempo esgotado'}")
        log.info("publicada schema=%s message_id=%s correlation_id=%s target=%s artifact_version=%s",
                 env.schema_name, env.message_id, env.correlation_id, env.target, env.artifact_version)

    # ---- consumo ----
    def _ao_assinar(self, schema: str) -> None:
        self._topicos.add(topico_de(schema))
        self._topicos_mudaram.set()

    def _garantir_escuta(self, schema_reply: str) -> None:
        self._topicos.add(topico_de(schema_reply))
        self._topicos_mudaram.set()
        self.iniciar()
        if not self._pronto.wait(15):
            raise ErroDoBarramento("o consumidor Kafka nao conseguiu se conectar (veja A5_KAFKA_BOOTSTRAP)")

    def iniciar(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._parar.clear()
        self._thread = threading.Thread(target=self._laco, name="a5-kafka", daemon=True)
        self._thread.start()

    def parar(self) -> None:
        self._parar.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None
        if self._produtor is not None:
            self._produtor.flush(5)

    def _laco(self) -> None:
        _, Consumer = self._classes()
        try:
            c = Consumer({
                "bootstrap.servers": self._bootstrap, "group.id": self._group_id,
                "auto.offset.reset": "latest",  # o historico vem por ods.s3.alerts.query, nao reprocessando o topico
                "enable.auto.commit": True,
            })
        except Exception:
            log.exception("nao foi possivel criar o consumidor Kafka")
            return
        avisados: set[str] = set()
        try:
            while not self._parar.is_set():
                if self._topicos_mudaram.is_set():
                    self._topicos_mudaram.clear()
                    c.subscribe(sorted(self._topicos), on_assign=lambda *_: self._pronto.set())
                msg = c.poll(1.0)  # espera ate 1 s; nunca em laco apertado
                if msg is None:
                    continue
                if msg.error():
                    texto = str(msg.error())
                    if texto not in avisados:  # ex.: topico que ainda nao existe no broker: avisa uma vez so
                        avisados.add(texto)
                        log.warning("erro de leitura do Kafka: %s", texto)
                    self._parar.wait(1.0)
                    continue
                self._recebido(msg.value())
        finally:
            c.close()

    def saude(self) -> str:
        try:
            self._obter_produtor().list_topics(timeout=3)
            return f"ok ({self._bootstrap})"
        except Exception as exc:
            return f"erro: {exc}"


_barramento: Barramento | None = None
_COMPONENTES = ("s1", "s2", "i9", "s3", "s4", "p6", "i3")


def usa_kafka(componente: str) -> bool:
    """True se o cliente deste componente fala pelo Kafka. A5_<C>_CLIENT manda quando definido ("kafka" ou "mock",
    ex.: A5_S2_CLIENT=mock enquanto o S2 nao responde); vazio segue A5_BUS."""
    escolha = (getattr(settings, f"{componente}_client") or "").strip().lower()
    if escolha:
        return escolha == "kafka"
    return settings.bus == "kafka"


def get_bus() -> Barramento | None:
    """O barramento unico do A5, ou None quando todos os clientes sao mock."""
    global _barramento
    if not any(usa_kafka(c) for c in _COMPONENTES):
        return None
    if _barramento is None:
        _barramento = BarramentoKafka()
    return _barramento
