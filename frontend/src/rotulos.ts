import type { Camera, CanalAlerta, EPI, EstadoAlerta, Papel, Severidade, SeveridadeS3, ZonaCadastro } from './types';

/**
 * Nomes que aparecem na tela. Os codigos (ids, enums do contrato, siglas dos componentes) continuam
 * na API e nos dados; aqui eles viram o texto que o usuario le.
 */

export const PAPEL: Record<Papel, string> = {
  operador: 'Operador',
  supervisor: 'Supervisor',
  auditor: 'Auditor',
  administrador: 'Administrador',
};

export const SEVERIDADE: Record<Severidade, string> = { critica: 'Crítica', alta: 'Alta', media: 'Média', baixa: 'Baixa' };
export const SEVERIDADE_ROTA: Record<SeveridadeS3, string> = { HIGH: 'Alta', MEDIUM: 'Média', LOW: 'Baixa' };
export const CANAL: Record<CanalAlerta, string> = { SOUND: 'Som', SCREEN: 'Tela', PUSH: 'Notificação' };
export const ESTADO: Record<EstadoAlerta, string> = {
  CREATED: 'Novo',
  ACKNOWLEDGED: 'Reconhecido',
  MUTED: 'Silenciado',
  CLOSED: 'Encerrado',
};

/** Nome do EPI pelo catalogo (aceita o id ou um nome alternativo); sem correspondencia, o proprio texto. */
export function nomeDoEpi(codigo: string, epis: EPI[]): string {
  const alvo = normalizar(codigo);
  const e = epis.find((x) => normalizar(x.id) === alvo || x.aliases.some((a) => normalizar(a) === alvo));
  return e?.nome ?? capitalizar(codigo.replace(/_/g, ' '));
}

/** Nome da zona pelo cadastro; sem nome, o codigo. */
export function nomeDaZona(id: string, zonas: Pick<ZonaCadastro, 'id' | 'nome'>[]): string {
  return zonas.find((z) => z.id === id)?.nome || id;
}

/** "Câmera cam0 · 640×480" (o nome que o P6 anuncia e a resolucao). */
export function nomeDaCamera(c: Pick<Camera, 'id' | 'nome' | 'largura' | 'altura'>): string {
  const nome = c.nome && c.nome !== c.id ? c.nome : `Câmera ${c.id}`;
  return `${nome} · ${c.largura}×${c.altura}`;
}

/** "user:maria" / "role:supervisor" -> "maria" / "Supervisor". */
export function nomeDoAtor(ref: string): string {
  const [tipo, id] = ref.includes(':') ? ref.split(/:(.*)/s) : ['user', ref];
  if (tipo === 'role' && id in PAPEL) return PAPEL[id as Papel];
  return id;
}

/** Servicos do indicador de saude, em linguagem de usuario. */
const SERVICO: Record<string, string> = {
  a5: 'Aplicação',
  banco: 'Banco de dados',
  barramento: 'Comunicação entre sistemas',
  s1: 'Contagem por zona',
  s2: 'Regras de violação',
  s3: 'Central de alertas',
  s4: 'Gravação de evidências',
  i3: 'Calibração das câmeras',
  i9: 'Detecção de EPI',
  p6: 'Câmeras',
};
export const nomeDoServico = (chave: string): string => SERVICO[chave] ?? chave;

/** Sistema de destino de um envio, para o bloco "Detalhes técnicos". */
export const DESTINO: Record<string, string> = {
  S1: 'Zonas e contagem (S1)',
  S2: 'Regras de violação (S2)',
  I9: 'Detecção de EPI (I9)',
  S3: 'Central de alertas (S3)',
};

function normalizar(s: string): string {
  return s.normalize('NFD').replace(/[̀-ͯ]/g, '').trim().toLowerCase().replace(/[\s_-]+/g, ' ');
}

function capitalizar(s: string): string {
  return s ? s[0].toUpperCase() + s.slice(1) : s;
}
