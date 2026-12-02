import { describe, expect, it } from 'vitest';
import { QUADRO_INTEIRO, alertaParaConsole, aspectoDaCamera, escaparHtml, itensDoMenu, carregarArea, estadoDoDesenho, fecharArea, pontosSvg, poligonoUnico, resolverEpi, rotuloDaCamera, timelineDaOcorrencia, urlDoVideo } from './b6';
import type { EPI, Ocorrencia } from '../types';

const oc = (extra: Partial<Ocorrencia> = {}): Ocorrencia => ({
  alerta_id: 'a1', zona_id: 'z', pessoa_id: 'p1', epi: 'capacete', severidade: 'alta', descricao: '',
  evidencia_url: null, evidencia_inicio_seg: 1, evidencia_fim_seg: 6, em_violacao_ha_segundos: 30,
  deteccoes: [{ label: 'pessoa', x: 0.1, y: 0.2, width: 0.3, height: 0.4 }], ...extra,
});

describe('timelineDaOcorrencia', () => {
  it('converte deteccoes em um intervalo com caixas normalizadas', () => {
    const [t] = timelineDaOcorrencia(oc());
    expect(t.startTime).toBe(1);
    expect(t.endTime).toBe(6);
    expect(t.boxes).toHaveLength(1);
    expect(t.boxes[0]).toMatchObject({ x: 0.1, y: 0.2, width: 0.3, height: 0.4, label: 'capacete' });
    expect(timelineDaOcorrencia(oc(), 'Capacete')[0].boxes[0].label).toBe('Capacete');
  });
  it('sem deteccoes nao ha overlay', () => {
    expect(timelineDaOcorrencia(oc({ deteccoes: [] }))).toEqual([]);
  });
  it('sem fim definido o intervalo vai ate o fim do video', () => {
    expect(timelineDaOcorrencia(oc({ evidencia_inicio_seg: null, evidencia_fim_seg: null }))[0])
      .toMatchObject({ startTime: 0, endTime: Number.MAX_SAFE_INTEGER });
  });
});

describe('urlDoVideo', () => {
  it('troca a URL mock do S4 pelo video de demonstracao', () => {
    expect(urlDoVideo('https://s4.mock.local/e/1.mp4', 'demo.mp4')).toEqual({ src: 'demo.mp4', simulado: true });
  });
  it('mantem URLs reais e trata ausencia', () => {
    expect(urlDoVideo('https://s4.real.com/e/1.mp4', 'demo.mp4')).toEqual({ src: 'https://s4.real.com/e/1.mp4', simulado: false });
    expect(urlDoVideo(null, 'demo.mp4')).toEqual({ src: null, simulado: false });
  });
  it('referencia s4:// (S4 real sem endereco HTTP) nao vira video de demonstracao', () => {
    expect(urlDoVideo('s4://clips/c.mp4', 'demo.mp4')).toEqual({ src: null, simulado: false, referenciaS4: 's4://clips/c.mp4' });
  });
});

describe('poligonoUnico', () => {
  const zona = { zone_id: 'z', name: 'n', type: 't', points: [{ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 1, y: 1 }] };
  it('sem desenho devolve null', () => expect(poligonoUnico([])).toBeNull());
  it('uma zona devolve os pontos', () => expect(poligonoUnico([zona])).toEqual(zona.points));
  it('mais de uma zona e erro', () => expect(() => poligonoUnico([zona, zona])).toThrow(/só pode ter uma/));
});

describe('resolverEpi', () => {
  const catalogo: EPI[] = [
    { id: 'capacete', nome: 'Capacete', ativo: true, aliases: ['helmet'] },
    { id: 'oculos', nome: 'Óculos de proteção', ativo: true, aliases: [] },
  ];
  it('resolve id, alias, nome e ignora caixa/acento', () => {
    expect(resolverEpi('HELMET', catalogo)).toBe('capacete');
    expect(resolverEpi('oculos de protecao', catalogo)).toBe('oculos');
    expect(resolverEpi('foguete', catalogo)).toBeNull();
  });
});

describe('pontosSvg', () => {
  it('converte [0,1] em viewBox 0-100', () => {
    expect(pontosSvg([{ x: 0.5, y: 0.25 }])).toBe('50.00,25.00');
  });
});

describe('camera do P6', () => {
  const cam = { id: 'cam-galpao', nome: 'Galpão principal', largura: 1920, altura: 1080, disponivel: true, zona_id: null, fonte: 'p6-mock' };
  it('usa a proporcao do quadro no editor', () => {
    expect(aspectoDaCamera(cam)).toBe('1920 / 1080');
    expect(aspectoDaCamera({ largura: 1280, altura: 720 })).toBe('1280 / 720');
    expect(aspectoDaCamera(null)).toBe('16 / 9');
    expect(aspectoDaCamera({ largura: 0, altura: 0 })).toBe('16 / 9');
  });
  it('rotula a opcao com o nome e a resolucao, sem o codigo', () => {
    expect(rotuloDaCamera(cam)).toBe('Galpão principal · 1920×1080');
    expect(rotuloDaCamera({ ...cam, nome: 'cam0', id: 'cam0', largura: 640, altura: 480, coordenadas_s1: 'METERS' }))
      .toBe('Câmera cam0 · 640×480 · calibrada');
  });
  it('quadro inteiro e o retangulo unitario', () => {
    expect(QUADRO_INTEIRO).toHaveLength(4);
    expect(pontosSvg(QUADRO_INTEIRO)).toBe('0.00,0.00 100.00,0.00 100.00,100.00 0.00,100.00');
  });
});

describe('helpers do editor de zonas (campos internos do B6)', () => {
  const quadrado = [{ x: 0.1, y: 0.1 }, { x: 0.5, y: 0.1 }, { x: 0.5, y: 0.5 }, { x: 0.1, y: 0.5 }];
  const falso = (emDesenho: typeof quadrado, validar = true) => {
    const e = {
      currentZone: emDesenho.slice(), completedZones: [] as typeof quadrado[], isDrawingMode: true, render() {},
      closeCurrentZone() { if (validar) { this.completedZones.push(this.currentZone.slice()); this.currentZone = []; } },
      stopDrawingMode() { this.isDrawingMode = false; this.currentZone = []; },
    };
    return e;
  };

  it('fecha a area em desenho e sai do modo de desenho', () => {
    const e = falso(quadrado);
    expect(fecharArea(e)).toEqual({ ok: true });
    expect(estadoDoDesenho(e)).toEqual({ emDesenho: 0, fechadas: 1, desenhando: false });
  });
  it('com menos de 3 pontos explica o que falta', () => {
    const e = falso(quadrado.slice(0, 2));
    const r = fecharArea(e);
    expect(r.ok).toBe(false);
    expect(r.motivo).toMatch(/3.*há 2/);
    expect(estadoDoDesenho(e).emDesenho).toBe(2);
  });
  it('area cruzada e recusada pelo editor e nao sai do modo de desenho', () => {
    const e = falso(quadrado, false);
    expect(fecharArea(e).ok).toBe(false);
    expect(estadoDoDesenho(e).desenhando).toBe(true);
  });
  it('sem pontos em desenho, ok so se ja ha uma area fechada', () => {
    const e = falso([]);
    expect(fecharArea(e).ok).toBe(false);
    e.completedZones.push(quadrado);
    expect(fecharArea(e).ok).toBe(true);
  });
  it('carrega uma area salva no editor (copia) e ignora area invalida', () => {
    const e = falso([]);
    carregarArea(e, quadrado);
    expect(e.completedZones).toEqual([quadrado]);
    expect(e.completedZones[0]).not.toBe(quadrado);
    carregarArea(e, quadrado.slice(0, 2));
    expect(e.completedZones).toEqual([]);
  });
});


describe('AlertConsole (B6.3)', () => {
  it('monta a mensagem legivel, com cor e estado do console', () => {
    const p = alertaParaConsole(oc({ estado: 'ACKNOWLEDGED' }), undefined, 'Sem Capacete', 'Área da cam0');
    expect(p).toMatchObject({ id: 'a1', severity: 'CRITICAL', status: 'ACKNOWLEDGED', message: 'Alta · Sem Capacete · Área da cam0' });
    expect(alertaParaConsole(oc({ severidade: 'media' }), undefined, 'x', 'z').severity).toBe('WARNING');
    expect(alertaParaConsole(oc({ severidade: 'baixa' }), undefined, 'x', 'z').status).toBe('ACTIVE');
  });
  it('usa a hora de criacao do alerta quando existe', () => {
    const alerta = { criado_em: '2026-11-28T10:00:00Z', estado: 'MUTED' } as never;
    const p = alertaParaConsole(oc(), alerta, 'x', 'z');
    expect(p.timestamp).toBe(Date.parse('2026-11-28T10:00:00Z'));
    expect(p.status).toBe('MUTED');
  });
  it('escapa o texto (o console usa innerHTML)', () => {
    expect(escaparHtml('<img src=x onerror=alert(1)> & "a"')).toBe('&lt;img src=x onerror=alert(1)&gt; &amp; &quot;a&quot;');
    expect(alertaParaConsole(oc(), undefined, '<b>', 'z').message).toContain('&lt;b&gt;');
  });
});

describe('AppShell (B6.4)', () => {
  it('marca a rota ativa', () => {
    const itens = itensDoMenu([{ path: '/a', titulo: 'A', icone: '1' }, { path: '/b', titulo: 'B', icone: '2' }], '/b');
    expect(itens).toEqual([{ id: '/a', label: 'A', icon: '1', isActive: false }, { id: '/b', label: 'B', icon: '2', isActive: true }]);
  });
});
