import type { Papel } from './types';
import { ehAdministrador, podeConfigurar, podeVerRelatorios } from './session';

export interface RotaInfo { titulo: string; icone: string; visivel: (p: Papel) => boolean }

/** Quais telas cada papel enxerga no menu (o backend continua sendo quem autoriza). */
export const ROTAS: Record<string, RotaInfo> = {
  '/supervisao': { titulo: 'Supervisão', icone: '🚨', visivel: () => true },
  '/zonas': { titulo: 'Zonas', icone: '📍', visivel: () => true },
  '/politicas': { titulo: 'Políticas', icone: '📋', visivel: () => true },
  '/severidade': { titulo: 'Alertas', icone: '🔔', visivel: () => true },
  '/epis': { titulo: 'Equipamentos', icone: '🦺', visivel: () => true },
  '/historico': { titulo: 'Histórico', icone: '🕘', visivel: podeVerRelatorios },
  '/usuarios': { titulo: 'Usuários', icone: '👥', visivel: ehAdministrador },
};

export const rotasVisiveis = (papel: Papel): string[] =>
  Object.entries(ROTAS).filter(([, r]) => r.visivel(papel)).map(([path]) => path);

/** Rota pedida -> rota que o papel pode abrir (cai na Supervisão se nao puder). */
export function rotaPermitida(path: string, papel: Papel): string {
  return ROTAS[path] && ROTAS[path].visivel(papel) ? path : '/supervisao';
}

export { podeConfigurar };
