import { describe, expect, it } from 'vitest';
import { nomeDaCamera, nomeDaZona, nomeDoAtor, nomeDoEpi, nomeDoServico } from './rotulos';

const epis = [{ id: 'capacete', nome: 'Capacete', ativo: true, aliases: ['helmet', 'hard hat'] }];

describe('rotulos', () => {
  it('EPI pelo id ou nome alternativo, sem diferenciar maiusculas e acentos', () => {
    expect(nomeDoEpi('capacete', epis)).toBe('Capacete');
    expect(nomeDoEpi('HELMET', epis)).toBe('Capacete');
    expect(nomeDoEpi('protetor_auricular', epis)).toBe('Protetor auricular');
  });
  it('zona pelo nome cadastrado, ou o codigo', () => {
    expect(nomeDaZona('z1', [{ id: 'z1', nome: 'Linha 1' }])).toBe('Linha 1');
    expect(nomeDaZona('z2', [{ id: 'z2', nome: null }])).toBe('z2');
  });
  it('camera sem nome proprio vira "Câmera <id>"', () => {
    expect(nomeDaCamera({ id: 'cam0', nome: 'cam0', largura: 640, altura: 480 })).toBe('Câmera cam0 · 640×480');
  });
  it('ator e servico em linguagem de usuario', () => {
    expect(nomeDoAtor('user:maria')).toBe('maria');
    expect(nomeDoAtor('role:supervisor')).toBe('Supervisor');
    expect(nomeDoServico('s3')).toBe('Central de alertas');
  });
});
