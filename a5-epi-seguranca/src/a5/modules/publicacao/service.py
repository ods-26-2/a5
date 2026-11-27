"""
Publicacao dos artefatos do A5 (arquitetura 6c): o que o A5 ENVIA aos outros componentes.

  ZONES        -> S1   um artefato por camera: em METROS (homografia do I3) ou, sem calibracao, em PIXELS
  RULES        -> S2   o conjunto inteiro de regras (o comando substitui o que o S2 tinha)
  PPE_CATALOG  -> I9   itens de EPI e exigencia por zona
  ROUTING      -> S3   severidade (definida pelo A5, calculada pelo S3), destinatarios e canais

`sincronizar()` monta os quatro a partir do estado atual (zonas ativas, politicas vigentes, catalogo
de EPIs) e so envia o que MUDOU desde o ultimo envio bem-sucedido (o ultimo envio fica na tabela
`artefatos_publicados`). Por isso e seguro chamar depois de qualquer alteracao e tambem para
tentar de novo apos uma falha: o que ja foi entregue nao e reenviado.

`reanunciar()` repete no `ods.artifact.published` a versao vigente de cada artefato (mesma versao, uri atualizada
para o A5_REGISTRY_BASE_URL atual). Roda na partida com Kafka: consumidor que subiu depois, ou um A5 que antes
rodava com mocks, nao fica sem o anuncio.

Hashes: a coluna `hash_sha256` da tabela guarda o hash da BASE (o que define se mudou); o `hash_sha256` do
descritor e o SHA-256 dos bytes que GET /registro/<id>/<n> devolve (JSON canonico do conteudo), para o
consumidor conferir o que baixou.
"""
import hashlib
import json
import logging
import threading
import time
from datetime import datetime, timezone

from src.a5.config import settings
from src.a5.db.session import sessao
from src.a5.db.tables import ArtefatoPublicadoRow
from src.a5.integrations.contracts.artefatos import (
    ConteudoPpeCatalog,
    ConteudoRegras,
    ConteudoZones,
    DescritorArtefato,
    ExigenciaZona,
    ItemCatalogo,
    RegraS2,
    ZonaS1,
)
from src.a5.integrations.i3_client import I3Client, get_i3_client
from src.a5.integrations.i9_client import I9Client, get_i9_client
from src.a5.integrations.s1_client import S1Client, get_s1_client
from src.a5.integrations.s2_client import S2Client, get_s2_client
from src.a5.integrations.s3_client import S3Client, get_s3_client
from src.a5.modules.catalogo_epi.repository import CatalogoRepository, get_catalogo_repository
from src.a5.modules.politica_violacao.repository import PoliticaRepository, get_politica_repository
from src.a5.modules.severidade.service import SeveridadeService
from src.a5.modules.zonas.homografia import poligono_em_metros
from src.a5.modules.zonas.repository import ZonaRepository, get_zona_repository
from src.a5.integrations.p6_client import P6Client, get_p6_client

log = logging.getLogger("a5.publicacao")

QUADRO_INTEIRO = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]


def _hash(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def conteudo_canonico(conteudo) -> bytes:
    """Bytes exatos servidos pelo registro: JSON UTF-8, chaves ordenadas, sem espacos."""
    return json.dumps(conteudo, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")


def hash_conteudo(conteudo) -> str:
    return hashlib.sha256(conteudo_canonico(conteudo)).hexdigest()


_trava_sincronizacao = threading.RLock()  # partida, laco de reenvio e rotas da API nao publicam ao mesmo tempo

# RULES pelo Kafka espera a reply do S2 (ate ~20 s). Para a API nao travar, quem chama pela API so marca a RULES
# como pendente e acorda o laco de segundo plano (main.py), que envia. Se o S2 nao responde, as tentativas seguintes
# esperam cada vez mais (60 s, 120 s ... ate RULES_ESPERA_MAX_S) para nao encher o topico ods.s2.rules.command.
acordar_publicacao = threading.Event()
RULES_ESPERA_MAX_S = 900
_rules_falhas = {"n": 0, "proxima": 0.0, "hash": None}


class PublicacaoService:
    def __init__(
        self,
        zonas: ZonaRepository | None = None,
        politicas: PoliticaRepository | None = None,
        catalogo: CatalogoRepository | None = None,
        p6: P6Client | None = None,
        i3: I3Client | None = None,
        s1: S1Client | None = None,
        s2: S2Client | None = None,
        i9: I9Client | None = None,
        s3: S3Client | None = None,
    ):
        self._zonas = zonas or get_zona_repository()
        self._politicas = politicas or get_politica_repository()
        self._catalogo = catalogo or get_catalogo_repository()
        self._p6 = p6 or get_p6_client()
        self._i3 = i3 or get_i3_client()
        self._s1 = s1 or get_s1_client()
        self._s2 = s2 or get_s2_client()
        self._i9 = i9 or get_i9_client()
        self._s3 = s3 or get_s3_client()

    # ---- montagem ---------------------------------------------------------------------

    def _politicas_vigentes_ativas(self):
        ativas = {z.id: z for z in self._zonas.listar() if z.ativa}
        return [(ativas[p.zona.id], p) for p in self._politicas.listar_vigentes() if p.zona.id in ativas]

    def montar_zones(self) -> tuple[dict[str, ConteudoZones], dict[str, str]]:
        """ZONES por camera (so zonas ativas; zona e camera sao 1:1).

        Com `zonas_coordenadas = METERS` e a camera calibrada no I3, o poligono desenhado (normalizado
        no quadro) vira pixels do quadro da calibracao e depois metros pela homografia, e o artefato
        leva o `space_id`. Camera sem calibracao sai em PIXELS (o S1 projeta, se quiser). Se a
        projecao falha para alguma zona, a camera inteira fica de fora e o erro volta no segundo item
        ({artifact_id: mensagem}); o S1 continua com a ultima versao boa."""
        resolucao = {c.id: (c.largura, c.altura) for c in self._p6.listar_cameras()}
        zonas_por_camera: dict[str, list] = {}
        for z in self._zonas.listar():
            if z.ativa:
                zonas_por_camera.setdefault(z.camera_id, []).append(z)

        conteudos: dict[str, ConteudoZones] = {}
        erros: dict[str, str] = {}
        for camera, zonas in zonas_por_camera.items():
            calibracao = self._i3.obter_calibracao(camera) if settings.zonas_coordenadas == "METERS" else None
            if calibracao is not None:
                largura, altura = calibracao.image_width, calibracao.image_height
            else:
                largura, altura = resolucao.get(camera, (1, 1))
            try:
                itens = []
                for z in zonas:
                    norm = [[p.x, p.y] for p in z.poligono] if len(z.poligono) >= 3 else QUADRO_INTEIRO
                    px = [(x * largura, y * altura) for x, y in norm]
                    if calibracao is not None:
                        try:
                            poligono = poligono_em_metros(calibracao.homography_px_to_m, px)
                        except ValueError as exc:
                            raise ValueError(f"zona '{z.id}': {exc}") from exc
                    else:
                        poligono = [[round(x, 1), round(y, 1)] for x, y in px]
                    itens.append(ZonaS1(
                        zone_id=z.id, name=z.nome or z.id, polygon=poligono,
                        enter_hysteresis_ms=settings.zona_histerese_entrada_ms,
                        exit_hysteresis_ms=settings.zona_histerese_saida_ms,
                    ))
            except ValueError as exc:
                erros[f"zones-a5-{camera}"] = f"Nao foi possivel converter a zona pela homografia de {camera}: {exc}"
                continue
            conteudos[camera] = ConteudoZones(
                coordinates="METERS" if calibracao is not None else "PIXELS",
                space_id=calibracao.space_id if calibracao is not None else None,
                source_ids=[camera], zones=itens,
            )
        return conteudos, erros

    def montar_regras(self) -> list[RegraS2]:
        regras: list[RegraS2] = []
        for zona, politica in self._politicas_vigentes_ativas():
            for req in politica.requisitos():
                regras.append(RegraS2(
                    rule_id=f"a5-{zona.id}-{req.epi_id}",
                    zone_id=zona.id,
                    equipment_item=req.epi_id,
                    min_confidence=settings.regra_min_confidence,
                    uncertain_below=settings.regra_uncertain_below,
                    min_duration_ms=req.tempo_tolerancia_segundos * 1000,
                    debounce_ms=settings.debounce_ms,
                ))
        return regras

    def montar_catalogo(self) -> ConteudoPpeCatalog:
        itens = [
            ItemCatalogo(equipment_item=e.id, name=e.nome, class_aliases=list(e.aliases))
            for e in self._catalogo.listar_epis() if e.ativo
        ]
        exigidas = [
            ExigenciaZona(zone_id=zona.id, items=[r.epi_id for r in politica.requisitos()])
            for zona, politica in self._politicas_vigentes_ativas()
        ]
        return ConteudoPpeCatalog(items=itens, required=exigidas)

    # ---- registro dos envios ----------------------------------------------------------

    def _ultimo(self, artifact_id: str) -> ArtefatoPublicadoRow | None:
        with sessao() as s:
            r = s.get(ArtefatoPublicadoRow, artifact_id)
            if r is not None:
                s.expunge(r)
            return r

    def _descritor(self, artifact_id: str, kind: str, hash_: str, conteudo: dict) -> DescritorArtefato:
        ultimo = self._ultimo(artifact_id)
        n = 1 + (int(ultimo.artifact_version.rsplit("-", 1)[1]) if ultimo else 0)
        return DescritorArtefato(
            artifact_id=artifact_id,
            artifact_version=f"{artifact_id}-{n}",
            kind=kind,
            uri=f"{settings.registry_base_url.rstrip('/')}/{artifact_id}/{n}",
            hash_sha256=hash_,
            valid_from=datetime.now(timezone.utc),
        )

    def _registrar(self, d: DescritorArtefato, destino: str, conteudo: dict, hash_base: str) -> None:
        with sessao() as s:
            r = s.get(ArtefatoPublicadoRow, d.artifact_id) or ArtefatoPublicadoRow(artifact_id=d.artifact_id)
            r.kind, r.destino, r.artifact_version, r.hash_sha256 = d.kind, destino, d.artifact_version, hash_base
            r.publicado_em = d.valid_from
            r.descritor = d.model_dump(mode="json")
            r.conteudo = conteudo
            s.merge(r)

    # ---- envio ------------------------------------------------------------------------

    def _rules_pelo_kafka(self) -> bool:
        from src.a5.integrations.kafka_clients import S2ClientKafka

        return isinstance(self._s2, S2ClientKafka)

    def sincronizar(self, incluir_regras: bool | None = None) -> dict:
        """Envia os artefatos que mudaram. Devolve {"enviados": [...], "erros": {artifact_id: msg},
        "pendentes": [...]}.

        `incluir_regras=None` (rotas da API): com o S2 pelo Kafka, a RULES fica pendente e vai pelo laco de
        segundo plano, sem a API esperar o S2; com mock, vai na hora. `True`: envia agora (laco de segundo plano)."""
        if incluir_regras is None:
            incluir_regras = not self._rules_pelo_kafka()
        with _trava_sincronizacao:
            return self._sincronizar(incluir_regras)

    def _sincronizar(self, incluir_regras: bool = True) -> dict:
        enviados: list[str] = []
        erros: dict[str, str] = {}
        pendentes: list[str] = []

        def tentar(artifact_id: str, kind: str, destino: str, base: dict, montar, enviar) -> None:
            h = _hash(base)
            ultimo = self._ultimo(artifact_id)
            if ultimo is not None and ultimo.hash_sha256 == h:
                return
            try:
                d = self._descritor(artifact_id, kind, h, base)
                conteudo = montar(d)
                servido = conteudo.model_dump(mode="json") if hasattr(conteudo, "model_dump") else conteudo
                d.hash_sha256 = hash_conteudo(servido)  # o que o consumidor baixa do registro
                enviar(d, conteudo)
                self._registrar(d, destino, servido, h)
                enviados.append(d.artifact_version)
            except Exception as exc:  # o proximo sincronizar() tenta de novo
                log.warning("Falha ao enviar %s: %s", artifact_id, exc)
                erros[artifact_id] = str(exc)

        # ZONES: uma por camera; camera que ficou sem zona recebe um ZONES vazio (so se tinha zona antes).
        zones, erros_zonas = self.montar_zones()
        erros.update(erros_zonas)
        with sessao() as s:
            anteriores = {
                r.artifact_id: r.conteudo for r in s.query(ArtefatoPublicadoRow).filter(ArtefatoPublicadoRow.kind == "ZONES")
            }
        for camera, conteudo in zones.items():
            tentar(f"zones-a5-{camera}", "ZONES", "S1", conteudo.model_dump(mode="json"),
                   lambda d, c=conteudo: c, lambda d, c: self._s1.publicar_zonas(d, c))
        for artifact_id, antigo in anteriores.items():
            camera = artifact_id.removeprefix("zones-a5-")
            if camera not in zones and f"zones-a5-{camera}" not in erros_zonas and antigo.get("zones"):
                vazio = ConteudoZones(source_ids=[camera], zones=[])
                tentar(artifact_id, "ZONES", "S1", vazio.model_dump(mode="json"),
                       lambda d, c=vazio: c, lambda d, c: self._s1.publicar_zonas(d, c))

        # PPE_CATALOG
        catalogo = self.montar_catalogo()
        tentar("ppe-a5", "PPE_CATALOG", "I9", catalogo.model_dump(mode="json"),
               lambda d: catalogo, lambda d, c: self._i9.publicar_catalogo(d, c))

        # ROUTING
        rotas = {"routes": SeveridadeService(publicacao=self).routes_6c()}
        tentar("routing-a5", "ROUTING", "S3", rotas, lambda d: rotas,
               lambda d, c: self._s3.publicar_routing(d.model_dump(mode="json"), c))

        # RULES por ultimo: espera a reply do S2 (ate ~20 s se ele estiver fora) sem atrasar os outros.
        # O comando substitui tudo, entao vai sempre o conjunto completo. Conjunto vazio so e
        # enviado se o S2 ja tinha regras (para apagar), nunca como primeiro envio.
        regras = self.montar_regras()
        ultimo = self._ultimo("rules-a5")
        base = [r.model_dump(mode="json") for r in regras]
        mudou = ultimo is None or ultimo.hash_sha256 != _hash({"rules": base})
        if mudou and (regras or (ultimo is not None and ultimo.conteudo.get("rules"))):
            h_rules = _hash({"rules": base})
            if not incluir_regras:
                pendentes.append("rules-a5")
                acordar_publicacao.set()  # o laco de segundo plano envia ja
            elif (self._rules_pelo_kafka() and _rules_falhas["hash"] == h_rules
                  and time.monotonic() < _rules_falhas["proxima"]):
                pendentes.append("rules-a5")  # S2 nao respondeu este mesmo conteudo ha pouco: espera o backoff
                incluir_regras = False

            def _montar(d: DescritorArtefato):
                return ConteudoRegras(artifact_version=d.artifact_version, rules=regras)

            def _enviar(d, c):
                reply = self._s2.enviar_regras(d, c)
                if reply.status != "OK":
                    raise RuntimeError(f"S2 recusou as regras: {reply.error_code}")

            if incluir_regras:
                tentar("rules-a5", "RULES", "S2", {"rules": base}, _montar, _enviar)
                if "rules-a5" in erros:
                    n = _rules_falhas["n"] + 1 if _rules_falhas["hash"] == h_rules else 1
                    espera = min(60 * 2 ** (n - 1), RULES_ESPERA_MAX_S)
                    _rules_falhas.update(n=n, proxima=time.monotonic() + espera, hash=h_rules)
                    log.warning("RULES sem resposta do S2 (%d tentativa(s)); proxima em %d s", n, espera)
                else:
                    _rules_falhas.update(n=0, proxima=0.0, hash=None)

        return {"enviados": enviados, "erros": erros, "pendentes": pendentes}

    def reanunciar(self) -> dict:
        """Repete no barramento o anuncio da versao vigente de cada artefato ja entregue (sem nova versao).
        Atualiza a `uri` se A5_REGISTRY_BASE_URL mudou e o hash para o do conteudo servido."""
        from src.a5.integrations.bus import get_bus
        from src.a5.integrations.kafka_clients import anunciar

        bus = get_bus()
        if bus is None:
            return {"reanunciados": [], "erros": {}}
        base = settings.registry_base_url.rstrip("/")
        feitos: list[str] = []
        erros: dict[str, str] = {}
        with _trava_sincronizacao:
            with sessao() as s:
                linhas = s.query(ArtefatoPublicadoRow).order_by(ArtefatoPublicadoRow.kind, ArtefatoPublicadoRow.artifact_id).all()
                for r in linhas:
                    n = r.artifact_version.rsplit("-", 1)[1]
                    d = DescritorArtefato(**{**r.descritor, "uri": f"{base}/{r.artifact_id}/{n}",
                                             "hash_sha256": hash_conteudo(r.conteudo)})
                    try:
                        anunciar(bus, d)
                    except Exception as exc:
                        log.warning("Falha ao reanunciar %s: %s", r.artifact_id, exc)
                        erros[r.artifact_id] = str(exc)
                        continue
                    r.descritor = d.model_dump(mode="json")
                    feitos.append(r.artifact_version)
        return {"reanunciados": feitos, "erros": erros}

    def listar_publicados(self) -> list[dict]:
        with sessao() as s:
            return [
                {
                    "artifact_id": r.artifact_id, "kind": r.kind, "destino": r.destino,
                    "artifact_version": r.artifact_version, "publicado_em": r.publicado_em.isoformat(),
                    "descritor": r.descritor, "conteudo": r.conteudo,
                }
                for r in s.query(ArtefatoPublicadoRow).order_by(ArtefatoPublicadoRow.kind, ArtefatoPublicadoRow.artifact_id)
            ]
