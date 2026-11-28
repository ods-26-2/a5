import { AppShell } from '../vendor/b6/b6-app-shell/b6_app_shell';
import { itensDoMenu } from './adapters/b6';
import './styles.css';
import { api, definirAoExpirar } from './api';
import { paginaEpis } from './pages/epis';
import { paginaHistorico } from './pages/historico';
import { paginaLogin } from './pages/login';
import { paginaPoliticas } from './pages/politicas';
import { paginaSeveridade } from './pages/severidade';
import { paginaSupervisao } from './pages/supervisao';
import { paginaUsuarios } from './pages/usuarios';
import { paginaZonas } from './pages/zonas';
import { ROTAS, rotaPermitida } from './routes';
import { encerrarSessao, iniciarSessao, sessao, temSessao } from './session';
import { PAPEL, nomeDoServico } from './rotulos';
import { h, limpar } from './ui';

const PAGINAS: Record<string, (el: HTMLElement) => () => void> = {
  '/supervisao': paginaSupervisao,
  '/zonas': paginaZonas,
  '/politicas': paginaPoliticas,
  '/severidade': paginaSeveridade,
  '/epis': paginaEpis,
  '/historico': paginaHistorico,
  '/usuarios': paginaUsuarios,
};

const app = document.getElementById('app')!;
let dispose: (() => void) | null = null;
let timerSaude: ReturnType<typeof setInterval> | null = null;

function mostrarLogin(aviso?: string) {
  dispose?.();
  dispose = null;
  if (timerSaude) clearInterval(timerSaude);
  limpar(app);
  paginaLogin(app, mostrarApp, aviso);
}

function mostrarApp() {
  limpar(app);
  const u = sessao();

  // B6.4 AppShell: casca (cabecalho, menu lateral) do kit de interface. As telas do A5 vao no conteudo dele.
  const shell = new AppShell({
    containerId: 'app',
    appName: 'Segurança · EPI',
    initialTheme: 'DARK',
    onNavClick: (rota) => { location.hash = `#${rota}`; },
  });
  const conteudo = shell.getMainContainer();
  conteudo.classList.add('conteudo');
  const saude = h('span', { class: 'saude', title: 'Verificando…' }, h('i'), 'Verificando…');

  const sair = async () => {
    try { await api.logout(); } catch { /* sessão pode já ter expirado */ }
    encerrarSessao();
    mostrarLogin();
  };

  // O cabecalho do AppShell recebe a marca do A5 e a sessao (usuario, perfil, sair).
  const cabecalho = app.querySelector('.ods-header');
  cabecalho?.querySelector('.ods-header-title')?.prepend(h('span', { class: 'logo' }, 'A5'));
  cabecalho?.append(
    h('div', { class: 'sessao' }, saude,
      h('span', { class: 'quem' }, u.nome || u.usuario, h('span', { class: 'chip' }, PAPEL[u.papel] ?? u.papel)),
      h('button', { class: 'btn pequeno', onclick: () => void sair() }, 'Sair')));

  function navegar() {
    const pedida = location.hash.replace(/^#/, '') || '/supervisao';
    const rota = rotaPermitida(pedida, u.papel);
    dispose?.();
    limpar(conteudo);
    const visiveis = Object.entries(ROTAS)
      .filter(([, r]) => r.visivel(u.papel))
      .map(([path, r]) => ({ path, titulo: r.titulo, icone: r.icone }));
    shell.setNavItems(itensDoMenu(visiveis, rota));
    document.title = `${ROTAS[rota].titulo} · A5 EPI`;
    dispose = PAGINAS[rota](conteudo);
  }

  async function verificarSaude() {
    try {
      const s = await api.saude();
      const ruins = Object.entries(s).filter(([, v]) => !v.startsWith('ok'));
      saude.className = `saude ${ruins.length ? 'ruim' : 'ok'}`;
      saude.lastChild!.textContent = ruins.length ? 'Atenção' : 'Sistema ok';
      saude.title = Object.entries(s)
        .map(([k, v]) => `${nomeDoServico(k)}: ${v.startsWith('ok') ? 'funcionando' : 'com problema'}`)
        .join('\n');
    } catch {
      saude.className = 'saude ruim';
      saude.lastChild!.textContent = 'Sem conexão';
      saude.title = 'Não foi possível falar com o servidor do A5.';
    }
  }

  window.onhashchange = navegar;
  navegar();
  void verificarSaude();
  timerSaude = setInterval(() => void verificarSaude(), 30_000);
}

async function iniciar() {
  definirAoExpirar(() => mostrarLogin('Sua sessão expirou. Entre novamente.'));
  if (!temSessao()) return mostrarLogin();
  try {
    // Confere o token guardado; também atualiza nome/papel se mudaram no backend.
    const eu = await api.eu();
    iniciarSessao(sessao().token, eu);
    mostrarApp();
  } catch {
    // 401 já cai em mostrarLogin via aoExpirar; backend fora do ar vem para cá.
    if (temSessao()) mostrarApp();
  }
}

void iniciar();
