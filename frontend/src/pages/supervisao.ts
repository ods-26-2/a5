import { OverlayPlayer } from '../../vendor/b6/b6-overlay-player/b6_overlay_player';
import { resolverEpi, timelineDaOcorrencia, urlDoVideo } from '../adapters/b6';
import { api, ApiError } from '../api';
import { chaveDeNotificacao, devemNotificar, devemTocarSom } from '../avisos';
import { podeDesligar, sessao } from '../session';
import type { Alerta, EPI, Ocorrencia, Politica, Severidade } from '../types';
import { append, dataHora, h, limpar, toast } from '../ui';

const DEMO_VIDEO =
  (import.meta.env.VITE_DEMO_VIDEO as string | undefined) ?? 'https://www.w3schools.com/html/mov_bbb.mp4';
const PESO: Record<Severidade, number> = { critica: 4, alta: 3, media: 2, baixa: 1 };
const POLL_MS = 10_000;

export function paginaSupervisao(root: HTMLElement): () => void {
  let zona = '';
  let ocorrencias: Ocorrencia[] = [];
  let alertas = new Map<string, Alerta>();
  let politicas: Politica[] = [];
  let epis: EPI[] = [];
  let selecionada: string | null = null;
  let desligando = false;
  const zonasConhecidas = new Set<string>();
  let seq = 0; // só a busca mais recente atualiza a tela (poll, filtro e ações se cruzam)

  // Som e push (o S3 so publica os canais; quem toca e o A5). Precisam de um clique do usuario para liberar o navegador.
  let avisosAtivos = false;
  let audio: AudioContext | null = null;
  let timerSom: ReturnType<typeof setInterval> | null = null;
  const jaNotificados = new Set<string>();
  const botaoAvisos = h('button', { class: 'btn pequeno', title: 'Liga o som e as notificações dos alertas em que você é destinatário', onclick: () => void alternarAvisos() }, 'Ativar som e notificações');

  async function alternarAvisos() {
    avisosAtivos = !avisosAtivos;
    if (avisosAtivos) {
      audio ??= new AudioContext();
      await audio.resume();
      if ('Notification' in window && Notification.permission === 'default') await Notification.requestPermission();
    }
    botaoAvisos.textContent = avisosAtivos ? 'Desativar som e notificações' : 'Ativar som e notificações';
    atualizarAvisos();
  }

  function bipe() {
    if (!audio) return;
    const osc = audio.createOscillator();
    const ganho = audio.createGain();
    osc.frequency.value = 880;
    ganho.gain.value = 0.15;
    osc.connect(ganho).connect(audio.destination);
    osc.start();
    osc.stop(audio.currentTime + 0.25);
  }

  /** Roda a cada busca: liga/desliga o bipe e dispara push uma vez por alerta que passou a exigir atencao. */
  function atualizarAvisos() {
    const u = sessao();
    const lista = [...alertas.values()];
    const tocar = avisosAtivos && devemTocarSom(lista, u).length > 0;
    if (tocar && !timerSom) { bipe(); timerSom = setInterval(bipe, 2000); }
    if (!tocar && timerSom) { clearInterval(timerSom); timerSom = null; }
    if (!avisosAtivos || !('Notification' in window) || Notification.permission !== 'granted') return;
    for (const a of devemNotificar(lista, u)) {
      const chave = chaveDeNotificacao(a);
      if (jaNotificados.has(chave)) continue;
      jaNotificados.add(chave);
      new Notification(`A5 · ${a.severidade.toUpperCase()}`, { body: `${a.epi} em ${a.zona_id}`, tag: a.alerta_id });
    }
  }

  const seletorZona = h('select', { onchange: () => { zona = seletorZona.value; void carregar(); } });
  const lista = h('div', { class: 'lista', role: 'list' });
  const painel = h('section', { class: 'painel detalhe' });
  const info = h('div', { class: 'detalhe-info' });

  root.append(
    h('header', { class: 'pagina-topo' },
      h('div', null, h('h1', null, 'Supervisão'), h('p', { class: 'sub' }, 'Violações de EPI em tempo quase real, com evidência.')),
      h('div', { class: 'linha' }, botaoAvisos, h('label', { class: 'campo inline' }, 'Zona', seletorZona)),
    ),
    h('div', { class: 'duas-colunas' }, h('aside', { class: 'painel coluna-lista' }, lista), painel),
  );

  function opcoesDeZona() {
    limpar(seletorZona);
    seletorZona.append(h('option', { value: '' }, 'Todas as zonas'));
    for (const z of [...zonasConhecidas].sort()) {
      seletorZona.append(h('option', { value: z, selected: z === zona }, z));
    }
  }

  async function carregar() {
    const minha = ++seq;
    try {
      const [oc, al, po, ep] = await Promise.all([
        api.ocorrencias(zona || undefined),
        api.alertas(zona || undefined),
        api.politicasVigentes(),
        epis.length ? Promise.resolve(epis) : api.epis(),
      ]);
      if (minha !== seq) return;
      ocorrencias = oc.sort(
        (a, b) => PESO[b.severidade] - PESO[a.severidade] || a.alerta_id.localeCompare(b.alerta_id),
      );
      alertas = new Map(al.map((a) => [a.alerta_id, a]));
      politicas = po;
      epis = ep;
      oc.forEach((o) => zonasConhecidas.add(o.zona_id));
      po.forEach((p) => zonasConhecidas.add(p.zona.id));
      opcoesDeZona();
      atualizarAvisos();
      renderLista();
      if (selecionada && !ocorrencias.some((o) => o.alerta_id === selecionada)) selecionada = null;
      if (selecionada) renderInfo();
      else renderVazio();
    } catch (e) {
      limpar(lista);
      lista.append(h('p', { class: 'erro' }, e instanceof Error ? e.message : String(e)));
    }
  }

  function renderLista() {
    limpar(lista);
    if (ocorrencias.length === 0) {
      lista.append(h('p', { class: 'vazio' }, 'Nenhuma violação ativa.'));
      return;
    }
    for (const o of ocorrencias) {
      const a = alertas.get(o.alerta_id);
      lista.append(
        h('button', {
          class: `card-ocorrencia sev-${o.severidade}${o.alerta_id === selecionada ? ' ativo' : ''}`,
          role: 'listitem',
          onclick: () => void selecionar(o.alerta_id),
        },
          h('div', { class: 'linha' }, h('strong', null, o.epi), badge(o.severidade)),
          h('div', { class: 'meta mono' }, `${o.pessoa_id} · ${o.zona_id}`),
          h('div', { class: 'chips' },
            a?.reconhecido && h('span', { class: 'chip ok' }, 'reconhecido'),
            a?.silenciado && h('span', { class: 'chip mudo' }, a.silenciado_ate ? `silenciado até ${new Date(a.silenciado_ate).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}` : 'silenciado'),
            (o.evento_encerrado || a?.evento_encerrado) && h('span', { class: 'chip', title: 'O evento acabou no S2, mas o alerta só fecha com o desligamento.' }, 'condição encerrada'),
          ),
        ),
      );
    }
  }

  function renderVazio() {
    limpar(painel);
    painel.append(h('p', { class: 'vazio centro' }, 'Selecione uma ocorrência para ver a evidência.'));
  }

  async function selecionar(id: string) {
    selecionada = id;
    desligando = false;
    const o = ocorrencias.find((x) => x.alerta_id === id)!;
    renderLista();
    limpar(painel);

    const host = h('div', { id: 'player-host' });
    const { src, simulado, referenciaS4 } = urlDoVideo(o.evidencia_url, DEMO_VIDEO);
    append(painel, [
      src ? host : h('div', { class: 'sem-video' }, referenciaS4
        ? `Clipe registrado pelo S4 (${referenciaS4}). O S4 ainda não divulga um endereço HTTP para reprodução.`
        : 'Sem evidência de mídia para este alerta.'),
      simulado && h('p', { class: 'aviso' }, 'Evidência simulada (S4 em mock): exibindo vídeo de demonstração.'),
      info,
    ]);
    if (src) {
      const player = new OverlayPlayer({ containerId: 'player-host', videoUrl: src, autoPlay: false });
      player.loadMetadataTimeline(timelineDaOcorrencia(o));
    }
    renderInfo();
  }

  function renderInfo() {
    const o = ocorrencias.find((x) => x.alerta_id === selecionada);
    if (!o) return;
    const a = alertas.get(o.alerta_id);
    const politica = politicas.find((p) => p.zona.id === o.zona_id);
    const violado = resolverEpi(o.epi, epis) ?? o.epi;
    const u = sessao();

    limpar(info);
    append(info, [
      h('div', { class: 'linha' }, h('h2', null, o.descricao), badge(o.severidade)),
      h('p', { class: 'meta mono' }, `${o.alerta_id}${a ? ' · ' + dataHora(a.criado_em) : ''}`),

      h('h3', null, 'Política da zona'),
      politica
        ? h('div', null,
            h('p', { class: 'meta' }, `${politica.id} · v${politica.versao} · exige:`),
            h('div', { class: 'chips' },
              ...politica.equipamentos_obrigatorios.map((e) =>
                h('span', { class: `chip${e.epi_id === violado ? ' alerta' : ''}` }, e.epi_id)),
            ))
        : h('p', { class: 'meta' }, 'Esta zona ainda não tem política. ', h('a', { href: '#/politicas' }, 'Definir')),

      h('div', { class: 'acoes' },
        h('button', { class: 'btn', disabled: !!a?.reconhecido, onclick: () => void agir('ack', o.alerta_id) }, 'Reconhecer'),
        h('button', { class: 'btn', disabled: !!a?.silenciado, title: 'Silencia por 15 min (mute_until)', onclick: () => void agir('mute', o.alerta_id) }, 'Silenciar'),
        h('button', {
          class: 'btn perigo',
          disabled: !podeDesligar(u.papel),
          title: podeDesligar(u.papel) ? '' : `O papel "${u.papel}" não pode desligar o alarme.`,
          onclick: () => { desligando = !desligando; renderInfo(); },
        }, 'Desligar alarme…'),
      ),
      desligando && formDesligar(o.alerta_id),
    ]);
  }

  function formDesligar(id: string) {
    const motivo = h('textarea', { rows: 2, placeholder: 'Motivo (fica no histórico de auditoria)' });
    return h('div', { class: 'form-desligar' }, motivo,
      h('button', { class: 'btn perigo', onclick: () => void agir('off', id, motivo.value) }, 'Confirmar desligamento'));
  }

  async function agir(tipo: 'ack' | 'mute' | 'off', id: string, motivo?: string) {
    const u = sessao();
    try {
      if (tipo === 'ack') await api.reconhecer(id, u.usuario);
      else if (tipo === 'mute') await api.silenciar(id, u.usuario);
      else await api.desligar(id, u.usuario, u.papel, motivo);
      toast({ ack: 'Alerta reconhecido.', mute: 'Alerta silenciado.', off: 'Desligamento registrado.' }[tipo]);
      desligando = false;
      await carregar();
    } catch (e) {
      toast(e instanceof ApiError ? e.message : String(e), 'erro');
    }
  }

  void carregar();
  const timer = setInterval(() => void carregar(), POLL_MS);
  return () => {
    clearInterval(timer);
    if (timerSom) clearInterval(timerSom);
    void audio?.close();
  };
}

function badge(sev: Severidade) {
  return h('span', { class: `badge sev-${sev}` }, sev);
}
