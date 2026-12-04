import { describe, expect, it } from 'vitest';
import { avisosLigados, chaveDeNotificacao, devemNotificar, devemTocarSom, ehDestinatario, guardarAvisos } from './avisos';
import type { Alerta } from './types';

const base: Alerta = {
  alerta_id: 'a1', zona_id: 'z', pessoa_id: '', epi: 'luva', severidade: 'alta', criado_em: '2026-10-30T13:00:00Z',
  reconhecido: false, silenciado: false, estado: 'CREATED', destinatarios: ['role:supervisor'], canais: ['SOUND', 'SCREEN', 'PUSH'],
};
const sup = { usuario: 'maria', papel: 'supervisor' };
const agora = new Date('2026-10-30T14:00:00Z');

describe('som e push dos alertas', () => {
  it('toca só para destinatário (papel ou usuário) e só com o canal', () => {
    expect(devemTocarSom([base], sup, agora)).toHaveLength(1);
    expect(devemTocarSom([base], { usuario: 'carlos', papel: 'operador' }, agora)).toHaveLength(0);
    expect(ehDestinatario({ ...base, destinatarios: ['user:carlos'] }, { usuario: 'carlos', papel: 'operador' })).toBe(true);
    // O administrador recebe os avisos do supervisor, mas não os do operador.
    expect(devemTocarSom([{ ...base, destinatarios: ['role:supervisor'] }], { usuario: 'adm', papel: 'administrador' }, agora)).toHaveLength(1);
    expect(devemTocarSom([{ ...base, destinatarios: ['role:operador'] }], { usuario: 'adm', papel: 'administrador' }, agora)).toHaveLength(0);
    expect(devemTocarSom([{ ...base, canais: ['SCREEN'] }], sup, agora)).toHaveLength(0);
    expect(devemNotificar([{ ...base, canais: ['SOUND'] }], sup, agora)).toHaveLength(0);
  });
  it('para em reconhecimento e encerramento', () => {
    expect(devemTocarSom([{ ...base, estado: 'ACKNOWLEDGED' }, { ...base, estado: 'CLOSED' }], sup, agora)).toHaveLength(0);
  });
  it('silenciado fica quieto até o muted_until e volta a tocar depois', () => {
    const mudo = { ...base, estado: 'MUTED' as const, silenciado: true, silenciado_ate: '2026-10-30T14:15:00Z' };
    expect(devemTocarSom([mudo], sup, agora)).toHaveLength(0);
    expect(devemTocarSom([mudo], sup, new Date('2026-10-30T14:16:00Z'))).toHaveLength(1);
  });
  it('a notificação se repete quando o silêncio expira', () => {
    const mudo = { ...base, estado: 'MUTED' as const, silenciado_ate: '2026-10-30T14:15:00Z' };
    expect(chaveDeNotificacao(base)).not.toBe(chaveDeNotificacao(mudo));
  });
});

describe('preferência de som e notificações', () => {
  function memoria() {
    const m = new Map<string, string>();
    return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v) };
  }

  it('começa ligada, só desliga quando o usuário desativa e vale por usuário', () => {
    const s = memoria();
    expect(avisosLigados('ana', s)).toBe(true);
    guardarAvisos('ana', false, s);
    expect(avisosLigados('ana', s)).toBe(false);
    expect(avisosLigados('carlos', s)).toBe(true);
    guardarAvisos('ana', true, s);
    expect(avisosLigados('ana', s)).toBe(true);
  });

  it('sem armazenamento disponível, fica ligada', () => {
    const quebrado = { getItem: () => { throw new Error('bloqueado'); } };
    expect(avisosLigados('ana', quebrado)).toBe(true);
  });
});
