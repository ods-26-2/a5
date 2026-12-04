"""Configuração do A5, lida do ambiente (.env)."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="A5_", extra="ignore")

    env: str = "development"
    log_level: str = "INFO"

    # Banco de dados. SQLite em arquivo por padrao; para Postgres: A5_DATABASE_URL=postgresql+psycopg://...
    database_url: str = "sqlite:///a5.db"

    # Clientes dos componentes vizinhos. Vazio = segue A5_BUS; "kafka" ou "mock" forca um componente.
    # Saida: s1 (ZONES), s2 (RULES), i9 (PPE_CATALOG), s3 (ROUTING e acoes).
    # Entrada: s3 (alertas e historico), s4 (clipes), p6 (cameras e quadro), i3 (calibracao/homografia).
    s1_client: str = ""
    s2_client: str = ""
    i9_client: str = ""
    i3_client: str = ""  # vazio segue A5_BUS: com kafka, calibracoes reais de ods.i3.calibration
    p6_client: str = ""  # vazio segue A5_BUS: com kafka, as cameras vem de ods.session.started / ods.p4.frame
    s3_client: str = ""
    s4_client: str = ""

    # Barramento (B3/B2): "mock" (padrao, tudo em memoria) ou "kafka" (clientes reais de S1, S2, I9, S3 e S4 pelo
    # Kafka da nuvem), mais P6 (cameras) e I3 (calibracao) lidos do Kafka. Ver docs/kafka.md.
    bus: str = "mock"
    kafka_bootstrap: str = "34.66.235.91:9093"  # Kafka da nuvem (GCP), usado pelas camadas 2 a 4; A5_KAFKA_BOOTSTRAP
    kafka_group_id: str = "A5-backend"  # cada componente usa o seu group.id
    kafka_topic_map: str = ""  # JSON {"<schema>": "<topico>"}; vazio = topico igual ao schema (6c: um topico por schema)
    kafka_reply_timeout_s: float = 10.0
    # Schema (= topico) da reply de ods.s4.clip.query. O contrato do b1 diz ods.s4.clip.reply, mas o S4 no ar
    # (27/11/2026) responde em ods.s4.clip.query.reply. Se o S4 alinhar ao contrato: A5_S4_CLIP_REPLY_SCHEMA=ods.s4.clip.reply
    s4_clip_reply_schema: str = "ods.s4.clip.query.reply"
    kafka_envelope_occurred_at: bool = False  # True: envia tambem `occurred_at` (= published_at), como no guia do Kafka
    # Valida cada mensagem com o ods-validator (TRA-2) antes de publicar; fora do contrato nao sai.
    validar_contratos: bool = True
    # Com Kafka: reanuncia na partida a versao vigente de cada artefato (quem subiu depois ou perdeu o anuncio
    # recebe de novo) e, a cada `resincronizar_s` segundos, tenta de novo o que falhou (ex.: S2 fora). 0 desliga.
    reanunciar_na_partida: bool = True
    resincronizar_s: int = 60
    # Com Kafka: repete o anuncio das versoes vigentes a cada N segundos (0 desliga). O broker da nuvem apaga
    # ods.artifact.published em ~1 dia; sem repetir, um I9/S1/S2 que suba depois fica sem o artefato do A5.
    reanunciar_a_cada_s: int = 600
    # Base das URIs dos artefatos publicados (descritor `uri`). Padrao registry://a5 (nao existe registro de B5),
    # que os consumidores NAO conseguem ler. Defina o endereco publico do /registro do A5, ex.:
    # http://136.111.254.249:8095/registro (nginx do front) ou http://<host>:8000/registro (backend direto)
    registry_base_url: str = "registry://a5"
    # Como o front reproduz uma media_uri s4://... (o 6c nao define); vazio = URL de demonstracao
    s4_playback_base: str = ""

    # Cameras fixas do P6 (alem das descobertas no Kafka): "id:Nome:LxA;id2:Nome 2:LxA". Ex.: "cam0:Camera 0:640x480"
    p6_cameras: str = ""
    # Com o P6 pelo Kafka, incluir tambem as cameras de demonstracao do mock (cam-galpao, cam-linha-1...)
    p6_incluir_mock: bool = False
    # Fotos de referencia das cameras, usadas como fundo ao desenhar a zona: <pasta>/<camera_id>.jpg (ou .png/.webp).
    # O 6c nao tem "foto parada" de uma camera; sem foto, o fundo e o desenho de referencia no tamanho da camera.
    quadros_dir: str = "quadros"

    # MUTE exige mute_until (6c): duracao padrao do silenciamento quando o usuario nao informa.
    silencio_padrao_minutos: int = 15

    # Janela de debounce (ms) das regras enviadas ao S2 (RULES). Valor assumido:
    # a decisao e da aplicacao e deve ser calibrada com dados reais.
    debounce_ms: int = 2000

    # Confianca das regras enviadas ao S2 (obrigatorias no 6c). A politica do A5 nao as edita: so a tolerancia.
    # Valores calibrados pelo I9 (02/12/2026): o ABSENT do I9 acerta ~98%, mas a confianca dele nunca passa de 0,62
    # (fica em ~0,43 com o I1 real). 0,30 mantem 99% das violacoes reais; entre 0,30 e 0,40 o evento sai UNCERTAIN
    # (revisao humana), acima de 0,40 sai CONFIRMED. Os 0,70/0,85 do exemplo do 6c nunca disparariam.
    regra_min_confidence: float = 0.30
    regra_uncertain_below: float = 0.40
    # Menor numero de versao da RULES. Uma versao publicada nunca muda: rules-a5-1 (0,70/0,85) ja foi enviada ao
    # S2 no Kafka da nuvem sem resposta, entao o conteudo novo precisa sair como rules-a5-2 (o compose usa 2).
    rules_versao_minima: int = 1

    # Sistema de coordenadas das zonas enviadas ao S1 (ZONES): METERS converte o poligono desenhado
    # pela homografia do I3 (cameras sem calibracao saem em PIXELS); PIXELS nao converte e deixa a
    # projecao para o S1. Ver docs/contratos.md.
    zonas_coordenadas: str = "METERS"

    # Histerese de entrada/saida das zonas enviadas ao S1 (ZONES, em ms). Valores assumidos.
    zona_histerese_entrada_ms: int = 500
    zona_histerese_saida_ms: int = 1500
    # Classes do I2 que ocupam as zonas (ZONES `classes`), separadas por virgula. Nome exato que o I2 publica
    # (em 02/12: "pessoa"). Vazio = todas as classes.
    zona_classes: str = "pessoa"

    # RF9: com True, as rotas de acao exigem login (token Bearer). Com False, ainda
    # aceitam chamadas sem token (usuario/papel no corpo), como antes.
    exigir_login: bool = False
    # Senha do administrador criado na partida. Em development, vazio = "admin123";
    # fora dele, vazio = nenhum usuario e criado.
    admin_senha: str = ""


settings = Settings()
