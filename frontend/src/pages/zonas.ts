import { ZoneEditor } from '../../vendor/b6/b6-zone-editor/b6_zone_editor';
import { QUADRO_INTEIRO, aspectoDaCamera, carregarArea, estadoDoDesenho, fecharArea, pontosSvg, poligonoUnico, rotuloDaCamera } from '../adapters/b6';
import { api } from '../api';
import { podeConfigurar, sessao } from '../session';
import type { Camera, Politica, Ponto, Turno, ZonaCadastro } from '../types';
import { nomeDoEpi } from '../rotulos';
import { append, dataHora, h, limpar, toast } from '../ui';

const SLUG = /^[A-Za-z0-9_.-]+$/;
const texto = (v: string): string | null => v.trim() || null;

export function paginaZonas(root: HTMLElement): () => void {
  const editavel = podeConfigurar(sessao().papel);
  let zonas: ZonaCadastro[] = [];
  let politicas: Politica[] = [];
  let cameras: Camera[] = [];
  let aberta: string | null = null; // null = nova zona
  let mostrarInativas = false;
  let seqAbrir = 0;
  let epis: { id: string; nome: string; ativo: boolean; aliases: string[] }[] = [];

  const lista = h('div', { class: 'lista' });
  const detalhe = h('section', { class: 'painel editor-politica' });

  root.append(
    h('header', { class: 'pagina-topo' },
      h('div', null, h('h1', null, 'Zonas'),
        h('p', { class: 'sub' }, 'Onde o monitoramento vale: cada zona é uma área vista por uma câmera, com os horários em que é vigiada. O que cada zona exige fica em Políticas.'))),
    h('div', { class: 'duas-colunas zonas' },
      h('aside', { class: 'painel coluna-lista' },
        editavel && h('button', { class: 'btn primario cheio', onclick: () => void abrir(null) }, '+ Nova zona'),
        h('label', { class: 'campo inline' },
          h('input', { type: 'checkbox', onchange: (e: Event) => { mostrarInativas = (e.target as HTMLInputElement).checked; void carregar(aberta); } }),
          'Mostrar zonas desativadas'),
        lista),
      detalhe),
  );

  async function carregar(abrirId?: string | null) {
    try {
      [zonas, politicas, cameras, epis] = await Promise.all([api.zonas(mostrarInativas), api.politicasVigentes(), api.cameras(), api.epis()]);
      renderLista();
      await abrir(abrirId !== undefined ? abrirId : (zonas[0]?.id ?? null));
    } catch (e) {
      lista.append(h('p', { class: 'erro' }, e instanceof Error ? e.message : String(e)));
    }
  }

  function renderLista() {
    limpar(lista);
    if (zonas.length === 0) lista.append(h('p', { class: 'vazio' }, 'Nenhuma zona cadastrada.'));
    for (const z of zonas) {
      const pol = politicas.find((p) => p.zona.id === z.id);
      lista.append(
        h('button', { class: `card-ocorrencia${z.id === aberta ? ' ativo' : ''}`, onclick: () => void abrir(z.id) },
          h('strong', null, z.nome || z.id),
          h('div', { class: 'chips' },
            h('span', { class: `chip${pol ? ' ok' : ''}` }, pol ? 'com política' : 'sem política'),
            !z.ativa && h('span', { class: 'chip mudo' }, 'desativada'),
            h('span', { class: 'chip' }, z.poligono.length >= 3 ? 'área desenhada' : 'imagem inteira'),
            h('span', { class: 'chip' }, `câmera ${z.camera_id}`))));
    }
  }

  async function abrir(id: string | null) {
    const minha = ++seqAbrir;
    aberta = id;
    renderLista();
    let turnos: Turno[] = [];
    let ativo: boolean | null = null;
    if (id) {
      try {
        [turnos, ativo] = await Promise.all([api.turnos(id), api.monitoramentoAtivo(id).then((r) => r.ativo)]);
      } catch (e) { toast(e instanceof Error ? e.message : String(e), 'erro'); }
    }
    if (minha !== seqAbrir) return;
    montar(zonas.find((z) => z.id === id) ?? null, turnos, ativo);
  }

  function montar(zona: ZonaCadastro | null, turnosIniciais: Turno[], ativoAgora: boolean | null) {
    limpar(detalhe);
    const pol = zona ? politicas.find((p) => p.zona.id === zona.id) : undefined;

    const campoId = h('input', { type: 'text', value: zona?.id ?? '', placeholder: 'ex.: producao-1', disabled: !!zona, title: 'Identificação curta e fixa da zona (letras, números, "-" ou "_")' });
    const campoNome = h('input', { type: 'text', value: zona?.nome ?? '', placeholder: 'ex.: Produção 1', disabled: !editavel });
    const campoDesc = h('input', { type: 'text', value: zona?.descricao ?? '', placeholder: 'ex.: Linha de montagem, bloco A', disabled: !editavel });

    // --- câmera: escolhida só na criação; depois a zona fica presa a ela ---
    // Uma câmera pode ter várias zonas (todas vão no mesmo ZONES ao S1): toda câmera serve.
    const livres = cameras;
    const outrasZonas = (c: Camera) => (c.zonas_ids ?? []).length;
    let camera: Camera | null = zona ? (cameras.find((c) => c.id === zona.camera_id) ?? null) : null;
    const campoCamera = zona
      ? h('input', { type: 'text', disabled: true, value: camera ? rotuloDaCamera(camera) : zona.camera_id })
      : h('select', { disabled: !editavel || livres.length === 0, onchange: () => void escolherCamera(campoCamera.value) },
          h('option', { value: '' }, livres.length ? 'Escolha uma câmera…' : 'Nenhuma câmera disponível'),
          ...livres.map((c) => h('option', { value: c.id },
            rotuloDaCamera(c) + (outrasZonas(c) ? ` · já tem ${outrasZonas(c)} zona(s)` : ''))));

    // --- área no quadro da câmera (B6 ZoneEditor sobre o quadro do P6) ---
    const salvo: Ponto[] = zona?.poligono ?? [];
    let modo: 'area' | 'inteiro' = zona && salvo.length < 3 ? 'inteiro' : 'area';
    let urlQuadro: string | null = null;
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 100 100');
    svg.setAttribute('preserveAspectRatio', 'none');
    svg.setAttribute('class', 'zona-atual');
    const poly = document.createElementNS('http://www.w3.org/2000/svg', 'polygon');
    svg.appendChild(poly);
    const dica = h('div', { class: 'zone-dica' }, 'Escolha uma câmera para ver a imagem.');
    const hostZona = h('div', { id: 'zone-host', class: 'zone-host' }, svg, dica);
    let editor: ZoneEditor | null = null;

    // Em "quadro inteiro" o contorno do quadro aparece por cima; em "área", quem mostra e edita o desenho é o editor.
    function desenharPrevia() {
      poly.setAttribute('points', pontosSvg(QUADRO_INTEIRO));
      svg.style.display = modo === 'inteiro' ? '' : 'none';
    }
    /** O que o editor tem agora e o que o usuário deve fazer em seguida. */
    function atualizarStatus() {
      if (!editor) return;
      const e = estadoDoDesenho(editor);
      botaoFechar.disabled = e.emDesenho === 0;
      avisoModo.textContent =
        modo === 'inteiro' ? 'A zona é tudo o que a câmera vê.'
        : !camera ? 'Escolha uma câmera para marcar a área.'
        : e.emDesenho > 0
          ? `${e.emDesenho} ponto${e.emDesenho > 1 ? 's' : ''} marcado${e.emDesenho > 1 ? 's' : ''}${e.emDesenho < 3 ? ' (faltam ' + (3 - e.emDesenho) + ' para fechar)' : ''}. Para concluir, use "Fechar área" (ou o botão direito num espaço vazio).`
        : e.fechadas > 0 ? 'Área desenhada. Arraste os pontos ou a área para ajustar; clique numa aresta para criar um ponto; botão direito num ponto apaga. "Limpar desenho" recomeça.'
        : 'Clique no quadro para marcar os pontos da área.';
    }
    /** Depois de cada clique no editor: fechou a área? então para de desenhar (um clique a mais não cria outra área). */
    function aposInteracao() {
      if (!editor || modo !== 'area' || !camera) return atualizarStatus();
      const e = estadoDoDesenho(editor);
      if (e.desenhando && e.fechadas > 0 && e.emDesenho === 0) editor.stopDrawingMode();
      else if (!e.desenhando && e.fechadas === 0) editor.startDrawingMode();
      atualizarStatus();
    }
    function aplicarModo() {
      hostZona.classList.toggle('inteiro', modo === 'inteiro');
      caixaDesenho.hidden = modo === 'inteiro' || !camera;
      desenharPrevia();
      aposInteracao();
    }
    const avisoCalibracao = h('p', { class: 'meta' });
    function mostrarCalibracao() {
      avisoCalibracao.hidden = !camera;
      avisoCalibracao.textContent = !camera ? '' : camera.coordenadas_s1 === 'METERS'
        ? 'Câmera calibrada: a área desenhada é convertida para medidas reais no piso.'
        : 'Câmera ainda sem calibração: a área vale sobre a imagem da câmera.';
    }
    async function mostrarQuadro(c: Camera | null) {
      camera = c;
      mostrarCalibracao();
      hostZona.style.aspectRatio = aspectoDaCamera(c);
      hostZona.style.setProperty('--razao', String(c && c.altura > 0 ? c.largura / c.altura : 16 / 9));
      window.dispatchEvent(new Event('resize')); // o editor refaz o canvas com a nova proporção
      dica.hidden = !!c;
      if (urlQuadro) { URL.revokeObjectURL(urlQuadro); urlQuadro = null; }
      hostZona.style.backgroundImage = '';
      aplicarModo();
      if (!c) return;
      try {
        urlQuadro = await api.quadroDaCamera(c.id);
        if (camera?.id !== c.id) { URL.revokeObjectURL(urlQuadro); urlQuadro = null; return; }
        hostZona.style.backgroundImage = `url(${urlQuadro})`;
        hostZona.style.backgroundSize = '100% 100%';
      } catch (e) {
        toast(e instanceof Error ? e.message : String(e), 'erro');
      }
    }
    async function escolherCamera(id: string) {
      editor?.clearAll();
      await mostrarQuadro(cameras.find((c) => c.id === id) ?? null);
    }

    const avisoModo = h('p', { class: 'meta' });
    const radio = (valor: 'area' | 'inteiro', texto: string) => h('label', { class: 'campo inline' },
      h('input', {
        type: 'radio', name: 'modo-zona', checked: modo === valor, disabled: !editavel,
        onchange: () => { modo = valor; aplicarModo(); },
      }), texto);
    const botaoFechar = h('button', {
      class: 'btn primario',
      title: 'Fecha a área com os pontos marcados (mínimo 3)',
      onclick: () => {
        const r = fecharArea(editor);
        if (!r.ok && r.motivo) toast(r.motivo, 'erro');
        aposInteracao();
      },
    }, 'Fechar área');
    const caixaDesenho = h('div', { class: 'acoes sem-margem' },
      botaoFechar,
      h('button', { class: 'btn', onclick: () => { editor?.clearAll(); aposInteracao(); } }, 'Limpar desenho'));

    // --- turnos ---
    let turnos: Turno[] = turnosIniciais.map((t) => ({ inicio: t.inicio, fim: t.fim }));
    const caixaTurnos = h('div', { class: 'turnos' });
    function renderTurnos() {
      limpar(caixaTurnos);
      if (turnos.length === 0) caixaTurnos.append(h('p', { class: 'meta' }, 'Sem turnos: o monitoramento fica sempre ativo.'));
      turnos.forEach((t, i) => {
        const ini = h('input', { type: 'time', value: t.inicio, disabled: !editavel, onchange: () => { t.inicio = ini.value; } });
        const fim = h('input', { type: 'time', value: t.fim, disabled: !editavel, onchange: () => { t.fim = fim.value; } });
        caixaTurnos.append(h('div', { class: 'turno' },
          h('label', { class: 'campo mini' }, 'início', ini), h('label', { class: 'campo mini' }, 'fim', fim),
          fim.value && ini.value && fim.value < ini.value && h('span', { class: 'chip' }, 'vira a noite'),
          editavel && h('button', { class: 'btn pequeno', onclick: () => { turnos.splice(i, 1); renderTurnos(); } }, 'Remover')));
      });
    }
    renderTurnos();

    append(detalhe, [
      h('div', { class: 'linha' },
        h('h2', null, zona ? (zona.nome || zona.id) : 'Nova zona'),
        zona && h('span', { class: 'meta' }, `atualizada em ${dataHora(zona.atualizada_em)}`)),
      h('div', { class: 'zona-layout' },
        // Esquerda: a imagem da câmera com a área (cabe na altura da tela, sem rolar para desenhar).
        h('div', { class: 'zona-editor' },
          editavel && h('div', { class: 'linha' },
            h('div', { class: 'acoes sem-margem' }, radio('area', 'Desenhar a área'), radio('inteiro', 'Imagem inteira')),
            caixaDesenho),
          hostZona,
          avisoModo,
          pol && editavel && h('p', { class: 'meta' }, 'Mudar a área atualiza a política automaticamente.')),
        // Direita: dados da zona, política, ações e turnos.
        h('div', { class: 'zona-lateral' },
          h('div', { class: 'grade-campos uma-coluna' },
            h('label', { class: 'campo' }, 'Nome', campoNome),
            h('label', { class: 'campo' }, 'Código da zona', campoId),
            h('label', { class: 'campo' }, zona ? 'Câmera (não muda)' : 'Câmera', campoCamera),
            h('label', { class: 'campo' }, 'Descrição', campoDesc)),
          avisoCalibracao,
          !zona && livres.length === 0 && h('p', { class: 'aviso' }, 'Nenhuma câmera disponível no momento.'),
          zona && !zona.ativa && h('p', { class: 'aviso' }, 'Zona desativada: não é monitorada e não aparece nas outras telas.'),
          zona && h('p', { class: 'meta' }, 'Política: ',
            pol ? `exige ${pol.equipamentos_obrigatorios.map((e) => nomeDoEpi(e.epi_id, epis)).join(', ')}. ` : 'esta zona ainda não tem política. ',
            h('a', { href: '#/politicas' }, pol ? 'Ver' : 'Definir')),

          editavel && h('div', { class: 'acoes fim' },
            h('button', { class: 'btn primario', onclick: () => void salvar(zona) }, zona ? 'Salvar zona' : 'Criar zona'),
            zona && zona.ativa && h('button', { class: 'btn perigo', onclick: () => void desativar(zona) }, 'Desativar'),
            zona && !zona.ativa && h('button', { class: 'btn', onclick: () => void reativar(zona) }, 'Reativar'),
            zona && h('button', { class: 'btn perigo', onclick: () => void apagar(zona) }, 'Apagar')),

          zona && h('div', null,
            h('div', { class: 'linha' }, h('h3', null, 'Turnos de monitoramento'),
              ativoAgora !== null && h('span', { class: `chip${ativoAgora ? ' ok' : ''}` }, ativoAgora ? 'ativo agora' : 'fora de turno')),
            caixaTurnos,
            editavel && h('div', { class: 'acoes' },
              h('button', { class: 'btn', onclick: () => { turnos.push({ inicio: '08:00', fim: '17:00' }); renderTurnos(); } }, '+ Turno'),
              h('button', { class: 'btn primario', onclick: () => void salvarTurnos(zona) }, 'Salvar turnos'))))),
    ]);

    editor = new ZoneEditor('zone-host');
    // A área salva entra no editor para ser ajustada, em vez de obrigar a redesenhar.
    if (salvo.length >= 3) carregarArea(editor, salvo);
    for (const ev of ['mouseup', 'contextmenu']) hostZona.addEventListener(ev, () => setTimeout(aposInteracao, 0));
    hostZona.addEventListener('mousemove', () => { if (botaoFechar.disabled !== (estadoDoDesenho(editor).emDesenho === 0)) atualizarStatus(); });
    void mostrarQuadro(camera);

    async function salvar(atual: ZonaCadastro | null) {
      const id = (atual?.id ?? campoId.value).trim();
      if (!SLUG.test(id)) return toast('Código da zona: use letras, números, ".", "-" ou "_".', 'erro');
      if (!atual && !camera) return toast('Escolha a câmera da zona.', 'erro');
      let desenhado: Ponto[] | null = null;
      if (modo === 'area') {
        if (estadoDoDesenho(editor).emDesenho > 0) { // pontos marcados e não fechados: fecha ao salvar
          const r = fecharArea(editor);
          if (!r.ok) return toast(r.motivo ?? 'Feche a área antes de salvar.', 'erro');
        }
        try {
          desenhado = poligonoUnico(editor!.exportAllZones(campoNome.value || id, 'ZONE'));
        } catch (e) {
          return toast(e instanceof Error ? e.message : String(e), 'erro');
        }
        if (!desenhado) return toast('Desenhe a área sobre a imagem ou escolha "Imagem inteira".', 'erro');
      }
      try {
        const dados = { nome: texto(campoNome.value), descricao: texto(campoDesc.value) };
        if (!atual) {
          await api.criarZona({ id, ...dados, camera_id: camera!.id, poligono: modo === 'area' ? desenhado! : [] });
          toast(`Zona ${texto(campoNome.value) ?? id} criada.`);
        } else {
          const antes = politicas.find((p) => p.zona.id === id)?.versao;
          const geometria = modo === 'inteiro'
            ? (salvo.length >= 3 ? { poligono: [] as Ponto[] } : {})
            : { poligono: desenhado! };
          await api.atualizarZona(id, { ...dados, ...geometria });
          const depois = (await api.politicasVigentes()).find((p) => p.zona.id === id)?.versao;
          toast(depois && depois !== antes ? 'Zona salva; a política foi atualizada com a nova área.' : 'Zona salva.');
        }
        await carregar(id);
      } catch (e) {
        toast(e instanceof Error ? e.message : String(e), 'erro');
      }
    }

    async function desativar(z: ZonaCadastro) {
      if (!window.confirm(`Desativar a zona "${z.nome || z.id}"? Ela some da lista e não aceita novas políticas; o histórico continua.`)) return;
      try {
        await api.desativarZona(z.id);
        toast('Zona desativada.');
        await carregar(null);
      } catch (e) {
        toast(e instanceof Error ? e.message : String(e), 'erro');
      }
    }

    async function reativar(z: ZonaCadastro) {
      try {
        await api.atualizarZona(z.id, { ativa: true });
        toast('Zona reativada.');
        await carregar(z.id);
      } catch (e) {
        toast(e instanceof Error ? e.message : String(e), 'erro');
      }
    }

    async function apagar(z: ZonaCadastro) {
      if (!window.confirm(`Apagar a zona "${z.nome || z.id}" de vez? Só é possível se ela nunca teve política nem ação no histórico; senão, use Desativar.`)) return;
      try {
        await api.apagarZona(z.id);
        toast('Zona apagada.');
        await carregar(null);
      } catch (e) {
        toast(e instanceof Error ? e.message : String(e), 'erro');
      }
    }

    async function salvarTurnos(z: ZonaCadastro) {
      if (turnos.some((t) => !t.inicio || !t.fim || t.inicio === t.fim)) {
        return toast('Cada turno precisa de início e fim diferentes.', 'erro');
      }
      try {
        await api.salvarTurnos(z.id, turnos);
        toast('Turnos salvos.');
        await abrir(z.id);
      } catch (e) {
        toast(e instanceof Error ? e.message : String(e), 'erro');
      }
    }
  }

  void carregar();
  return () => {};
}
