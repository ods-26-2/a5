import { api } from '../api';
import { podeConfigurar, sessao } from '../session';
import { CANAL, PAPEL, SEVERIDADE_ROTA } from '../rotulos';
import type { CanalAlerta, Papel, RotaAlerta, SeveridadeS3 } from '../types';
import { dataHora, h, limpar, toast } from '../ui';

const SEVERIDADES: SeveridadeS3[] = ['HIGH', 'MEDIUM', 'LOW'];
const CANAIS: CanalAlerta[] = ['SOUND', 'SCREEN', 'PUSH'];
const PAPEIS: Papel[] = ['supervisor', 'operador', 'administrador', 'auditor'];

export function paginaSeveridade(root: HTMLElement): () => void {
  const editavel = podeConfigurar(sessao().papel);
  const area = h('div', { class: 'lista' });

  root.append(
    h('header', { class: 'pagina-topo' },
      h('div', null, h('h1', null, 'Configuração dos alertas'),
        h('p', { class: 'sub' }, 'Defina a gravidade dos alertas de falta de EPI, quem recebe e por onde é avisado. Vale para todos os alertas novos.'))),
    area);

  function cartao(r: RotaAlerta) {
    const sev = h('select', { disabled: !editavel }, ...SEVERIDADES.map((s) =>
      h('option', { value: s, selected: s === r.severidade }, SEVERIDADE_ROTA[s]))) as HTMLSelectElement;
    const papeis = PAPEIS.map((p) => {
      const cb = h('input', { type: 'checkbox', value: `role:${p}`, checked: r.destinatarios.includes(`role:${p}`), disabled: !editavel }) as HTMLInputElement;
      return { cb, el: h('label', { class: 'chip' }, cb, ` ${PAPEL[p]}`) };
    });
    const canais = CANAIS.map((c) => {
      const cb = h('input', { type: 'checkbox', value: c, checked: r.canais.includes(c), disabled: !editavel }) as HTMLInputElement;
      return { cb, el: h('label', { class: 'chip' }, cb, ` ${CANAL[c]}`) };
    });
    const duvida = h('input', { type: 'checkbox', checked: r.incluir_duvida, disabled: !editavel }) as HTMLInputElement;
    const salvar = h('button', { class: 'btn primario', onclick: async () => {
      const destinatarios = papeis.filter((p) => p.cb.checked).map((p) => p.cb.value);
      const cs = canais.filter((c) => c.cb.checked).map((c) => c.cb.value as CanalAlerta);
      if (destinatarios.length === 0) return toast('Escolha ao menos um destinatário.', 'erro');
      if (cs.length === 0) return toast('Escolha ao menos um canal.', 'erro');
      try {
        const salva = await api.atualizarRota({ severidade: sev.value as SeveridadeS3, destinatarios, canais: cs, incluir_duvida: duvida.checked });
        toast(salva.publicado ? 'Configuração salva. Vale para os próximos alertas.' : 'Configuração salva, mas a central de alertas ainda não confirmou o recebimento. O sistema tenta de novo sozinho.', salva.publicado ? 'ok' : 'erro');
        await carregar();
      } catch (e) { toast(e instanceof Error ? e.message : String(e), 'erro'); }
    } }, 'Salvar');
    return h('section', { class: 'painel' },
      h('div', { class: 'linha' }, h('h2', null, 'Pessoa sem EPI obrigatório'),
        r.atualizada_em && h('span', { class: 'meta' }, `atualizada em ${dataHora(r.atualizada_em)}${r.atualizada_por ? ' por ' + r.atualizada_por.replace(/^user:/, '') : ''}`)),
      h('div', { class: 'grade-campos' },
        h('label', { class: 'campo' }, 'Gravidade', sev),
        h('div', { class: 'campo' }, 'Quem recebe', h('div', { class: 'chips' }, ...papeis.map((p) => p.el))),
        h('div', { class: 'campo' }, 'Como avisar', h('div', { class: 'chips' }, ...canais.map((c) => c.el))),
        h('label', { class: 'campo' }, 'Casos incertos',
          h('span', { class: 'chip' }, duvida, ' também geram alerta'))),
      h('p', { class: 'meta' }, 'Casos incertos são aqueles em que a câmera não tem certeza de que o EPI está faltando. Desmarcado, só as violações confirmadas viram alerta. O som e a notificação tocam na tela de Supervisão, só para quem recebe o alerta.'),
      editavel ? salvar : h('p', { class: 'meta' }, 'Somente supervisores e administradores alteram esta configuração.'));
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
