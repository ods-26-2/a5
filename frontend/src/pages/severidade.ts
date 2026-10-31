import { api } from '../api';
import { podeConfigurar, sessao } from '../session';
import type { CanalAlerta, RotaAlerta, SeveridadeS3 } from '../types';
import { dataHora, h, limpar, toast } from '../ui';

const SEVERIDADES: SeveridadeS3[] = ['HIGH', 'MEDIUM', 'LOW'];
const ROTULO_SEV: Record<SeveridadeS3, string> = { HIGH: 'Alta', MEDIUM: 'Média', LOW: 'Baixa' };
const CANAIS: CanalAlerta[] = ['SOUND', 'SCREEN', 'PUSH'];
const ROTULO_CANAL: Record<CanalAlerta, string> = { SOUND: 'Som', SCREEN: 'Tela', PUSH: 'Push' };
const PAPEIS = ['supervisor', 'operador', 'administrador', 'auditor'];

export function paginaSeveridade(root: HTMLElement): () => void {
  const editavel = podeConfigurar(sessao().papel);
  const area = h('div', { class: 'lista' });

  root.append(
    h('header', { class: 'pagina-topo' },
      h('div', null, h('h1', null, 'Severidade'),
        h('p', { class: 'sub' }, 'O A5 define a severidade, os destinatários e os canais dos alertas de EPI e publica isso ao S3 (ROUTING). O S3 aceita uma rota por tipo de evento e calcula cada alerta aplicando essa regra ao evento consolidado do S2.'))),
    area);

  function cartao(r: RotaAlerta) {
    const sev = h('select', { disabled: !editavel }, ...SEVERIDADES.map((s) =>
      h('option', { value: s, selected: s === r.severidade }, ROTULO_SEV[s]))) as HTMLSelectElement;
    const papeis = PAPEIS.map((p) => {
      const cb = h('input', { type: 'checkbox', value: `role:${p}`, checked: r.destinatarios.includes(`role:${p}`), disabled: !editavel }) as HTMLInputElement;
      return { cb, el: h('label', { class: 'chip' }, cb, ` ${p}`) };
    });
    const canais = CANAIS.map((c) => {
      const cb = h('input', { type: 'checkbox', value: c, checked: r.canais.includes(c), disabled: !editavel }) as HTMLInputElement;
      return { cb, el: h('label', { class: 'chip' }, cb, ` ${ROTULO_CANAL[c]}`) };
    });
    const duvida = h('input', { type: 'checkbox', checked: r.incluir_duvida, disabled: !editavel }) as HTMLInputElement;
    const salvar = h('button', { class: 'btn primario', onclick: async () => {
      const destinatarios = papeis.filter((p) => p.cb.checked).map((p) => p.cb.value);
      const cs = canais.filter((c) => c.cb.checked).map((c) => c.cb.value as CanalAlerta);
      if (destinatarios.length === 0) return toast('Escolha ao menos um destinatário.', 'erro');
      if (cs.length === 0) return toast('Escolha ao menos um canal.', 'erro');
      try {
        const salva = await api.atualizarRota({ severidade: sev.value as SeveridadeS3, destinatarios, canais: cs, incluir_duvida: duvida.checked });
        toast(salva.publicado ? 'Rota salva e enviada ao S3.' : `Rota salva, mas o S3 não recebeu: ${salva.erro_publicacao ?? 'erro'}`, salva.publicado ? 'ok' : 'erro');
        await carregar();
      } catch (e) { toast(e instanceof Error ? e.message : String(e), 'erro'); }
    } }, 'Salvar e enviar ao S3');
    return h('section', { class: 'painel' },
      h('div', { class: 'linha' }, h('h2', null, 'Violação de EPI (PPE_NON_COMPLIANT)'),
        r.atualizada_em && h('span', { class: 'meta' }, `atualizada em ${dataHora(r.atualizada_em)}${r.atualizada_por ? ' por ' + r.atualizada_por : ''}`)),
      h('div', { class: 'grade-campos' },
        h('label', { class: 'campo' }, 'Severidade', sev),
        h('div', { class: 'campo' }, 'Destinatários', h('div', { class: 'chips' }, ...papeis.map((p) => p.el))),
        h('div', { class: 'campo' }, 'Canais', h('div', { class: 'chips' }, ...canais.map((c) => c.el))),
        h('label', { class: 'campo' }, 'Evento em dúvida',
          h('span', { class: 'chip' }, duvida, ' também gera alerta (com esta mesma severidade)'))),
      h('p', { class: 'meta' }, 'Desmarcado, só violação confirmada pelo S2 vira alerta (min_status CONFIRMED). O som e o push são tocados pelo A5 (Supervisão), só para quem é destinatário.'),
      editavel ? salvar : h('p', { class: 'meta' }, 'Somente supervisor e administrador alteram.'));
  }

  async function carregar() {
    try {
      const rota = await api.rotaAlerta();
      limpar(area);
      area.append(cartao(rota));
    } catch (e) {
      limpar(area);
      area.append(h('p', { class: 'erro' }, e instanceof Error ? e.message : String(e)));
    }
  }
  void carregar();
  return () => {};
}
