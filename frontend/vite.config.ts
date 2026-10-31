import { defineConfig, loadEnv } from 'vite';

// O front fala com o backend A5 pelo prefixo /api (proxy em dev), entao nao
// precisa de CORS no backend. Para apontar para outro host, em qualquer sistema,
// crie frontend/.env.local com a linha:
//   A5_API_TARGET=http://meu-host:8000
// (uma variavel de ambiente A5_API_TARGET ja definida tem prioridade).
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const target = process.env.A5_API_TARGET ?? env.A5_API_TARGET ?? 'http://127.0.0.1:8000';
  return {
  server: {
    proxy: {
      '/api': { target, changeOrigin: true, rewrite: (p) => p.replace(/^\/api/, '') },
    },
  },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.ts', 'vendor/**/*.test.ts'],
    // O b6_zone_editor.test.ts da entrega de 14/10 e uma copia do teste do OverlayPlayer (importa
    // ./b6_overlay_player, que nao existe nessa pasta) e nao roda. Nao editamos o vendor: fica de
    // fora ate o B6 mandar o teste certo do editor. O editor e conferido no navegador (ver README).
    exclude: ['**/node_modules/**', '**/dist/**', 'vendor/b6/b6-zone-editor/b6_zone_editor.test.ts'],
  },
};
});
