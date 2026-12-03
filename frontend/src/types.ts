// Espelha os modelos do backend (src/a5/modules/*/models.py e api/*).

export type Severidade = 'baixa' | 'media' | 'alta' | 'critica';
export type Papel = 'operador' | 'supervisor' | 'auditor' | 'administrador';

export interface Ponto { x: number; y: number }
/** Retrato da zona dentro de uma politica; ao criar a politica so o `id` e enviado (o resto vem do cadastro). */
export interface Zona {
  id: string;
  nome?: string | null;
  camera_id?: string | null;
  largura_quadro?: number | null;
  altura_quadro?: number | null;
  poligono?: Ponto[];
  espaco_coordenadas?: 'imagem_normalizada'; // o editor B6 exporta coordenadas normalizadas [0,1]
}

/** Camera do P6 (fontes do Kafka, ou mock em desenvolvimento). Pode ter varias zonas ativas (`zonas_ids`). */
export interface Camera {
  id: string;
  nome: string;
  largura: number;
  altura: number;
  disponivel: boolean;
  zonas_ids?: string[];
  zona_id: string | null;
  fonte: string;
  /** I3 tem homografia desta camera: a zona vai ao S1 em metros (METERS). */
  calibrada?: boolean;
  space_id?: string | null;
  /** Sistema de coordenadas em que a zona desta camera vai ao S1. */
  coordenadas_s1?: 'METERS' | 'PIXELS';
}

/** Rota de alerta do A5 (artefato ROUTING): o S3 aceita uma por tipo de evento. */
export type SeveridadeS3 = 'HIGH' | 'MEDIUM' | 'LOW';
export type CanalAlerta = 'SOUND' | 'SCREEN' | 'PUSH';
export interface RotaAlerta {
  severidade: SeveridadeS3;
  destinatarios: string[];
  canais: CanalAlerta[];
  /** true: evento em duvida (UNCERTAIN) tambem gera alerta, com esta severidade. */
  incluir_duvida: boolean;
  atualizada_em?: string | null;
  atualizada_por?: string | null;
}
export interface RotaSalva extends RotaAlerta { publicado: boolean; erro_publicacao?: string | null }
export type AtualizarRota = Partial<Pick<RotaAlerta, 'severidade' | 'destinatarios' | 'canais' | 'incluir_duvida'>>;

export interface ZonaCadastro {
  id: string;
  nome: string | null;
  descricao: string | null;
  camera_id: string; // uma zona pertence a uma camera, definida na criacao
  /** Vazio = a zona e o quadro inteiro da camera. */
  espaco_coordenadas: string;
  poligono: Ponto[];
  ativa: boolean;
  atualizada_em: string;
}
export interface NovaZona {
  id: string;
  nome?: string | null;
  descricao?: string | null;
  camera_id: string; // tem de existir no P6 e estar livre
  poligono?: Ponto[]; // vazio = quadro inteiro
}
/** Campos ausentes ficam como estao; poligono [] volta para o quadro inteiro. A camera nao muda. */
export interface AtualizarZona {
  nome?: string | null;
  descricao?: string | null;
  poligono?: Ponto[];
  ativa?: boolean;
}

export interface Turno { zona_id?: string; inicio: string; fim: string }

export interface Usuario { id: string; nome: string; papel: Papel; ativo: boolean }
export interface NovoUsuario { id: string; nome: string; papel: Papel; senha?: string }
export interface AtualizarUsuario { nome?: string; papel?: Papel; ativo?: boolean; senha?: string }
export interface SessaoApi { token: string; usuario: Usuario }

export interface EPI { id: string; nome: string; ativo: boolean; aliases: string[] }

/** Artefato que o A5 publicou para outro componente (S1 ZONES, S2 RULES, I9 PPE_CATALOG, S3 ROUTING). */
export interface ArtefatoPublicado {
  artifact_id: string;
  kind: 'ZONES' | 'RULES' | 'PPE_CATALOG' | 'ROUTING';
  destino: 'S1' | 'S2' | 'I9' | 'S3';
  artifact_version: string;
  publicado_em: string;
  descritor: Record<string, unknown>;
  conteudo: unknown;
}

export interface EquipamentoExigido {
  epi_id: string;
  tempo_tolerancia_segundos: number | null; // null = herda o padrao da politica
}

export interface NovaPolitica {
  id?: string | null;
  zona: Zona;
  equipamentos_obrigatorios: EquipamentoExigido[];
  tempo_tolerancia_segundos: number;
}

export interface NovoEPI { id: string; nome: string; aliases: string[] }
export interface AtualizarEPI { nome?: string; aliases?: string[]; ativo?: boolean }

export interface Politica extends NovaPolitica {
  id: string;
  versao: number;
  criada_em: string;
}

export interface Deteccao { label: string; x: number; y: number; width: number; height: number }

export interface Ocorrencia {
  alerta_id: string;
  zona_id: string;
  pessoa_id: string;
  epi: string;
  severidade: Severidade;
  descricao: string;
  evidencia_url: string | null;
  evidencia_inicio_seg: number | null;
  evidencia_fim_seg: number | null;
  em_violacao_ha_segundos: number | null;
  estado?: 'CREATED' | 'ACKNOWLEDGED' | 'MUTED';
  evento_encerrado?: boolean;
  deteccoes: Deteccao[];
}

export interface Alerta {
  alerta_id: string;
  zona_id: string;
  pessoa_id: string;
  epi: string;
  severidade: Severidade;
  criado_em: string;
  reconhecido: boolean;
  silenciado: boolean;
  silenciado_ate?: string | null;
  estado?: 'CREATED' | 'ACKNOWLEDGED' | 'MUTED' | 'CLOSED';
  event_id?: string | null;
  evento_encerrado?: boolean;
  /** user:/group:/role:<id> do ROUTING. Som e push so tocam para quem esta aqui. */
  destinatarios?: string[];
  canais?: CanalAlerta[];
  /** Texto do S3. Usado quando o alerta nao traz EPI (ex.: alertas de teste do S3). */
  titulo?: string;
  mensagem?: string;
}

/** Alerta do historico (vem do S3, em qualquer estado), com quem agiu e a evidencia (S4). */
export interface AlertaHistorico extends Alerta {
  titulo: string;
  mensagem: string;
  estado: 'CREATED' | 'ACKNOWLEDGED' | 'MUTED' | 'CLOSED';
  reconhecido_por: string | null;
  reconhecido_em: string | null;
  encerrado_por: string | null;
  encerrado_em: string | null;
  evidencia_url: string | null;
  motivo_encerramento?: string | null;
}

export type EstadoAlerta = AlertaHistorico['estado'];

export interface FiltroHistorico {
  zona?: string;
  usuario?: string;
  estado?: string;
  severidade?: string;
  desde?: string; // ISO-8601
  ate?: string;
}

export interface Relatorio {
  zona_id: string;
  total: number;
  por_severidade: Record<string, number>;
  por_epi: Record<string, number>;
}

export type Saude = Record<string, string>;
