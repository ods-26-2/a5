/**
 * Cola entre o kit B6 (vendor/b6, intocado) e os modelos do A5.
 * Tudo aqui e funcao pura para ser testavel sem DOM.
 */
import type { AlertPayload, AlertSeverity, AlertStatus } from '../../vendor/b6/b6-alert-console/b6_alert_console';
import type { NavItem } from '../../vendor/b6/b6-app-shell/b6_app_shell';
import type { FrameIntervalMetadata } from '../../vendor/b6/b6-overlay-player/b6_overlay_player';
import type { ZonePayload } from '../../vendor/b6/b6-zone-editor/b6_zone_editor';
import { SEVERIDADE, nomeDaCamera } from '../rotulos';
import type { Alerta, Camera, EPI, Ocorrencia, Ponto, Severidade } from '../types';

export const COR_SEVERIDADE: Record<Severidade, string> = {
  baixa: '#7dd3fc',
  media: '#facc15',
  alta: '#fb923c',
  critica: '#f87171',
};

/** Ocorrencia (S3 + S4) -> linha do tempo do OverlayPlayer. Sem deteccoes, nao ha overlay.
 *  `rotulo` e o texto de cada caixa (padrao: o nome do EPI como veio). */
export function timelineDaOcorrencia(o: Ocorrencia, rotulo: string = o.epi): FrameIntervalMetadata[] {
  if (o.deteccoes.length === 0) return [];
  return [
    {
      startTime: o.evidencia_inicio_seg ?? 0,
      endTime: o.evidencia_fim_seg ?? Number.MAX_SAFE_INTEGER,
      boxes: o.deteccoes.map((d, i) => ({
        id: `${o.alerta_id}-${i}`,
        label: rotulo,
        color: COR_SEVERIDADE[o.severidade] ?? '#f87171',
        x: d.x, y: d.y, width: d.width, height: d.height,
      })),
    },
  ];
}

/** A URL mock do S4 (https://s4.mock.local/...) nao resolve; usa um video de demonstracao. */
export function urlDoVideo(url: string | null, demo: string): { src: string | null; simulado: boolean; referenciaS4?: string } {
  if (!url) return { src: null, simulado: false };
  // Referencia do S4 sem endereco HTTP (o 6c nao define a reproducao): o clipe existe, mas nao ha o que tocar.
  if (url.startsWith('s4://')) return { src: null, simulado: false, referenciaS4: url };
  try {
    if (new URL(url).hostname.endsWith('.mock.local')) return { src: demo, simulado: true };
  } catch { /* URL relativa ou invalida: usa como veio */ }
  return { src: url, simulado: false };
}

/** Saida do ZoneEditor -> poligono unico da politica (uma politica = uma zona). */
export function poligonoUnico(zonas: ZonePayload[]): Ponto[] | null {
  if (zonas.length === 0) return null;
  if (zonas.length > 1) {
    throw new Error(`Há ${zonas.length} áreas no editor e a zona só pode ter uma: apague as outras (botão direito sobre a área) ou use "Limpar desenho".`);
  }
  return zonas[0].points.map(({ x, y }) => ({ x, y }));
}

const norm = (s: string) =>
  s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim().replace(/\s+/g, ' ');

/** Mesma regra do backend (CatalogoEPIService.resolver_epi): id, nome ou alias. */
export function resolverEpi(nome: string, catalogo: EPI[]): string | null {
  const chave = norm(nome);
  const achado = catalogo.find((e) => [e.id, e.nome, ...e.aliases].some((n) => norm(n) === chave));
  return achado?.id ?? null;
}

export function pontosSvg(poligono: Ponto[]): string {
  return poligono.map((p) => `${(p.x * 100).toFixed(2)},${(p.y * 100).toFixed(2)}`).join(' ');
}

/** Camera (P6) -> proporcao do quadro, para o editor ter o mesmo formato da imagem de fundo. */
export function aspectoDaCamera(c: Pick<Camera, 'largura' | 'altura'> | null | undefined): string {
  return c && c.largura > 0 && c.altura > 0 ? `${c.largura} / ${c.altura}` : '16 / 9';
}

/** Texto das opcoes de camera: "Câmera cam0 · 640×480" (+ " · calibrada"). */
export function rotuloDaCamera(c: Camera): string {
  return `${nomeDaCamera(c)}${c.coordenadas_s1 === 'METERS' ? ' · calibrada' : ''}`;
}

/** Contorno do quadro inteiro, usado como previa quando a zona nao tem area desenhada. */
export const QUADRO_INTEIRO: Ponto[] = [
  { x: 0, y: 0 }, { x: 1, y: 0 }, { x: 1, y: 1 }, { x: 0, y: 1 },
];

/**
 * O ZoneEditor do B6 nao tem API publica para fechar a area em desenho, saber quantos pontos
 * ja foram marcados nem carregar uma area salva. O gesto nativo para fechar (botao direito
 * num espaco vazio) e pouco descoberto, e nao ha atalho para quem usa trackpad. Estes helpers
 * usam os campos internos do editor; ficam todos aqui para, se o B6 mudar, so este arquivo
 * precisar de ajuste (e `b6.test.ts` avisa). O ideal e o B6 expor isso: ver docs/contratos.md.
 */
interface EditorInterno {
  currentZone: Ponto[];
  completedZones: Ponto[][];
  isDrawingMode: boolean;
  closeCurrentZone(): void;
  render(): void;
  stopDrawingMode(): void;
}
const interno = (e: unknown) => e as EditorInterno;

export interface EstadoDoDesenho { emDesenho: number; fechadas: number; desenhando: boolean }

export function estadoDoDesenho(editor: unknown): EstadoDoDesenho {
  const e = interno(editor);
  return { emDesenho: e.currentZone.length, fechadas: e.completedZones.length, desenhando: e.isDrawingMode };
}

/** Fecha a area em desenho (minimo 3 pontos) e sai do modo de desenho, para um clique a mais nao comecar outra area. */
export function fecharArea(editor: unknown): { ok: boolean; motivo?: string } {
  const e = interno(editor);
  if (e.currentZone.length === 0) return { ok: e.completedZones.length > 0, motivo: e.completedZones.length ? undefined : 'Marque os pontos da área antes de fechar.' };
  if (e.currentZone.length < 3) return { ok: false, motivo: `Faltam pontos: a área precisa de pelo menos 3 (há ${e.currentZone.length}).` };
  const antes = e.completedZones.length;
  e.closeCurrentZone(); // o editor recusa (com aviso) se as arestas se cruzarem
  if (e.completedZones.length === antes) return { ok: false, motivo: 'As linhas da área se cruzam: ajuste os pontos.' };
  e.stopDrawingMode();
  return { ok: true };
}

/** Coloca uma area ja salva no editor, para ser ajustada (arrastar pontos, inserir vertice) em vez de redesenhada. */
export function carregarArea(editor: unknown, pontos: Ponto[]): void {
  const e = interno(editor);
  e.completedZones = pontos.length >= 3 ? [pontos.map((p) => ({ x: p.x, y: p.y }))] : [];
  e.currentZone = [];
  e.render();
}


// ---- B6.3 AlertConsole -----------------------------------------------------------------

/** O AlertConsole monta o cartao com innerHTML: todo texto vindo de fora (S3, cadastro) e escapado aqui. */
export function escaparHtml(texto: string): string {
  return texto.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]!));
}

/** Severidade do A5 -> faixa de cor do console (vermelho, laranja, azul). */
export const SEVERIDADE_CONSOLE: Record<Severidade, AlertSeverity> = {
  critica: 'CRITICAL', alta: 'CRITICAL', media: 'WARNING', baixa: 'INFO',
};

/** Estado do alerta no S3 -> estado do console (CREATED e o "novo", ACTIVE no B6). */
export function estadoNoConsole(estado: string | undefined): AlertStatus {
  if (estado === 'ACKNOWLEDGED' || estado === 'MUTED' || estado === 'CLOSED') return estado;
  return 'ACTIVE';
}

/**
 * Ocorrencia da supervisao -> cartao do AlertConsole. A mensagem ja vem pronta para leitura
 * ("Alta · Sem Capacete · Área da cam0") e escapada; o codigo de severidade que o console imprime
 * fica escondido no CSS (a cor da faixa e o texto da mensagem ja dizem a gravidade).
 */
export function alertaParaConsole(
  o: Ocorrencia, alerta: Alerta | undefined, nomeEpi: string, nomeZona: string,
): AlertPayload {
  const quando = alerta?.criado_em ? Date.parse(alerta.criado_em) : NaN;
  const mensagem = `${SEVERIDADE[o.severidade] ?? o.severidade} · Sem ${nomeEpi} · ${nomeZona}`;
  return {
    id: o.alerta_id,
    severity: SEVERIDADE_CONSOLE[o.severidade] ?? 'WARNING',
    message: escaparHtml(mensagem),
    timestamp: Number.isNaN(quando) ? Date.now() - (o.em_violacao_ha_segundos ?? 0) * 1000 : quando,
    status: estadoNoConsole(alerta?.estado ?? o.estado),
  };
}

// ---- B6.4 AppShell -----------------------------------------------------------------------

/** Rotas do A5 -> itens do menu lateral do AppShell (o AppShell imprime label e icone com innerHTML:
 *  so textos fixos do A5 entram aqui). */
export function itensDoMenu(rotas: { path: string; titulo: string; icone: string }[], ativa: string): NavItem[] {
  return rotas.map((r) => ({ id: r.path, label: r.titulo, icon: r.icone, isActive: r.path === ativa }));
}
