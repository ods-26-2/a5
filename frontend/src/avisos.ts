import type { Alerta } from './types';

/**
 * Som e push dos alertas. O S3 so publica `channels`; quem toca o som e manda o push e o A5
 * (contrato do S3 de 30/10, secao 8). Regras: para em ACK/MUTE/CLOSE e volta quando o
 * `muted_until` passa (o S3 nao tem temporizador: o alerta continua MUTED).
 */
export interface Quem { usuario: string; papel: string }

/** O administrador tem os poderes do supervisor (inclusive encerrar), entao recebe tambem os avisos dele. */
const papeisDe = (papel: string): string[] => (papel === 'administrador' ? ['administrador', 'supervisor'] : [papel]);

export const ehDestinatario = (a: Alerta, q: Quem): boolean =>
  (a.destinatarios ?? []).some((d) => d === `user:${q.usuario}` || papeisDe(q.papel).some((p) => d === `role:${p}`));

/** Alerta que ainda exige atencao: recem-criado, ou silenciado cujo prazo ja passou. */
export function exigeAtencao(a: Alerta, agora: Date): boolean {
  if (a.estado === 'CREATED') return true;
  if (a.estado === 'MUTED') return !!a.silenciado_ate && new Date(a.silenciado_ate).getTime() <= agora.getTime();
  return false;
}

export const devemTocarSom = (alertas: Alerta[], q: Quem, agora = new Date()): Alerta[] =>
  alertas.filter((a) => a.canais?.includes('SOUND') && ehDestinatario(a, q) && exigeAtencao(a, agora));

export const devemNotificar = (alertas: Alerta[], q: Quem, agora = new Date()): Alerta[] =>
  alertas.filter((a) => a.canais?.includes('PUSH') && ehDestinatario(a, q) && exigeAtencao(a, agora));

/** Chave de uma notificacao: o mesmo alerta volta a notificar depois de um silencio que expirou. */
export const chaveDeNotificacao = (a: Alerta): string => `${a.alerta_id}|${a.estado}|${a.silenciado_ate ?? ''}`;

/**
 * Preferencia de som e notificacoes, guardada no navegador por usuario. Comeca ligada (quem precisa
 * reagir nao esta olhando a tela) e so desliga quando o usuario clica em "Desativar".
 */
const chaveAvisos = (usuario: string) => `a5.avisos.${usuario}`;

export function avisosLigados(usuario: string, armazenamento: Pick<Storage, 'getItem'> = localStorage): boolean {
  try { return armazenamento.getItem(chaveAvisos(usuario)) !== 'desligado'; } catch { return true; }
}

export function guardarAvisos(usuario: string, ligado: boolean, armazenamento: Pick<Storage, 'setItem'> = localStorage): void {
  try { armazenamento.setItem(chaveAvisos(usuario), ligado ? 'ligado' : 'desligado'); } catch { /* storage indisponivel */ }
}
