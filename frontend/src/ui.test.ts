import { describe, expect, it } from 'vitest';
import { dataHora, fimDoDia, hora, inicioDoDia, listaDeAliases } from './ui';

describe('inicioDoDia / fimDoDia', () => {
  it('cobrem o dia local inteiro e convertem para ISO UTC', () => {
    expect(inicioDoDia('2026-09-23')).toBe('2026-09-23T03:00:00.000Z'); // 00:00 em Brasilia
    expect(fimDoDia('2026-09-23')).toBe('2026-09-24T02:59:59.999Z'); // 23:59:59.999 em Brasilia
  });
  it('campo vazio nao filtra', () => {
    expect(inicioDoDia('')).toBeUndefined();
    expect(fimDoDia('')).toBeUndefined();
  });
});

describe('listaDeAliases', () => {
  it('separa por vírgula, apara espaços e descarta vazios', () => {
    expect(listaDeAliases(' face  shield, viseira ,, ')).toEqual(['face shield', 'viseira']);
    expect(listaDeAliases('')).toEqual([]);
  });
});

describe('horario de Brasilia', () => {
  it('mostra o horario de Brasilia, qualquer que seja o fuso do computador', () => {
    expect(hora('2026-12-03T21:40:21Z', true)).toBe('18:40:21');
    expect(hora('2026-12-03T21:40:21Z')).toBe('18:40');
    expect(dataHora('2026-12-03T21:40:21Z')).toBe('03/12/2026, 18:40:21');
  });
});
