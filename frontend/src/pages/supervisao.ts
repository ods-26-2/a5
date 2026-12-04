import { AlertConsole } from '../../vendor/b6/b6-alert-console/b6_alert_console';
import { OverlayPlayer } from '../../vendor/b6/b6-overlay-player/b6_overlay_player';
import { alertaParaConsole, resolverEpi, timelineDaOcorrencia, urlDoVideo } from '../adapters/b6';
import { api, ApiError, ehFalhaPassageira } from '../api';
import { avisosLigados, chaveDeNotificacao, devemNotificar, devemTocarSom, guardarAvisos } from '../avisos';
import { SEVERIDADE, nomeDaZona, nomeDoEpi } from '../rotulos';
import { podeDesligar, sessao } from '../session';
import type { Alerta, EPI, Ocorrencia, Politica, Severidade, ZonaCadastro } from '../types';
import { append, dataHora, h, hora, limpar, toast } from '../ui';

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
  let zonas: ZonaCadastro[] = [];
  let selecionada: string | null = null;
  let desligando = false;
  const zonasConhecidas = new Set<string>();
  let seq = 0; // só a busca mais recente atualiza a tela (poll, filtro e ações se cruzam)

  const epi = (codigo: string) => nomeDoEpi(codigo, epis);
  const nomeZona = (id: string) => (id ? nomeDaZona(id, zonas) : 'zona não informada');
  // Alerta sem EPI (ex.: os alertas de teste do S3, que não trazem contexto): mostra o título que o S3 mandou.
  const oQue = (codigo: string, titulo?: string) => (codigo ? `Sem ${epi(codigo)}` : titulo || 'Alerta');

  // Som e notificações (a central de alertas só diz os canais; quem toca é esta tela).
  // A preferência fica guardada no navegador: começa ligada e só desliga no botão "Desativar".
  // O navegador só libera o som depois de um clique ou tecla na página; ao entrar de novo (recarregar,
  // abrir outra aba), o som fica bloqueado até o primeiro clique em qualquer lugar da tela.
  const usuario = sessao().usuario;
  let avisosAtivos = avisosLigados(usuario);
  let audio: AudioContext | null = null;
  let timerSom: ReturnType<typeof setInterval> | null = null;
  let pediuNotificacao = false;
  const jaNotificados = new Set<string>();
  const botaoAvisos = h('button', { class: 'btn', title: 'Liga ou desliga o som e as notificações dos alertas que você deve receber', onclick: () => void alternarAvisos() });
  const avisoSomBloqueado = h('p', { class: 'aviso', hidden: true }, 'O navegador bloqueou o som até você clicar na página. Clique em qualquer lugar da tela para liberar.');

  /** Pede a permissão de notificação uma vez por visita. Precisa rodar dentro de um clique (o Safari exige). */
  function pedirNotificacao(): Promise<unknown> {
    if (pediuNotificacao || !('Notification' in window) || !window.isSecureContext || Notification.permission !== 'default') return Promise.resolve(null);
    pediuNotificacao = true;
    return Notification.requestPermission();
  }

  /** Cria e tenta retomar o áudio. Sem um clique anterior na página, o navegador o deixa suspenso. */
  function ligarAudio(): Promise<void> {
    if (!audio) {
      audio = new AudioContext();
      audio.onstatechange = () => atualizarAvisos();
    }
    return audio.state === 'suspended' ? audio.resume().catch(() => undefined) : Promise.resolve();
  }

  function mostrarBotao() {
    botaoAvisos.textContent = avisosAtivos ? 'Desativar som e notificações' : 'Ativar som e notificações';
  }

  async function alternarAvisos() {
    avisosAtivos = !avisosAtivos;
    guardarAvisos(usuario, avisosAtivos);
    if (avisosAtivos) {
      // O pedido de permissão sai primeiro, ainda dentro do clique: o Safari ignora o pedido feito depois de um await.
      const pedido = pedirNotificacao();
      await ligarAudio();
      await pedido;
      toast(avisoDeNotificacao());
    }
    mostrarBotao();
    atualizarAvisos();
  }

  // Primeiro clique ou tecla em qualquer lugar da página: libera o som e pede a notificação, se estiver ligado.
  const liberarComGesto = () => {
    if (!avisosAtivos) return;
    void pedirNotificacao();
    void ligarAudio().then(atualizarAvisos);
  };
  document.addEventListener('pointerdown', liberarComGesto, true);
  document.addEventListener('keydown', liberarComGesto, true);
  mostrarBotao();
  if (avisosAtivos) void ligarAudio(); // já roda se houve clique antes nesta página (ex.: no login)

  /** Diz ao usuário o que ficou ativo (som sempre; notificação só em HTTPS e com permissão). */
  function avisoDeNotificacao(): string {
    const quem = 'Toca quando chega um alerta para você.';
    if (!window.isSecureContext) return `Som ativado. ${quem} As notificações do navegador só funcionam com o site em HTTPS.`;
    if (!('Notification' in window)) return `Som ativado. ${quem} Este navegador não oferece notificações.`;
    if (Notification.permission === 'granted') return `Som e notificações ativados. ${quem}`;
    if (Notification.permission === 'denied') return `Som ativado. ${quem} As notificações estão bloqueadas nas configurações do navegador para este site.`;
    return `Som ativado. ${quem}`;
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

  /** Roda a cada busca: liga/desliga o bipe e dispara a notificação uma vez por alerta que passou a exigir atenção. */
  function atualizarAvisos() {
    const u = sessao();
    const lista = [...alertas.values()];
    avisoSomBloqueado.hidden = !(avisosAtivos && audio !== null && audio.state !== 'running');
    const tocar = avisosAtivos && devemTocarSom(lista, u).length > 0;
    if (tocar && !timerSom) { bipe(); timerSom = setInterval(bipe, 2000); }
    if (!tocar && timerSom) { clearInterval(timerSom); timerSom = null; }
    if (!avisosAtivos || !('Notification' in window) || Notification.permission !== 'granted') return;
    for (const a of devemNotificar(lista, u)) {
      const chave = chaveDeNotificacao(a);
      if (jaNotificados.has(chave)) continue;
      jaNotificados.add(chave);
      new Notification(`Alerta de EPI · ${SEVERIDADE[a.severidade] ?? a.severidade}`, { body: `${oQue(a.epi, a.titulo)} · ${nomeZona(a.zona_id)}`, tag: a.alerta_id });
    }
  }

  const seletorZona = h('select', { onchange: () => { zona = seletorZona.value; void carregar(); } });
  const hostConsole = h('div', { id: 'alert-console-host' });
  const painel = h('section', { class: 'painel detalhe' });
  const info = h('div', { class: 'detalhe-info' });
  // Uma busca que falhou por rede (Wi-Fi, proxy) não apaga a tela: mantém o que já estava e avisa aqui.
  const avisoConexao = h('p', { class: 'aviso', hidden: true }, 'Sem resposta do servidor do A5 (sem internet ou servidor reiniciando). Mostrando os últimos dados; tentando de novo…');
  let carregouUmaVez = false;

  root.append(
    h('header', { class: 'pagina-topo' },
      h('div', null, h('h1', null, 'Supervisão'), h('p', { class: 'sub' }, 'Pessoas sem o EPI exigido, em tempo quase real, com a gravação do momento.')),
      h('div', { class: 'linha' }, botaoAvisos, h('label', { class: 'campo inline' }, 'Zona', seletorZona)),
    ),
    avisoConexao,
    avisoSomBloqueado,
    h('div', { class: 'duas-colunas supervisao' }, h('aside', { class: 'coluna-console' }, hostConsole), painel),
  );

  // B6.3 AlertConsole: a lista de alertas com filtros e ações. As ações vêm para cá (o console não chama a API).
  const consoleB6 = new AlertConsole({
    containerId: 'alert-console-host',
    onAcknowledge: (id) => void agir('ack', id),
    onMute: (id) => void agir('mute', id),
    onClose: (id) => {
      if (!podeDesligar(sessao().papel)) return toast('Seu perfil não pode encerrar alertas. Peça a um supervisor.', 'erro');
      void selecionar(id, true);
    },
    onFocusTimeline: (id) => void selecionar(id),
    onAcknowledgeAll: () => void reconhecerTodos(),
  });

  function opcoesDeZona() {
    limpar(seletorZona);
    seletorZona.append(h('option', { value: '' }, 'Todas as zonas'));
    for (const z of [...zonasConhecidas].sort((a, b) => nomeZona(a).localeCompare(nomeZona(b)))) {
      seletorZona.append(h('option', { value: z, selected: z === zona }, nomeZona(z)));
    }
  }

  async function carregar() {
    const minha = ++seq;
    try {
      const [oc, al, po, ep, zs] = await Promise.all([
        api.ocorrencias(zona || undefined),
        api.alertas(zona || undefined),
        api.politicasVigentes(),
        epis.length ? Promise.resolve(epis) : api.epis(),
        zonas.length ? Promise.resolve(zonas) : api.zonas(true),
      ]);
      if (minha !== seq) return;
      carregouUmaVez = true;
      avisoConexao.hidden = true;
      ocorrencias = oc.sort(
        (a, b) => PESO[b.severidade] - PESO[a.severidade] || a.alerta_id.localeCompare(b.alerta_id),
      );
      alertas = new Map(al.map((a) => [a.alerta_id, a]));
      politicas = po;
      epis = ep;
      zonas = zs;
      oc.forEach((o) => { if (o.zona_id) zonasConhecidas.add(o.zona_id); });
      po.forEach((p) => zonasConhecidas.add(p.zona.id));
      opcoesDeZona();
      atualizarAvisos();
      consoleB6.loadAlerts(ocorrencias.map((o) =>
        alertaParaConsole(o, alertas.get(o.alerta_id), oQue(o.epi, alertas.get(o.alerta_id)?.titulo), nomeZona(o.zona_id))));
      if (selecionada && !ocorrencias.some((o) => o.alerta_id === selecionada)) selecionada = null;
      // Com o formulário de encerramento aberto, não redesenha o painel (quem digita perderia o foco).
      if (selecionada) { if (!desligando) renderInfo(); }
      else renderVazio();
    } catch (e) {
      if (minha !== seq) return;
      if (carregouUmaVez && ehFalhaPassageira(e)) { avisoConexao.hidden = false; return; }
      limpar(painel);
      painel.append(h('p', { class: 'erro' }, e instanceof Error ? e.message : String(e)));
    }
  }

  function renderVazio() {
    limpar(painel);
    painel.append(h('p', { class: 'vazio centro' },
      ocorrencias.length ? 'Escolha "Ver no Vídeo" em um alerta para ver a gravação e os detalhes.' : 'Nenhuma violação ativa no momento.'));
  }

  async function selecionar(id: string, abrirDesligamento = false) {
    if (selecionada !== id) formAberto = null;
    selecionada = id;
    desligando = abrirDesligamento;
    const o = ocorrencias.find((x) => x.alerta_id === id);
    if (!o) return;
    limpar(painel);

    const host = h('div', { id: 'player-host' });
    const { src, simulado, referenciaS4 } = urlDoVideo(o.evidencia_url, DEMO_VIDEO);
    append(painel, [
      src ? host : h('div', { class: 'sem-video' }, referenciaS4
        ? 'Há uma gravação deste alerta, mas ela ainda não pode ser reproduzida aqui.'
        : 'Este alerta não tem gravação.'),
      simulado && h('p', { class: 'aviso' }, 'Ambiente de desenvolvimento: exibindo um vídeo de demonstração.'),
      info,
    ]);
    if (src) {
      const player = new OverlayPlayer({ containerId: 'player-host', videoUrl: src, autoPlay: false });
      player.loadMetadataTimeline(timelineDaOcorrencia(o, oQue(o.epi, alertas.get(o.alerta_id)?.titulo)));
    }
    renderInfo();
    painel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  function renderInfo() {
    const o = ocorrencias.find((x) => x.alerta_id === selecionada);
    if (!o) return;
    const a = alertas.get(o.alerta_id);
    const politica = politicas.find((p) => p.zona.id === o.zona_id);
    const violado = resolverEpi(o.epi, epis) ?? o.epi;
    const u = sessao();
    const ha = o.em_violacao_ha_segundos;

    limpar(info);
    append(info, [
      h('div', { class: 'linha' }, h('h2', null, oQue(o.epi, a?.titulo)), badge(o.severidade)),
      h('p', { class: 'meta' }, nomeZona(o.zona_id),
        a ? ` · desde ${dataHora(a.criado_em)}` : '',
        ha !== null && ha !== undefined ? ` · há ${duracao(ha)}` : ''),
      h('div', { class: 'chips' },
        a?.reconhecido && h('span', { class: 'chip ok' }, 'reconhecido'),
        a?.silenciado && h('span', { class: 'chip mudo' }, a.silenciado_ate ? `silenciado até ${hora(a.silenciado_ate)}` : 'silenciado'),
        (o.evento_encerrado || a?.evento_encerrado) && h('span', { class: 'chip', title: 'A pessoa voltou a usar o EPI. O alerta continua aberto até alguém encerrá-lo.' }, 'situação normalizada')),

      !o.epi && a?.mensagem && h('p', null, a.mensagem),

      o.zona_id && h('h3', null, 'O que a zona exige'),
      !o.zona_id ? null : politica
        ? h('div', { class: 'chips' },
            ...politica.equipamentos_obrigatorios.map((e) =>
              h('span', { class: `chip${e.epi_id === violado ? ' alerta' : ''}` }, epi(e.epi_id))))
        : h('p', { class: 'meta' }, 'Esta zona ainda não tem política. ', h('a', { href: '#/politicas' }, 'Definir')),

      h('div', { class: 'acoes' },
        h('button', { class: 'btn', disabled: !!a?.reconhecido, onclick: () => void agir('ack', o.alerta_id) }, 'Reconhecer'),
        h('button', { class: 'btn', disabled: !!a?.silenciado, title: 'Silencia por 15 minutos', onclick: () => void agir('mute', o.alerta_id) }, 'Silenciar'),
        h('button', {
          class: 'btn perigo',
          disabled: !podeDesligar(u.papel),
          title: podeDesligar(u.papel) ? '' : 'Seu perfil não pode encerrar alertas.',
          onclick: () => { desligando = !desligando; if (!desligando) formAberto = null; renderInfo(); },
        }, 'Encerrar alerta…'),
      ),
      desligando && formDesligar(o.alerta_id),
    ]);
  }

  // O formulário fica fora do renderInfo(): a busca a cada 10 s redesenha o painel, e o texto não pode se perder.
  let formAberto: { id: string; el: HTMLElement } | null = null;

  function formDesligar(id: string) {
    if (formAberto?.id === id) return formAberto.el;
    const motivo = h('textarea', { rows: 3, required: true, 'aria-required': 'true', placeholder: 'Ex.: pessoa orientada e EPI colocado; falso alarme (reflexo na câmera)' }) as HTMLTextAreaElement;
    const aviso = h('p', { class: 'erro', hidden: true }, 'Escreva o motivo do encerramento (pelo menos 3 letras). Ele fica registrado no histórico.');
    const botao = h('button', { class: 'btn perigo' }, 'Confirmar encerramento') as HTMLButtonElement;
    motivo.oninput = () => { aviso.hidden = true; };
    botao.onclick = async () => {
      if (motivo.value.trim().length < 3) { aviso.hidden = false; motivo.focus(); return; }
      botao.disabled = true; // evita o duplo envio (o segundo voltaria "já encerrado")
      botao.textContent = 'Encerrando…';
      const ok = await agir('off', id, motivo.value.trim());
      if (!ok) { botao.disabled = false; botao.textContent = 'Confirmar encerramento'; }
    };
    const el = h('div', { class: 'form-desligar' },
      h('label', { class: 'campo' }, h('span', null, 'Motivo do encerramento ', h('span', { class: 'obrigatorio', title: 'Obrigatório' }, '*')), motivo), aviso, botao);
    formAberto = { id, el };
    return el;
  }

  async function agir(tipo: 'ack' | 'mute' | 'off', id: string, motivo?: string): Promise<boolean> {
    const u = sessao();
    try {
      if (tipo === 'ack') await api.reconhecer(id, u.usuario);
      else if (tipo === 'mute') await api.silenciar(id, u.usuario);
      else await api.desligar(id, u.usuario, u.papel, motivo);
      toast({ ack: 'Alerta reconhecido.', mute: 'Alerta silenciado por 15 minutos.', off: 'Alerta encerrado.' }[tipo]);
      if (tipo === 'off') { desligando = false; formAberto = null; }
      await carregar();
      return true;
    } catch (e) {
      toast(e instanceof ApiError ? e.message : String(e), 'erro');
      // Recusa do S3 (ex.: já encerrado por outra pessoa): atualiza a lista para mostrar o estado real.
      if (e instanceof ApiError && e.status === 409) { desligando = false; formAberto = null; await carregar(); }
      return false;
    }
  }

  async function reconhecerTodos() {
    const u = sessao();
    const novos = ocorrencias.filter((o) => (alertas.get(o.alerta_id)?.estado ?? o.estado ?? 'CREATED') === 'CREATED');
    if (novos.length === 0) return toast('Não há alertas novos para reconhecer.');
    let ok = 0;
    for (const o of novos) {
      try { await api.reconhecer(o.alerta_id, u.usuario); ok++; } catch { /* segue com os demais */ }
    }
    toast(ok === novos.length ? `${ok} alerta(s) reconhecido(s).` : `${ok} de ${novos.length} reconhecidos; tente de novo os demais.`, ok === novos.length ? 'ok' : 'erro');
    await carregar();
  }

  void carregar();
  const timer = setInterval(() => void carregar(), POLL_MS);
  return () => {
    clearInterval(timer);
    if (timerSom) clearInterval(timerSom);
    document.removeEventListener('pointerdown', liberarComGesto, true);
    document.removeEventListener('keydown', liberarComGesto, true);
    void audio?.close();
  };
}

function badge(sev: Severidade) {
  return h('span', { class: `badge sev-${sev}` }, SEVERIDADE[sev] ?? sev);
}

function duracao(segundos: number): string {
  if (segundos < 60) return `${segundos} s`;
  const min = Math.floor(segundos / 60);
  if (min < 60) return `${min} min`;
  const horas = Math.floor(min / 60);
  if (horas < 24) return `${horas} h ${min % 60} min`;
  const dias = Math.floor(horas / 24);
  return dias === 1 ? '1 dia' : `${dias} dias`;
}
